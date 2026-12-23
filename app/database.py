"""Thread-safe SQLite index cache for studio photo face embeddings."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.platform_utils import normalize_path


@dataclass(frozen=True)
class CachedFace:
    face_index: int
    norm_bbox: tuple[float, float, float, float]
    embedding: np.ndarray  # shape (128,), float32
    color_hist: np.ndarray | None  # shape (48,), float32
    det_score: float


@dataclass(frozen=True)
class CachedFileEntry:
    path: str
    mtime: float
    file_size: int
    effective_date: str
    date_source: str
    faces: list[CachedFace]


@dataclass(frozen=True)
class CacheStats:
    total_files: int
    files_with_faces: int
    total_faces: int


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS indexed_files (
    path TEXT PRIMARY KEY,
    mtime REAL NOT NULL,
    file_size INTEGER NOT NULL,
    effective_date TEXT NOT NULL,
    date_source TEXT NOT NULL,
    face_count INTEGER NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS face_embeddings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_path TEXT NOT NULL REFERENCES indexed_files(path) ON DELETE CASCADE,
    face_index INTEGER NOT NULL,
    bbox TEXT NOT NULL,
    embedding BLOB NOT NULL,
    color_hist BLOB,
    det_score REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_face_embeddings_file_path
    ON face_embeddings(file_path);

CREATE INDEX IF NOT EXISTS idx_indexed_files_date
    ON indexed_files(effective_date);
"""


class EmbeddingCache:
    """Persistent SQLite cache mapping photo files to extracted SFace embeddings."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            timeout=30.0,
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA_SQL)
            self._conn.commit()
        self._pending_writes = 0

    def close(self) -> None:
        with self._lock:
            self._conn.commit()
            self._conn.close()

    def flush(self) -> None:
        with self._lock:
            if self._pending_writes > 0:
                self._conn.commit()
                self._pending_writes = 0

    def get_if_fresh(
        self, file_path: str | Path, mtime: float, file_size: int
    ) -> CachedFileEntry | None:
        """Return cached entry if file exists in DB with matching mtime and size."""
        norm = normalize_path(file_path)
        with self._lock:
            row = self._conn.execute(
                """
                SELECT path, mtime, file_size, effective_date, date_source, face_count
                FROM indexed_files
                WHERE path = ?
                """,
                (norm,),
            ).fetchone()
            if row is None:
                return None
            # Allow tiny floating-point timestamp variance (1ms)
            if abs(row["mtime"] - mtime) > 0.01 or row["file_size"] != file_size:
                return None

            faces: list[CachedFace] = []
            if row["face_count"] > 0:
                face_rows = self._conn.execute(
                    """
                    SELECT face_index, bbox, embedding, color_hist, det_score
                    FROM face_embeddings
                    WHERE file_path = ?
                    ORDER BY face_index ASC
                    """,
                    (norm,),
                ).fetchall()
                for fr in face_rows:
                    bbox_list = json.loads(fr["bbox"])
                    emb = np.frombuffer(fr["embedding"], dtype=np.float32).copy()
                    hist = (
                        np.frombuffer(fr["color_hist"], dtype=np.float32).copy()
                        if fr["color_hist"] is not None
                        else None
                    )
                    faces.append(
                        CachedFace(
                            face_index=int(fr["face_index"]),
                            norm_bbox=(
                                float(bbox_list[0]),
                                float(bbox_list[1]),
                                float(bbox_list[2]),
                                float(bbox_list[3]),
                            ),
                            embedding=emb,
                            color_hist=hist,
                            det_score=float(fr["det_score"]),
                        )
                    )

            return CachedFileEntry(
                path=row["path"],
                mtime=float(row["mtime"]),
                file_size=int(row["file_size"]),
                effective_date=row["effective_date"],
                date_source=row["date_source"],
                faces=faces,
            )

    def upsert_file(
        self,
        file_path: str | Path,
        mtime: float,
        file_size: int,
        effective_date: str,
        date_source: str,
        faces: list[CachedFace],
        commit_every: int = 25,
    ) -> None:
        """Insert or update a photo's cached face embeddings."""
        norm = normalize_path(file_path)
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO indexed_files
                    (path, mtime, file_size, effective_date, date_source, face_count, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    mtime = excluded.mtime,
                    file_size = excluded.file_size,
                    effective_date = excluded.effective_date,
                    date_source = excluded.date_source,
                    face_count = excluded.face_count,
                    updated_at = excluded.updated_at
                """,
                (norm, mtime, file_size, effective_date, date_source, len(faces), now),
            )
            self._conn.execute(
                "DELETE FROM face_embeddings WHERE file_path = ?", (norm,)
            )
            if faces:
                self._conn.executemany(
                    """
                    INSERT INTO face_embeddings
                        (file_path, face_index, bbox, embedding, color_hist, det_score)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            norm,
                            f.face_index,
                            json.dumps(list(f.norm_bbox)),
                            np.asarray(f.embedding, dtype=np.float32).tobytes(),
                            (
                                np.asarray(f.color_hist, dtype=np.float32).tobytes()
                                if f.color_hist is not None
                                else None
                            ),
                            float(f.det_score),
                        )
                        for f in faces
                    ],
                )
            self._pending_writes += 1
            if self._pending_writes >= commit_every:
                self._conn.commit()
                self._pending_writes = 0

    def get_stats(self, root_dir: str | Path | None = None) -> CacheStats:
        """Return count of cached files and extracted faces (optionally scoped to root_dir)."""
        with self._lock:
            self.flush()
            if root_dir:
                prefix = normalize_path(root_dir).rstrip("\\/") + os.sep
                like_pattern = prefix + "%"
                row = self._conn.execute(
                    """
                    SELECT
                        COUNT(*) AS total_files,
                        SUM(CASE WHEN face_count > 0 THEN 1 ELSE 0 END) AS files_with_faces,
                        COALESCE(SUM(face_count), 0) AS total_faces
                    FROM indexed_files
                    WHERE path LIKE ?
                    """,
                    (like_pattern,),
                ).fetchone()
            else:
                row = self._conn.execute(
                    """
                    SELECT
                        COUNT(*) AS total_files,
                        SUM(CASE WHEN face_count > 0 THEN 1 ELSE 0 END) AS files_with_faces,
                        COALESCE(SUM(face_count), 0) AS total_faces
                    FROM indexed_files
                    """
                ).fetchone()

            return CacheStats(
                total_files=int(row["total_files"] or 0),
                files_with_faces=int(row["files_with_faces"] or 0),
                total_faces=int(row["total_faces"] or 0),
            )

    def clear_under(self, root_dir: str | Path | None = None) -> int:
        """Delete cached entries under ``root_dir`` (or all entries if None)."""
        with self._lock:
            self.flush()
            if root_dir:
                prefix = normalize_path(root_dir).rstrip("\\/") + os.sep
                cur = self._conn.execute(
                    "DELETE FROM indexed_files WHERE path LIKE ?",
                    (prefix + "%",),
                )
            else:
                cur = self._conn.execute("DELETE FROM indexed_files")
            self._conn.commit()
            return cur.rowcount

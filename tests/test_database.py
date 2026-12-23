"""Unit tests for the SQLite embedding cache."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from app.database import CachedFace, EmbeddingCache


def test_cache_upsert_hit_and_invalidation(tmp_path: Path) -> None:
    db_path = tmp_path / "index.db"
    cache = EmbeddingCache(db_path)

    photo_path = tmp_path / "2025-03-14" / "1042.jpg"
    emb = np.linspace(-1.0, 1.0, 128, dtype=np.float32)
    emb /= np.linalg.norm(emb)
    hist = np.ones(48, dtype=np.float32)
    hist /= np.linalg.norm(hist)

    face = CachedFace(
        face_index=0,
        norm_bbox=(0.2, 0.15, 0.5, 0.6),
        embedding=emb,
        color_hist=hist,
        det_score=0.97,
    )
    cache.upsert_file(
        file_path=photo_path,
        mtime=1700000000.5,
        file_size=54321,
        effective_date="2025-03-14",
        date_source="folder",
        faces=[face],
        commit_every=1,
    )

    # Fresh hit
    hit = cache.get_if_fresh(photo_path, mtime=1700000000.5, file_size=54321)
    assert hit is not None
    assert hit.effective_date == "2025-03-14"
    assert len(hit.faces) == 1
    assert np.allclose(hit.faces[0].embedding, emb, atol=1e-6)
    assert hit.faces[0].color_hist is not None
    assert np.allclose(hit.faces[0].color_hist, hist, atol=1e-6)

    # Invalidation on mtime change
    assert cache.get_if_fresh(photo_path, mtime=1700000999.0, file_size=54321) is None

    # Invalidation on size change
    assert cache.get_if_fresh(photo_path, mtime=1700000000.5, file_size=99999) is None

    # Stats check
    stats = cache.get_stats(tmp_path)
    assert stats.total_files == 1
    assert stats.files_with_faces == 1
    assert stats.total_faces == 1

    # Clear under root
    deleted = cache.clear_under(tmp_path)
    assert deleted == 1
    assert cache.get_stats(tmp_path).total_files == 0
    cache.close()


def test_cache_stores_zero_face_images_to_avoid_rescan(tmp_path: Path) -> None:
    cache = EmbeddingCache(tmp_path / "index.db")
    img_path = tmp_path / "blank.jpg"
    cache.upsert_file(
        file_path=img_path,
        mtime=1000.0,
        file_size=123,
        effective_date="2025-01-01",
        date_source="mtime",
        faces=[],
        commit_every=1,
    )
    entry = cache.get_if_fresh(img_path, mtime=1000.0, file_size=123)
    assert entry is not None
    assert entry.faces == []
    stats = cache.get_stats(tmp_path)
    assert stats.total_files == 1
    assert stats.files_with_faces == 0
    cache.close()

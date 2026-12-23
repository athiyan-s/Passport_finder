"""Integration tests for date-priority folder crawling, >90% filtering, sheet ranking, and caching."""

from __future__ import annotations

import datetime
from pathlib import Path

import numpy as np
from PIL import Image

from app.crawler import (
    SearchMatch,
    iter_prioritized_photos,
    run_archive_indexing,
    run_priority_search,
)
from app.database import EmbeddingCache
from app.face_engine import DetectedFace


def _write_dummy_jpg(path: Path, color: tuple[int, int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (200, 240), color)
    im.save(path, format="JPEG")


class _FakeFaceEngine:
    """Deterministic stub FaceEngine keyed by image mean color for fast integration tests."""

    def __init__(self) -> None:
        self.extract_calls = 0

    def extract_archive_faces(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        self.extract_calls += 1
        mean_bgr = image_bgr.mean(axis=(0, 1))
        hist = np.zeros(48, dtype=np.float32)
        hist[0] = 1.0

        # Green-dominant = 8-copy passport sheet of target person (cosine 0.99)
        if mean_bgr[1] > 180 and mean_bgr[2] < 80:
            emb = np.zeros(128, dtype=np.float32)
            emb[0] = 0.995
            emb[1] = 0.1
            emb /= np.linalg.norm(emb)
            return [
                DetectedFace(
                    bbox=(10 * i, 10, 40, 50),
                    norm_bbox=(0.1, 0.1, 0.2, 0.2),
                    det_score=0.98,
                    embedding=emb,
                    color_hist=hist,
                )
                for i in range(8)
            ]

        # Red-dominant = single raw photo of target person (cosine 0.85 -> 98%)
        if mean_bgr[2] > mean_bgr[0]:
            emb = np.zeros(128, dtype=np.float32)
            emb[0] = 0.85
            emb[1] = float(np.sqrt(1.0 - 0.85**2))
            return [
                DetectedFace(
                    bbox=(40, 40, 100, 120),
                    norm_bbox=(0.2, 0.16, 0.5, 0.5),
                    det_score=0.95,
                    embedding=emb,
                    color_hist=hist,
                )
            ]

        # Blue-dominant = different person with moderate studio cosine 0.45 (~72%, must be filtered out!)
        emb = np.zeros(128, dtype=np.float32)
        emb[0] = 0.45
        emb[2] = float(np.sqrt(1.0 - 0.45**2))
        return [
            DetectedFace(
                bbox=(40, 40, 100, 120),
                norm_bbox=(0.2, 0.16, 0.5, 0.5),
                det_score=0.95,
                embedding=emb,
                color_hist=hist,
            )
        ]


def test_iter_prioritized_photos_latest_and_estimated(tmp_path: Path) -> None:
    archive = tmp_path / "studio"
    _write_dummy_jpg(archive / "2024" / "01" / "05" / "1001.jpg", (200, 40, 40))
    _write_dummy_jpg(archive / "2025" / "06" / "01" / "2001.jpg", (40, 40, 200))
    _write_dummy_jpg(archive / "2025" / "06" / "20" / "2002.jpg", (200, 40, 40))
    _write_dummy_jpg(archive / "2026" / "01" / "10" / "3001.jpg", (40, 40, 200))

    latest_names = [
        p.path.stem
        for p in iter_prioritized_photos(archive, search_mode="latest_first")
    ]
    assert latest_names == ["3001", "2002", "2001", "1001"]

    est_names = [
        p.path.stem
        for p in iter_prioritized_photos(
            archive,
            search_mode="estimated_date",
            target_date=datetime.date(2025, 6, 18),
            date_window_days=0,
        )
    ]
    assert est_names == ["2002", "2001", "3001", "1001"]

    windowed_names = [
        p.path.stem
        for p in iter_prioritized_photos(
            archive,
            search_mode="estimated_date",
            target_date=datetime.date(2025, 6, 18),
            date_window_days=30,
        )
    ]
    assert windowed_names == ["2002", "2001"]


def test_run_priority_search_filters_above_90_ranks_sheet_first_and_caches(
    tmp_path: Path,
) -> None:
    archive = tmp_path / "studio"
    p_raw = archive / "2024-03-10" / "DSC_1624.jpg"
    p_other = archive / "2025-02-14" / "DSC_2033.jpg"
    p_sheet = archive / "2025-11-20" / "25.jpg"
    _write_dummy_jpg(p_raw, (220, 30, 30))     # same person raw (~98%)
    _write_dummy_jpg(p_other, (30, 30, 220))   # different person (~72%, rejected by >90%)
    _write_dummy_jpg(p_sheet, (30, 220, 30))   # 8-copy passport sheet (100%)

    ref_emb = np.zeros(128, dtype=np.float32)
    ref_emb[0] = 1.0
    ref_hist = np.zeros(48, dtype=np.float32)
    ref_hist[0] = 1.0
    ref_face = DetectedFace(
        bbox=(0, 0, 100, 100),
        norm_bbox=(0.0, 0.0, 1.0, 1.0),
        det_score=0.99,
        embedding=ref_emb,
        color_hist=ref_hist,
    )

    engine = _FakeFaceEngine()
    cache = EmbeddingCache(tmp_path / "cache.db")
    streamed: list[SearchMatch] = []

    matches, prog1 = run_priority_search(
        home_dir=archive,
        reference_face=ref_face,
        face_engine=engine,  # type: ignore[arg-type]
        cache=cache,
        min_match_percent=90,
        search_mode="latest_first",
        on_match=streamed.append,
    )

    assert prog1.scanned_files == 3
    assert prog1.newly_indexed == 3
    assert prog1.cached_hits == 0
    # Only > 90% matches returned; different person (72%) excluded
    assert len(matches) == 2
    assert all(m.match_percent > 90 for m in matches)
    # Exact 8-copy passport sheet ranks #1 ahead of raw camera photo
    assert matches[0].photo_number == "25"
    assert matches[0].is_passport_sheet is True
    assert matches[0].matching_faces == 8
    assert matches[1].photo_number == "DSC_1624"
    assert matches[1].is_passport_sheet is False

    # Second run gets 100% cache hits
    matches2, prog2 = run_priority_search(
        home_dir=archive,
        reference_face=ref_face,
        face_engine=engine,  # type: ignore[arg-type]
        cache=cache,
        min_match_percent=90,
        search_mode="latest_first",
    )
    assert prog2.scanned_files == 3
    assert prog2.cached_hits == 3
    assert prog2.newly_indexed == 0
    assert engine.extract_calls == 3
    assert len(matches2) == 2

    idx_prog = run_archive_indexing(
        home_dir=archive,
        face_engine=engine,  # type: ignore[arg-type]
        cache=cache,
    )
    assert idx_prog.scanned_files == 3
    assert idx_prog.cached_hits == 3
    assert idx_prog.newly_indexed == 0
    cache.close()

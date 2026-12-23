"""Unit tests for studio folder date parsing and date-priority ordering."""

from __future__ import annotations

import datetime
from pathlib import Path

from app.date_parser import (
    directory_priority_key,
    file_priority_key,
    infer_folder_date_hint,
    resolve_photo_date,
)


def test_single_segment_full_dates(tmp_path: Path) -> None:
    cases = [
        ("2025-03-14", datetime.date(2025, 3, 14)),
        ("2025_03_14_Studio", datetime.date(2025, 3, 14)),
        ("14-03-2025", datetime.date(2025, 3, 14)),
        ("14-Mar-2025", datetime.date(2025, 3, 14)),
        ("March 14 2025", datetime.date(2025, 3, 14)),
        ("20250314", datetime.date(2025, 3, 14)),
    ]
    for folder_name, expected in cases:
        folder = tmp_path / folder_name
        folder.mkdir(parents=True, exist_ok=True)
        hint = infer_folder_date_hint(folder, tmp_path)
        assert hint is not None, f"Failed to parse {folder_name}"
        assert hint.min_date == expected
        assert hint.max_date == expected
        assert hint.specificity == 3


def test_nested_hierarchy_dates(tmp_path: Path) -> None:
    folder1 = tmp_path / "2024" / "March" / "15"
    folder1.mkdir(parents=True)
    h1 = infer_folder_date_hint(folder1, tmp_path)
    assert h1 is not None
    assert h1.min_date == datetime.date(2024, 3, 15)
    assert h1.specificity == 3

    folder2 = tmp_path / "Passport" / "2024" / "03-March" / "09"
    folder2.mkdir(parents=True)
    h2 = infer_folder_date_hint(folder2, tmp_path)
    assert h2 is not None
    assert h2.min_date == datetime.date(2024, 3, 9)
    assert h2.specificity == 3

    folder3 = tmp_path / "2024" / "02"
    folder3.mkdir(parents=True)
    h3 = infer_folder_date_hint(folder3, tmp_path)
    assert h3 is not None
    assert h3.min_date == datetime.date(2024, 2, 1)
    assert h3.max_date == datetime.date(2024, 2, 29)  # leap year!
    assert h3.specificity == 2


def test_resolve_photo_date_uses_folder_or_mtime_fallback(tmp_path: Path) -> None:
    dated_dir = tmp_path / "2023-11-05"
    dated_dir.mkdir()
    img1 = dated_dir / "1042.jpg"
    img1.write_bytes(b"fake")

    # Even if file mtime is 2026 (e.g. copied to new PC), folder date wins
    mtime_2026 = datetime.datetime(2026, 5, 1, 12, 0).timestamp()
    d, src = resolve_photo_date(img1, tmp_path, mtime_2026)
    assert d == datetime.date(2023, 11, 5)
    assert src == "folder"

    # Non-dated folder falls back to mtime
    plain_dir = tmp_path / "WalkIns"
    plain_dir.mkdir()
    img2 = plain_dir / "2001.jpg"
    img2.write_bytes(b"fake")
    d2, src2 = resolve_photo_date(img2, tmp_path, mtime_2026)
    assert d2 == datetime.date(2026, 5, 1)
    assert src2 == "mtime"


def test_directory_priority_latest_and_estimated(tmp_path: Path) -> None:
    d2023 = tmp_path / "2023"
    d2024 = tmp_path / "2024"
    d2026 = tmp_path / "2026"
    for d in (d2023, d2024, d2026):
        d.mkdir()
    now_ts = datetime.datetime(2026, 1, 1).timestamp()

    # Latest first: 2026 -> 2024 -> 2023
    latest_sorted = sorted(
        [d2023, d2024, d2026],
        key=lambda p: directory_priority_key(p, tmp_path, now_ts, "latest_first"),
    )
    assert latest_sorted == [d2026, d2024, d2023]

    # Estimated date in mid-2024: 2024 (dist 0) -> 2023 (closer) -> 2026
    target = datetime.date(2024, 5, 1)
    est_sorted = sorted(
        [d2023, d2024, d2026],
        key=lambda p: directory_priority_key(p, tmp_path, now_ts, "estimated_date", target),
    )
    assert est_sorted[0] == d2024
    assert est_sorted[1] == d2023
    assert est_sorted[2] == d2026


def test_file_priority_ordering() -> None:
    target = datetime.date(2024, 6, 15)
    dates = [
        datetime.date(2024, 1, 1),
        datetime.date(2024, 6, 14),
        datetime.date(2024, 6, 16),
        datetime.date(2025, 12, 1),
    ]
    ordered = sorted(
        dates,
        key=lambda d: file_priority_key(d, 100.0, "estimated_date", target),
    )
    # Closest 1 day away come first (June 16 and June 14), then Jan 1 (166d), then Dec 2025 (534d)
    assert ordered[0] == datetime.date(2024, 6, 16)
    assert ordered[1] == datetime.date(2024, 6, 14)
    assert ordered[2] == datetime.date(2024, 1, 1)
    assert ordered[3] == datetime.date(2025, 12, 1)

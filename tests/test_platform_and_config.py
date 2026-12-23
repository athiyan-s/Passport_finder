"""Tests for AppSettings persistence and Unicode-safe EXIF image loading."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.config import AppSettings
from app.platform_utils import (
    extract_photo_number,
    is_supported_image,
    load_image_bgr,
    should_skip_directory,
)


def test_app_settings_roundtrip(tmp_path: Path) -> None:
    cfg = tmp_path / "config.json"
    s = AppSettings(
        home_directory=str(tmp_path),
        min_match_percent=95,
        search_mode="estimated_date",
        date_window_days=30,
    )
    s.save(cfg)

    loaded = AppSettings.load(cfg)
    assert loaded.home_directory == str(tmp_path)
    assert loaded.min_match_percent == 95
    assert loaded.search_mode == "estimated_date"
    assert loaded.date_window_days == 30


def test_unicode_image_loading_and_resize(tmp_path: Path) -> None:
    unicode_dir = tmp_path / "2025-04-01_ஸ்டுடியோ_Café"
    unicode_dir.mkdir(parents=True)
    img_path = unicode_dir / "P-1042.jpg"

    im = Image.new("RGB", (2000, 1500), (120, 180, 220))
    im.save(img_path, format="JPEG")

    bgr = load_image_bgr(img_path, max_dim=1000)
    assert bgr is not None
    assert max(bgr.shape[:2]) == 1000
    assert extract_photo_number(img_path) == "P-1042"
    assert is_supported_image(img_path)
    assert not is_supported_image(tmp_path / "notes.txt")
    assert should_skip_directory("$RECYCLE.BIN")
    assert should_skip_directory(".git")
    assert not should_skip_directory("2025-03-14")

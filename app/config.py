"""Application configuration, model paths, and persistent settings."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

APP_DIR_NAME = "PassportPhotoFinder"
YUNET_FILENAME = "face_detection_yunet_2023mar.onnx"
SFACE_FILENAME = "face_recognition_sface_2021dec.onnx"


def get_resource_root() -> Path:
    """Return the root folder for bundled assets (supports PyInstaller frozen builds)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def get_models_dir() -> Path:
    """Return the directory containing the ONNX face detection/recognition models."""
    return get_resource_root() / "models"


def get_assets_dir() -> Path:
    """Return the directory containing bundled UI icons and assets."""
    return get_resource_root() / "assets"


def get_app_data_dir() -> Path:
    """Return OS-appropriate persistent application data directory."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    data_dir = base / APP_DIR_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_config_path() -> Path:
    return get_app_data_dir() / "config.json"


def get_database_path() -> Path:
    return get_app_data_dir() / "photo_index.db"


@dataclass
class AppSettings:
    home_directory: str = ""
    min_match_percent: int = 90  # Strictly show photos with match % > min_match_percent (default: > 90%)
    max_results: int = 60
    search_mode: str = "latest_first"  # "latest_first" or "estimated_date"
    date_window_days: int = 0  # 0 = expand outward through all photos
    skip_hidden_dirs: bool = True
    auto_check_updates: bool = True
    skipped_version: str = ""

    @classmethod
    def load(cls, path: Path | None = None) -> "AppSettings":
        cfg_path = path or get_config_path()
        if not cfg_path.exists():
            return cls()
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
            filtered = {k: v for k, v in raw.items() if k in valid_fields}
            return cls(**filtered)
        except (OSError, json.JSONDecodeError, TypeError):
            return cls()

    def save(self, path: Path | None = None) -> None:
        cfg_path = path or get_config_path()
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

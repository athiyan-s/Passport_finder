"""Cross-platform utilities for Windows Explorer integration and Unicode-safe image loading."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
)

IGNORED_DIR_NAMES: frozenset[str] = frozenset(
    {
        "$recycle.bin",
        "system volume information",
        "@eadir",
        "__pycache__",
        ".git",
        ".svn",
        ".thumbnails",
        "thumbs.db",
    }
)


def is_supported_image(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_EXTENSIONS


def should_skip_directory(dir_name: str, skip_hidden: bool = True) -> bool:
    lower = dir_name.lower()
    if lower in IGNORED_DIR_NAMES:
        return True
    if skip_hidden and dir_name.startswith("."):
        return True
    return False


def normalize_path(path: str | Path) -> str:
    return os.path.normpath(os.path.abspath(str(path)))


def extract_photo_number(path: str | Path) -> str:
    """Return the photo filename without extension (typically the studio photo number)."""
    return Path(path).stem


def load_image_bgr(path: str | Path, max_dim: int | None = 1280) -> np.ndarray | None:
    """Load an image into BGR uint8 numpy array safely across Unicode Windows paths.

    Applies EXIF orientation automatically and optionally resizes large photos
    so their longest edge does not exceed ``max_dim`` pixels.
    """
    file_path = Path(path)
    if not file_path.is_file():
        return None

    img_bgr: np.ndarray | None = None
    try:
        with Image.open(file_path) as pil_img:
            pil_img = ImageOps.exif_transpose(pil_img)
            if pil_img.mode != "RGB":
                pil_img = pil_img.convert("RGB")
            if max_dim and max(pil_img.size) > max_dim:
                pil_img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            rgb = np.asarray(pil_img, dtype=np.uint8)
            img_bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        # Fallback to raw OpenCV imdecode from bytes (handles Unicode paths on Windows)
        try:
            raw = file_path.read_bytes()
            arr = np.frombuffer(raw, dtype=np.uint8)
            decoded = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if decoded is not None:
                if max_dim and max(decoded.shape[:2]) > max_dim:
                    h, w = decoded.shape[:2]
                    scale = max_dim / float(max(h, w))
                    decoded = cv2.resize(
                        decoded,
                        (max(1, int(w * scale)), max(1, int(h * scale))),
                        interpolation=cv2.INTER_AREA,
                    )
                img_bgr = decoded
        except Exception:
            return None

    return img_bgr


def reveal_in_file_manager(file_path: str | Path) -> bool:
    """Open the containing folder and highlight the exact photo file.

    On Windows, uses ``explorer /select,"<path>"`` to select the file directly.
    """
    target = Path(file_path).resolve()
    if not target.exists():
        return False

    try:
        if sys.platform == "win32":
            normalized = os.path.normpath(str(target))
            subprocess.Popen(["explorer", "/select,", normalized])
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(target)])
            return True
        # Linux: try D-Bus ShowItems to highlight the exact file, fallback to parent folder
        uri = target.as_uri()
        result = subprocess.run(
            [
                "dbus-send",
                "--session",
                "--dest=org.freedesktop.FileManager1",
                "--type=method_call",
                "/org/freedesktop/FileManager1",
                "org.freedesktop.FileManager1.ShowItems",
                f"array:string:{uri}",
                "string:",
            ],
            capture_output=True,
            timeout=3,
        )
        if result.returncode == 0:
            return True
        subprocess.Popen(["xdg-open", str(target.parent)])
        return True
    except Exception:
        try:
            if sys.platform != "win32":
                subprocess.Popen(["xdg-open", str(target.parent)])
                return True
        except Exception:
            pass
        return False


def open_file_default(file_path: str | Path) -> bool:
    """Open a photo using the OS default image viewer / editor."""
    target = Path(file_path).resolve()
    if not target.exists():
        return False
    try:
        if sys.platform == "win32":
            os.startfile(str(target))  # type: ignore[attr-defined]
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
            return True
        subprocess.Popen(["xdg-open", str(target)])
        return True
    except Exception:
        return False

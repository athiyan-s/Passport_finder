"""Entry point for Passport Photo Finder Windows Desktop Application."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from app import APP_NAME
from app.config import get_assets_dir, get_models_dir
from app.face_engine import FaceEngine
from app.ui.main_window import MainWindow
from app.ui.styles import APP_STYLESHEET


def _configure_windows_taskbar_id() -> None:
    """Ensure Windows 10/11 taskbar displays our custom app icon cleanly."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(  # type: ignore[attr-defined]
                "StudioTools.PassportPhotoFinder.1"
            )
        except Exception:
            pass


def main() -> int:
    _configure_windows_taskbar_id()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(APP_STYLESHEET)

    assets_dir = get_assets_dir()
    ico_path = assets_dir / ("app_icon.ico" if sys.platform == "win32" else "app_icon.png")
    if ico_path.is_file():
        app.setWindowIcon(QIcon(str(ico_path)))

    try:
        engine = FaceEngine()
    except FileNotFoundError as exc:
        QMessageBox.critical(
            None,
            "AI Models Missing",
            f"{exc}\n\n"
            f"Expected models folder:\n{get_models_dir()}\n\n"
            "Please run `python download_models.py` before launching the app.",
        )
        return 1

    window = MainWindow(face_engine=engine)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

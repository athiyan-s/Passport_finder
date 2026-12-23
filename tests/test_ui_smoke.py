"""Headless Qt UI smoke test verifying MainWindow instantiation and settings wiring."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_main_window_initializes_cleanly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    PySide6 = pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from app import config
    from app.face_engine import FaceEngine
    from app.ui.main_window import MainWindow

    monkeypatch.setattr(config, "get_app_data_dir", lambda: tmp_path)

    app = QApplication.instance() or QApplication([])
    engine = FaceEngine()
    window = MainWindow(face_engine=engine)
    assert window.windowTitle().startswith("Passport Photo Finder")

    # Default filter is strictly > 90%
    assert int(window._min_match_combo.currentData()) == 90
    assert window._progress_bar.isHidden()

    # Search mode switching reveals/hides estimated date controls
    assert window._rb_latest.isChecked()
    assert window._date_controls.isHidden()

    window._rb_estimated.setChecked(True)
    assert not window._date_controls.isHidden()

    window.close()
    assert app is not None
    assert PySide6 is not None

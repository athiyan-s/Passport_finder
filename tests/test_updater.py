"""Tests for OTA update parsing, SHA-256 verification, draft gating, and UI banner."""

from __future__ import annotations

import hashlib
import http.server
import os
import threading
from pathlib import Path

import pytest

from app.updater import (
    UpdateInfo,
    compute_file_sha256,
    download_installer,
    is_newer_version,
    parse_release_payload,
    parse_sha256sums,
    parse_version,
)


def test_version_parsing_and_comparison() -> None:
    assert parse_version("v1.0.0") == (1, 0, 0)
    assert parse_version("1.2.10") == (1, 2, 10)
    assert parse_version("2.1") == (2, 1, 0)
    assert parse_version("invalid") == (0, 0, 0)

    assert is_newer_version("1.0.1", "1.0.0")
    assert is_newer_version("v1.1.0", "1.0.9")
    assert is_newer_version("2.0.0", "1.9.9")
    assert not is_newer_version("1.0.0", "1.0.0")
    assert not is_newer_version("0.9.9", "1.0.0")


def test_parse_release_payload_blocks_drafts_and_prereleases() -> None:
    base_payload = {
        "tag_name": "v1.1.0",
        "name": "Passport Photo Finder v1.1.0",
        "body": "- Faster scanning\n- Improved print matching",
        "html_url": "https://github.com/athiyan-s/Passport_finder/releases/tag/v1.1.0",
        "published_at": "2026-12-24T12:00:00Z",
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": "PassportPhotoFinder-Portable-1.1.0-Windows.zip",
                "browser_download_url": "https://example.com/portable.zip",
                "size": 90_000_000,
            },
            {
                "name": "PassportPhotoFinder-Setup-1.1.0.exe",
                "browser_download_url": "https://example.com/setup.exe",
                "size": 85_000_000,
            },
            {
                "name": "SHA256SUMS.txt",
                "browser_download_url": "https://example.com/SHA256SUMS.txt",
                "size": 256,
            },
        ],
    }

    # Drafts and prereleases must never trigger OTA updates
    assert parse_release_payload({**base_payload, "draft": True}) is None
    assert parse_release_payload({**base_payload, "prerelease": True}) is None

    info = parse_release_payload(base_payload)
    assert info is not None
    assert info.version == "1.1.0"
    assert info.installer_name == "PassportPhotoFinder-Setup-1.1.0.exe"
    assert info.installer_url == "https://example.com/setup.exe"
    assert info.checksums_url == "https://example.com/SHA256SUMS.txt"


def test_sha256sums_parsing_and_download_verification(tmp_path: Path) -> None:
    fake_exe_bytes = b"MZ-fake-windows-installer-payload" * 2048
    expected_sha = hashlib.sha256(fake_exe_bytes).hexdigest()
    sums_text = f"{expected_sha}  PassportPhotoFinder-Setup-1.1.0.exe\n"

    assert (
        parse_sha256sums(sums_text, "PassportPhotoFinder-Setup-1.1.0.exe")
        == expected_sha
    )
    assert parse_sha256sums(sums_text, "other.exe") is None

    # Serve both installer and SHA256SUMS.txt over localhost
    serve_dir = tmp_path / "server"
    serve_dir.mkdir()
    (serve_dir / "PassportPhotoFinder-Setup-1.1.0.exe").write_bytes(fake_exe_bytes)
    (serve_dir / "SHA256SUMS.txt").write_text(sums_text, encoding="utf-8")
    (serve_dir / "BAD_SUMS.txt").write_text(
        ("0" * 64) + "  PassportPhotoFinder-Setup-1.1.0.exe\n", encoding="utf-8"
    )

    class _QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(serve_dir), **kwargs)

        def log_message(self, format, *args):  # noqa: A002
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _QuietHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        good_update = UpdateInfo(
            version="1.1.0",
            tag_name="v1.1.0",
            release_name="v1.1.0",
            release_notes="Test release",
            html_url="https://example.com",
            installer_url=f"http://127.0.0.1:{port}/PassportPhotoFinder-Setup-1.1.0.exe",
            installer_name="PassportPhotoFinder-Setup-1.1.0.exe",
            installer_size=len(fake_exe_bytes),
            checksums_url=f"http://127.0.0.1:{port}/SHA256SUMS.txt",
            published_at="2026-12-24T00:00:00Z",
        )
        progress_calls: list[tuple[int, int]] = []
        dest = download_installer(
            good_update,
            dest_dir=tmp_path / "dl",
            progress_cb=lambda d, t: progress_calls.append((d, t)),
        )
        assert dest.is_file()
        assert compute_file_sha256(dest) == expected_sha
        assert progress_calls[-1][0] == len(fake_exe_bytes)

        # Corrupted checksum must fail verification and delete temp file
        bad_update = UpdateInfo(
            version="1.1.0",
            tag_name="v1.1.0",
            release_name="v1.1.0",
            release_notes="Tampered",
            html_url="https://example.com",
            installer_url=f"http://127.0.0.1:{port}/PassportPhotoFinder-Setup-1.1.0.exe",
            installer_name="PassportPhotoFinder-Setup-1.1.0.exe",
            installer_size=len(fake_exe_bytes),
            checksums_url=f"http://127.0.0.1:{port}/BAD_SUMS.txt",
            published_at="2026-12-24T00:00:00Z",
        )
        with pytest.raises(ValueError, match="SHA-256 mismatch"):
            download_installer(bad_update, dest_dir=tmp_path / "dl_bad")
    finally:
        server.shutdown()
        server.server_close()


def test_main_window_update_banner_and_skip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from app import config
    from app.face_engine import FaceEngine
    from app.ui.main_window import MainWindow

    monkeypatch.setattr(config, "get_app_data_dir", lambda: tmp_path)
    app = QApplication.instance() or QApplication([])
    win = MainWindow(face_engine=FaceEngine())

    assert win._update_banner.isHidden()

    fake_update = UpdateInfo(
        version="1.2.0",
        tag_name="v1.2.0",
        release_name="Passport Photo Finder v1.2.0",
        release_notes="New OTA release",
        html_url="https://github.com/athiyan-s/Passport_finder/releases/tag/v1.2.0",
        installer_url="https://example.com/setup.exe",
        installer_name="PassportPhotoFinder-Setup-1.2.0.exe",
        installer_size=10_000_000,
        checksums_url=None,
        published_at="2026-12-24T00:00:00Z",
    )
    win._on_update_available(fake_update)
    assert not win._update_banner.isHidden()
    assert "1.2.0" in win._update_banner_lbl.text()

    win._on_skip_version("1.2.0")
    assert win._update_banner.isHidden()
    assert win._settings.skipped_version == "1.2.0"

    win.close()
    assert app is not None

"""In-app OTA Update dialog with release notes, live download progress, and install trigger."""

from __future__ import annotations

import sys
import webbrowser
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from app import APP_NAME, __version__
from app.ui.workers import UpdateDownloadWorker
from app.updater import UpdateInfo, is_msix_store_install, launch_windows_updater


class UpdateDialog(QDialog):
    """Modal dialog guiding the user through downloading and installing an OTA update."""

    skip_version_requested = Signal(str)
    install_started = Signal()  # MainWindow should close so installer upgrades in place

    def __init__(self, update: UpdateInfo, parent=None) -> None:
        super().__init__(parent)
        self._update = update
        self._download_worker: UpdateDownloadWorker | None = None
        self._is_store = is_msix_store_install()

        self.setWindowTitle(f"Update Available — v{update.version}")
        self.setMinimumSize(520, 400)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(14)

        # Header
        title = QLabel(f"New Version Available: {APP_NAME} v{update.version}")
        title.setObjectName("DialogTitle")
        root.addWidget(title)

        sub = QLabel(f"Installed version: v{__version__}  →  Latest version: v{update.version}")
        sub.setObjectName("MutedText")
        root.addWidget(sub)

        # Release notes box
        notes_lbl = QLabel("What's New:")
        notes_lbl.setObjectName("CardHeading")
        root.addWidget(notes_lbl)

        self._notes_box = QTextEdit()
        self._notes_box.setReadOnly(True)
        self._notes_box.setPlainText(update.release_notes or "Bug fixes and improvements.")
        self._notes_box.setStyleSheet(
            "background-color: #f8fafc; border: 1px solid #e2e8f0; "
            "border-radius: 8px; padding: 10px; color: #1e293b;"
        )
        root.addWidget(self._notes_box, 1)

        # Download progress panel (hidden until Update Now is clicked)
        self._progress_frame = QFrame()
        self._progress_frame.setObjectName("MetaBox")
        pf_layout = QVBoxLayout(self._progress_frame)
        pf_layout.setContentsMargins(12, 10, 12, 10)
        pf_layout.setSpacing(6)

        self._progress_lbl = QLabel("Preparing download...")
        self._progress_lbl.setObjectName("MutedText")
        pf_layout.addWidget(self._progress_lbl)

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        pf_layout.addWidget(self._progress_bar)

        self._progress_frame.setVisible(False)
        root.addWidget(self._progress_frame)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self._btn_skip = QPushButton("Skip This Version")
        self._btn_skip.clicked.connect(self._on_skip)

        self._btn_later = QPushButton("Later")
        self._btn_later.clicked.connect(self._on_later)

        if self._is_store:
            primary_text = "Update in Microsoft Store"
        elif sys.platform == "win32" and update.installer_url:
            primary_text = "Download & Install Update"
        else:
            primary_text = "Open Release Page"

        self._btn_update = QPushButton(primary_text)
        self._btn_update.setObjectName("PrimaryButton")
        self._btn_update.setMinimumHeight(40)
        self._btn_update.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_update.clicked.connect(self._on_update_clicked)

        btn_row.addWidget(self._btn_skip)
        btn_row.addStretch()
        btn_row.addWidget(self._btn_later)
        btn_row.addWidget(self._btn_update)
        root.addLayout(btn_row)

    def _on_skip(self) -> None:
        self.skip_version_requested.emit(self._update.version)
        self.reject()

    def _on_later(self) -> None:
        if self._download_worker and self._download_worker.isRunning():
            self._download_worker.request_cancel()
            self._download_worker.wait(2000)
        self.reject()

    def _on_update_clicked(self) -> None:
        # Microsoft Store MSIX builds must update via the Microsoft Store
        if self._is_store:
            webbrowser.open("ms-windows-store://downloadsandupdates")
            self.accept()
            return

        # Standalone Windows .exe install: download, verify SHA-256, launch installer
        if sys.platform == "win32" and self._update.installer_url:
            self._start_download()
            return

        # Non-Windows / source install fallback: open GitHub Releases page
        webbrowser.open(self._update.html_url)
        self.accept()

    def _start_download(self) -> None:
        self._btn_update.setEnabled(False)
        self._btn_skip.setEnabled(False)
        self._btn_later.setText("Cancel")
        self._progress_frame.setVisible(True)
        self._progress_bar.setRange(0, 0)
        self._progress_lbl.setText(f"Downloading {self._update.installer_name}...")

        self._download_worker = UpdateDownloadWorker(self._update)
        self._download_worker.progress_changed.connect(self._on_progress)
        self._download_worker.download_ready.connect(self._on_download_ready)
        self._download_worker.download_failed.connect(self._on_download_failed)
        self._download_worker.start()

    def _on_progress(self, downloaded: int, total: int) -> None:
        mb_done = downloaded / (1024 * 1024)
        if total > 0:
            mb_total = total / (1024 * 1024)
            pct = int(min(100, round((downloaded / total) * 100)))
            self._progress_bar.setRange(0, 100)
            self._progress_bar.setValue(pct)
            self._progress_lbl.setText(
                f"Downloading update: {mb_done:.1f} MB / {mb_total:.1f} MB ({pct}%)"
            )
        else:
            self._progress_lbl.setText(f"Downloading update: {mb_done:.1f} MB...")

    def _on_download_ready(self, installer_path: str) -> None:
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(100)
        self._progress_lbl.setText("Verified! Launching installer and restarting...")

        launched = launch_windows_updater(Path(installer_path), silent=True)
        if launched:
            self.install_started.emit()
            self.accept()
        else:
            QMessageBox.information(
                self,
                "Update Downloaded",
                f"Update downloaded to:\n{installer_path}\n\nPlease run it to finish updating.",
            )
            self.accept()

    def _on_download_failed(self, err: str) -> None:
        self._progress_frame.setVisible(False)
        self._btn_update.setEnabled(True)
        self._btn_skip.setEnabled(True)
        self._btn_later.setText("Later")
        if err == "cancelled":
            return
        QMessageBox.warning(
            self,
            "Update Download Failed",
            f"Could not download the update:\n\n{err}\n\n"
            "You can also download it directly from GitHub Releases.",
        )

    def closeEvent(self, event) -> None:
        if self._download_worker and self._download_worker.isRunning():
            self._download_worker.request_cancel()
            self._download_worker.wait(2000)
        super().closeEvent(event)

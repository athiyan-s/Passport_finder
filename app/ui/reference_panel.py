"""Reference photo upload, drag-and-drop, rotation, and face selector panel."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.face_engine import DetectedFace, FaceEngine
from app.platform_utils import is_supported_image, load_image_bgr


class DropPhotoArea(QLabel):
    """Clickable, drag-and-drop image preview area for the scanned reference photo."""

    file_dropped = Signal(str)
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setObjectName("DropArea")
        self.setFixedHeight(196)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setWordWrap(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._show_placeholder()

    def _show_placeholder(self) -> None:
        self.setPixmap(QPixmap())
        self.setText(
            "Drop Scanned Passport Photo Here\n\n"
            "or click to browse (JPG, PNG, BMP, WEBP)"
        )

    def clear_preview(self) -> None:
        self._show_placeholder()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and is_supported_image(Path(url.toLocalFile())):
                    event.acceptProposedAction()
                    self.setProperty("dragActive", True)
                    self.style().unpolish(self)
                    self.style().polish(self)
                    return
        event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)
        for url in event.mimeData().urls():
            if url.isLocalFile():
                path = Path(url.toLocalFile())
                if is_supported_image(path):
                    self.file_dropped.emit(str(path))
                    event.acceptProposedAction()
                    return
        event.ignore()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class ReferencePhotoPanel(QFrame):
    """Panel for loading, rotating, and selecting a face from the customer's reference photo."""

    reference_changed = Signal(bool)  # True when a valid face is selected and ready

    def __init__(self, face_engine: FaceEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._engine = face_engine
        self._file_path: str | None = None
        self._raw_bgr: np.ndarray | None = None
        self._oriented_bgr: np.ndarray | None = None
        self._rotation_deg: int = 0
        self._faces: list[DetectedFace] = []
        self._selected_index: int = 0

        self.setObjectName("SideCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        title = QLabel("1. Customer Reference Photo")
        title.setObjectName("CardHeading")
        layout.addWidget(title)

        self._drop_area = DropPhotoArea()
        self._drop_area.file_dropped.connect(self.load_reference_file)
        self._drop_area.clicked.connect(self._browse_file)
        layout.addWidget(self._drop_area)

        # Detection feedback status
        self._status_lbl = QLabel("Upload a scanned or photographed passport copy.")
        self._status_lbl.setObjectName("MutedText")
        self._status_lbl.setWordWrap(True)
        layout.addWidget(self._status_lbl)

        # Multi-face switcher (shown only when >1 face found, e.g., 8-copy passport sheet)
        self._face_row = QWidget()
        face_row_layout = QHBoxLayout(self._face_row)
        face_row_layout.setContentsMargins(0, 0, 0, 0)
        face_row_layout.setSpacing(6)

        self._btn_prev_face = QPushButton("Prev")
        self._btn_prev_face.setObjectName("CompactButton")
        self._btn_prev_face.setFixedWidth(72)
        self._btn_prev_face.clicked.connect(lambda: self._cycle_face(-1))

        self._lbl_face_count = QLabel("Face 1 of 1")
        self._lbl_face_count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_face_count.setStyleSheet("font-weight: 600; color: #334155;")

        self._btn_next_face = QPushButton("Next")
        self._btn_next_face.setObjectName("CompactButton")
        self._btn_next_face.setFixedWidth(72)
        self._btn_next_face.clicked.connect(lambda: self._cycle_face(1))

        face_row_layout.addWidget(self._btn_prev_face)
        face_row_layout.addWidget(self._lbl_face_count, 1)
        face_row_layout.addWidget(self._btn_next_face)
        self._face_row.setVisible(False)
        layout.addWidget(self._face_row)

        # Full-width Upload button so nothing ever gets cramped or clipped
        self._btn_upload = QPushButton("Upload / Change Reference Photo")
        self._btn_upload.setObjectName("UploadButton")
        self._btn_upload.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_upload.clicked.connect(self._browse_file)
        layout.addWidget(self._btn_upload)

        # Clean 3-button secondary toolbar row
        tools_row = QHBoxLayout()
        tools_row.setSpacing(6)

        self._btn_rot_l = QPushButton("Rotate L")
        self._btn_rot_l.setObjectName("CompactButton")
        self._btn_rot_l.setToolTip("Rotate reference photo 90° counter-clockwise")
        self._btn_rot_l.setEnabled(False)
        self._btn_rot_l.clicked.connect(lambda: self._rotate(-90))

        self._btn_rot_r = QPushButton("Rotate R")
        self._btn_rot_r.setObjectName("CompactButton")
        self._btn_rot_r.setToolTip("Rotate reference photo 90° clockwise")
        self._btn_rot_r.setEnabled(False)
        self._btn_rot_r.clicked.connect(lambda: self._rotate(90))

        self._btn_clear = QPushButton("Clear")
        self._btn_clear.setObjectName("CompactButton")
        self._btn_clear.setEnabled(False)
        self._btn_clear.clicked.connect(self.clear)

        tools_row.addWidget(self._btn_rot_l, 1)
        tools_row.addWidget(self._btn_rot_r, 1)
        tools_row.addWidget(self._btn_clear, 1)
        layout.addLayout(tools_row)

    @property
    def file_path(self) -> str | None:
        return self._file_path

    @property
    def oriented_image_bgr(self) -> np.ndarray | None:
        return self._oriented_bgr

    @property
    def selected_face(self) -> DetectedFace | None:
        if 0 <= self._selected_index < len(self._faces):
            return self._faces[self._selected_index]
        return None

    def _browse_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Customer Reference Photo",
            "",
            "Images (*.jpg *.jpeg *.png *.bmp *.webp);;All Files (*)",
        )
        if path:
            self.load_reference_file(path)

    def load_reference_file(self, path: str) -> None:
        img = load_image_bgr(path, max_dim=1600)
        if img is None:
            self._set_status("Could not open this image file.", is_error=True)
            return

        self._file_path = path
        self._raw_bgr = img
        self._rotation_deg = 0
        self._detect_faces(auto_orient=True)

    def _rotate(self, delta_deg: int) -> None:
        if self._raw_bgr is None:
            return
        self._rotation_deg = (self._rotation_deg + delta_deg) % 360
        self._detect_faces(auto_orient=False)

    def _detect_faces(self, auto_orient: bool) -> None:
        if self._raw_bgr is None:
            return
        oriented, faces, applied_rot = self._engine.extract_reference_faces(
            self._raw_bgr,
            manual_rotation=self._rotation_deg,
            auto_orient=auto_orient,
        )
        self._oriented_bgr = oriented
        self._rotation_deg = applied_rot
        self._faces = faces
        self._selected_index = 0

        self._btn_rot_l.setEnabled(True)
        self._btn_rot_r.setEnabled(True)
        self._btn_clear.setEnabled(True)

        if not faces:
            self._face_row.setVisible(False)
            self._set_status(
                "No face detected. Try rotating or cropping closer to the photo.",
                is_error=True,
            )
            self._render_preview()
            self.reference_changed.emit(False)
            return

        self._face_row.setVisible(len(faces) > 1)
        self._update_face_counter()

        rot_note = f" (auto-rotated {applied_rot}°)" if auto_orient and applied_rot != 0 else ""
        conf_pct = int(round(faces[0].det_score * 100))
        if len(faces) == 1:
            self._set_status(
                f"Face ready ({conf_pct}% confidence){rot_note}.",
                is_ok=True,
            )
        else:
            self._set_status(
                f"{len(faces)} faces detected{rot_note}. Green box will be matched.",
                is_ok=True,
            )
        self._render_preview()
        self.reference_changed.emit(True)

    def _cycle_face(self, step: int) -> None:
        if not self._faces:
            return
        self._selected_index = (self._selected_index + step) % len(self._faces)
        self._update_face_counter()
        self._render_preview()
        self.reference_changed.emit(True)

    def _update_face_counter(self) -> None:
        if self._faces:
            self._lbl_face_count.setText(
                f"Face {self._selected_index + 1} of {len(self._faces)}"
            )

    def _render_preview(self) -> None:
        if self._oriented_bgr is None:
            self._drop_area.clear_preview()
            return
        vis = self._oriented_bgr.copy()
        thickness = max(2, int(round(max(vis.shape[:2]) / 180.0)))
        for idx, face in enumerate(self._faces):
            x, y, w, h = face.bbox
            if idx == self._selected_index:
                color = (46, 185, 80)  # Crisp emerald green BGR
                t = thickness + 1
            else:
                color = (180, 180, 180)
                t = max(1, thickness - 1)
            cv2.rectangle(vis, (x, y), (x + w, y + h), color, t)

        rgb = cv2.cvtColor(vis, cv2.COLOR_BGR2RGB)
        ih, iw, ch = rgb.shape
        qimg = QImage(rgb.data, iw, ih, ch * iw, QImage.Format.Format_RGB888).copy()
        pix = QPixmap.fromImage(qimg)
        target_w = max(220, min(300, self._drop_area.width() - 16))
        target_h = max(160, self._drop_area.height() - 16)
        self._drop_area.setPixmap(
            pix.scaled(
                target_w,
                target_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _set_status(
        self, text: str, is_ok: bool = False, is_error: bool = False
    ) -> None:
        self._status_lbl.setText(text)
        if is_ok:
            self._status_lbl.setStyleSheet("color: #15803d; font-weight: 600;")
        elif is_error:
            self._status_lbl.setStyleSheet("color: #dc2626; font-weight: 600;")
        else:
            self._status_lbl.setStyleSheet("")

    def clear(self) -> None:
        self._file_path = None
        self._raw_bgr = None
        self._oriented_bgr = None
        self._rotation_deg = 0
        self._faces = []
        self._selected_index = 0
        self._face_row.setVisible(False)
        self._btn_rot_l.setEnabled(False)
        self._btn_rot_r.setEnabled(False)
        self._btn_clear.setEnabled(False)
        self._drop_area.clear_preview()
        self._set_status("Upload a scanned or photographed passport copy.")
        self.reference_changed.emit(False)

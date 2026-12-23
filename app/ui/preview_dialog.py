"""Side-by-side comparison dialog for verifying a matched studio photo against the scanned reference."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from app.crawler import SearchMatch
from app.platform_utils import load_image_bgr, open_file_default, reveal_in_file_manager


def bgr_to_qpixmap(img_bgr: np.ndarray, max_w: int, max_h: int) -> QPixmap:
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    h, w, ch = rgb.shape
    qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888).copy()
    pix = QPixmap.fromImage(qimg)
    return pix.scaled(
        max_w,
        max_h,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


class ComparePreviewDialog(QDialog):
    """Side-by-side viewer showing the scanned reference photo next to the studio archive match."""

    def __init__(
        self,
        match: SearchMatch,
        reference_bgr: np.ndarray | None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._match = match
        self.setWindowTitle(f"Photo Match — {match.photo_number} ({match.match_percent}%)")
        self.setMinimumSize(840, 580)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # Header summary
        header = QHBoxLayout()
        photo_kind = (
            f"Passport Sheet ({match.matching_faces} copies)"
            if match.is_passport_sheet
            else "Single Photo"
        )
        title = QLabel(f"Photo: {match.photo_number}  •  {photo_kind}")
        title.setObjectName("DialogTitle")
        header.addWidget(title)
        header.addStretch()

        badge = QLabel(f"{match.match_percent}% Match  •  {match.quality_label}")
        badge.setObjectName("MatchBadgeLarge")
        header.addWidget(badge)
        root.addLayout(header)

        # Side-by-side image panes
        images_row = QHBoxLayout()
        images_row.setSpacing(16)

        ref_card = self._build_image_box("Customer Reference", reference_bgr)
        cand_bgr = load_image_bgr(match.file_path, max_dim=1000)
        if cand_bgr is not None:
            ch, cw = cand_bgr.shape[:2]
            nx, ny, nw, nh = match.norm_bbox
            x1, y1 = int(nx * cw), int(ny * ch)
            x2, y2 = int((nx + nw) * cw), int((ny + nh) * ch)
            cand_vis = cand_bgr.copy()
            cv2.rectangle(cand_vis, (x1, y1), (x2, y2), (46, 185, 80), 3)
        else:
            cand_vis = None

        cand_card = self._build_image_box(
            f"Studio Archive ({Path(match.file_path).name})", cand_vis
        )
        images_row.addWidget(ref_card, 1)
        images_row.addWidget(cand_card, 1)
        root.addLayout(images_row, 1)

        # Metadata panel
        meta_frame = QFrame()
        meta_frame.setObjectName("MetaBox")
        meta_layout = QVBoxLayout(meta_frame)
        meta_layout.setContentsMargins(14, 12, 14, 12)
        meta_layout.setSpacing(4)

        date_src = "from folder name" if match.date_source == "folder" else "from file date"
        meta_lines = [
            f"<b>Photo Number / Name:</b> {match.photo_number} ({Path(match.file_path).name})",
            f"<b>Photo Type:</b> {photo_kind}",
            f"<b>Date:</b> {match.effective_date} ({date_src})",
            f"<b>Studio Folder:</b> {match.relative_folder}",
            f"<b>Full Path:</b> {match.file_path}",
            f"<b>Confidence:</b> {match.match_percent}% (cosine {match.face_similarity:.3f})",
        ]
        for html in meta_lines:
            lbl = QLabel(html)
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lbl.setWordWrap(True)
            meta_layout.addWidget(lbl)
        root.addWidget(meta_frame)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        btn_explorer = QPushButton("Open in File Explorer")
        btn_explorer.setObjectName("PrimaryButton")
        btn_explorer.setMinimumHeight(38)
        btn_explorer.clicked.connect(
            lambda: reveal_in_file_manager(self._match.file_path)
        )

        btn_open = QPushButton("Open Original Photo")
        btn_open.setMinimumHeight(38)
        btn_open.clicked.connect(lambda: open_file_default(self._match.file_path))

        btn_copy = QPushButton("Copy File Path")
        btn_copy.setMinimumHeight(38)
        btn_copy.clicked.connect(self._copy_path)

        btn_close = QPushButton("Close")
        btn_close.setMinimumHeight(38)
        btn_close.clicked.connect(self.accept)

        btn_row.addWidget(btn_explorer)
        btn_row.addWidget(btn_open)
        btn_row.addWidget(btn_copy)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

    def _build_image_box(self, title: str, img_bgr: np.ndarray | None) -> QFrame:
        frame = QFrame()
        frame.setObjectName("PreviewCard")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(8)

        lbl_title = QLabel(title)
        lbl_title.setObjectName("SectionSubtitle")
        lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl_title)

        img_label = QLabel()
        img_label.setObjectName("ThumbBox")
        img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        img_label.setMinimumSize(320, 290)
        if img_bgr is not None:
            img_label.setPixmap(bgr_to_qpixmap(img_bgr, 360, 320))
        else:
            img_label.setText("Unable to load preview")
        layout.addWidget(img_label, 1)
        return frame

    def _copy_path(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._match.file_path)

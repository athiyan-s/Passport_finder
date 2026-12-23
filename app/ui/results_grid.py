"""Responsive match results grid displaying live studio photo matches."""

from __future__ import annotations

import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.crawler import SearchMatch
from app.platform_utils import reveal_in_file_manager


def load_thumbnail_pixmap(file_path: str, max_w: int = 228, max_h: int = 180) -> QPixmap:
    """Load a crisp thumbnail pixmap safely using Pillow EXIF orientation."""
    from PIL import Image, ImageOps

    try:
        with Image.open(file_path) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode != "RGB":
                im = im.convert("RGB")
            im.thumbnail((max_w * 2, max_h * 2), Image.Resampling.LANCZOS)
            w, h = im.size
            data = im.tobytes("raw", "RGB")
            qimg = QImage(data, w, h, w * 3, QImage.Format.Format_RGB888).copy()
            return QPixmap.fromImage(qimg).scaled(
                max_w,
                max_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
    except Exception:
        return QPixmap()


class MatchCard(QFrame):
    """Single studio photo match card with thumbnail, type badge, metadata, and Explorer action."""

    preview_requested = Signal(object)  # SearchMatch

    def __init__(self, match: SearchMatch, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.match = match
        self.setObjectName("MatchCard")
        self.setFixedWidth(256)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # Top row: Match % badge + Photo type pill (Passport Sheet vs Single Photo)
        top_row = QHBoxLayout()
        top_row.setSpacing(6)

        badge = QLabel(f"{match.match_percent}% Match")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if match.match_percent >= 95:
            badge_bg, badge_fg, badge_bd = "#dcfce7", "#15803d", "#bbf7d0"
        elif match.match_percent > 90:
            badge_bg, badge_fg, badge_bd = "#dbeafe", "#1d4ed8", "#bfdbfe"
        else:
            badge_bg, badge_fg, badge_bd = "#fef3c7", "#b45309", "#fde68a"
        badge.setStyleSheet(
            f"background-color: {badge_bg}; color: {badge_fg}; "
            f"border: 1px solid {badge_bd}; border-radius: 10px; "
            "padding: 2px 9px; font-weight: 700; font-size: 11.5px;"
        )
        top_row.addWidget(badge)
        top_row.addStretch()

        if match.is_passport_sheet:
            type_lbl = QLabel(f"Sheet ({match.matching_faces}x)")
            type_lbl.setStyleSheet(
                "background-color: #ede9fe; color: #6d28d9; "
                "border: 1px solid #ddd6fe; border-radius: 10px; "
                "padding: 2px 8px; font-weight: 700; font-size: 11px;"
            )
            type_lbl.setToolTip(
                f"Ready-to-print passport sheet with {match.matching_faces} matching copies"
            )
        else:
            type_lbl = QLabel("Single Photo")
            type_lbl.setStyleSheet(
                "background-color: #f1f5f9; color: #475569; "
                "border: 1px solid #e2e8f0; border-radius: 10px; "
                "padding: 2px 8px; font-weight: 600; font-size: 11px;"
            )
        top_row.addWidget(type_lbl)
        layout.addLayout(top_row)

        # Framed thumbnail (clickable for side-by-side comparison)
        thumb_lbl = QLabel()
        thumb_lbl.setObjectName("ThumbBox")
        thumb_lbl.setFixedSize(230, 180)
        thumb_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        pix = load_thumbnail_pixmap(match.file_path, 224, 174)
        if not pix.isNull():
            thumb_lbl.setPixmap(pix)
        else:
            thumb_lbl.setText("Preview unavailable")
        thumb_lbl.mousePressEvent = lambda _e: self.preview_requested.emit(self.match)  # type: ignore[assignment]
        layout.addWidget(thumb_lbl, alignment=Qt.AlignmentFlag.AlignCenter)

        # Photo number + date row
        info_row = QHBoxLayout()
        info_row.setSpacing(6)
        photo_num = match.photo_number
        if len(photo_num) > 16:
            photo_num = photo_num[:15] + "…"
        name_lbl = QLabel(photo_num)
        name_lbl.setObjectName("PhotoNumber")
        name_lbl.setToolTip(Path(match.file_path).name)
        info_row.addWidget(name_lbl, 1)

        date_lbl = QLabel(self._format_date(match.effective_date))
        date_lbl.setObjectName("CardDate")
        info_row.addWidget(date_lbl)
        layout.addLayout(info_row)

        # Studio relative folder
        folder_text = match.relative_folder
        if len(folder_text) > 32:
            folder_text = "…" + folder_text[-30:]
        folder_lbl = QLabel(folder_text)
        folder_lbl.setObjectName("FolderPath")
        folder_lbl.setToolTip(match.file_path)
        layout.addWidget(folder_lbl)

        # Action buttons
        actions = QHBoxLayout()
        actions.setSpacing(8)

        btn_explorer = QPushButton("Show in Explorer")
        btn_explorer.setObjectName("ExplorerButton")
        btn_explorer.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_explorer.clicked.connect(
            lambda: reveal_in_file_manager(self.match.file_path)
        )

        btn_compare = QPushButton("Compare")
        btn_compare.setObjectName("CompactButton")
        btn_compare.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_compare.clicked.connect(lambda: self.preview_requested.emit(self.match))

        actions.addWidget(btn_explorer, 3)
        actions.addWidget(btn_compare, 2)
        layout.addLayout(actions)

    @staticmethod
    def _format_date(iso_date: str) -> str:
        try:
            d = datetime.date.fromisoformat(iso_date)
            return d.strftime("%d %b %Y")
        except ValueError:
            return iso_date


class ResultsGrid(QScrollArea):
    """Scrollable, reflowing grid of MatchCard widgets with live sorting and type filters."""

    preview_requested = Signal(object)  # SearchMatch

    def __init__(self, max_display: int = 60, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._max_display = max_display
        self._matches: list[SearchMatch] = []
        self._cards: dict[str, MatchCard] = {}
        self._sort_mode: str = "best_match"
        self._type_filter: str = "all"  # "all" | "sheets" | "single"
        self._target_date: datetime.date | None = None
        self._columns: int = 3

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setObjectName("ResultsScroll")

        self._container = QWidget()
        self._container.setObjectName("ResultsContainer")
        self._vbox = QVBoxLayout(self._container)
        self._vbox.setContentsMargins(2, 2, 6, 12)
        self._vbox.setSpacing(12)

        self._empty_label = QLabel()
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setObjectName("EmptyState")
        self._empty_label.setWordWrap(True)
        self._vbox.addWidget(self._empty_label)

        self._grid_host = QWidget()
        self._grid = QGridLayout(self._grid_host)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(14)
        self._grid.setVerticalSpacing(14)
        self._grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._vbox.addWidget(self._grid_host)
        self._vbox.addStretch(1)

        self.setWidget(self._container)
        self.show_welcome_state()

    def show_welcome_state(self) -> None:
        self._clear_cards()
        self._grid_host.setVisible(False)
        self._empty_label.setVisible(True)
        self._empty_label.setText(
            "Ready to Find Customer Passport Photos\n\n"
            "1. Select your studio's Home Directory above.\n"
            "2. Drop or upload the customer's scanned passport photo on the left.\n"
            "3. Search Latest → Oldest or enter an estimated photo date.\n\n"
            "Only high-confidence matches (> 90%) are shown by default, with ready-to-print\n"
            "passport sheets clearly badged and prioritized."
        )

    def show_searching_empty_state(self) -> None:
        self._clear_cards()
        self._grid_host.setVisible(False)
        self._empty_label.setVisible(True)
        self._empty_label.setText(
            "Scanning studio archive...\n\n"
            "Matching photos (> 90%) will appear here live as they are discovered."
        )

    def show_no_matches_state(self, scanned_count: int, min_pct: int) -> None:
        if self._matches:
            return
        self._grid_host.setVisible(False)
        self._empty_label.setVisible(True)
        self._empty_label.setText(
            f"No photos matched above {min_pct}% across {scanned_count:,} scanned image(s).\n\n"
            "Tips:\n"
            "• For faded or older printed scans, try lowering Minimum Match to 'Above 85%'.\n"
            "• Verify the green box on the left highlights the customer's face cleanly.\n"
            "• If using an Estimated Date range, try widening the range to 'All dates'."
        )

    def set_sort_mode(
        self, sort_mode: str, target_date: datetime.date | None = None
    ) -> None:
        self._sort_mode = sort_mode
        self._target_date = target_date
        if self._matches:
            self._reflow()

    def set_type_filter(self, type_filter: str) -> None:
        self._type_filter = type_filter
        if self._matches:
            self._reflow()

    def add_match(self, match: SearchMatch) -> None:
        if match.file_path in self._cards:
            return
        if len(self._matches) >= self._max_display:
            lowest = min(self._matches, key=lambda m: m.rank_score)
            if match.rank_score <= lowest.rank_score:
                return
            self._matches.remove(lowest)
            old_card = self._cards.pop(lowest.file_path, None)
            if old_card is not None:
                old_card.setParent(None)
                old_card.deleteLater()

        self._matches.append(match)
        card = MatchCard(match)
        card.preview_requested.connect(self.preview_requested.emit)
        self._cards[match.file_path] = card
        self._reflow()

    def _clear_cards(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._matches.clear()
        self._cards.clear()

    def _filtered_and_sorted(self) -> list[SearchMatch]:
        items = self._matches
        if self._type_filter == "sheets":
            items = [m for m in items if m.is_passport_sheet]
        elif self._type_filter == "single":
            items = [m for m in items if not m.is_passport_sheet]

        if self._sort_mode == "newest":
            return sorted(
                items,
                key=lambda m: (m.effective_date, m.rank_score),
                reverse=True,
            )
        if self._sort_mode == "closest_date" and self._target_date is not None:
            td = self._target_date

            def _dist(m: SearchMatch) -> tuple:
                try:
                    d = datetime.date.fromisoformat(m.effective_date)
                    return (abs((d - td).days), -m.rank_score)
                except ValueError:
                    return (999999, -m.rank_score)

            return sorted(items, key=_dist)
        return sorted(items, key=lambda m: m.rank_score, reverse=True)

    def _compute_columns(self) -> int:
        avail = max(260, self.viewport().width() - 12)
        card_slot = 270
        return max(1, avail // card_slot)

    def _reflow(self) -> None:
        cols = self._compute_columns()
        self._columns = cols

        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setVisible(False)

        ordered = self._filtered_and_sorted()[: self._max_display]
        if not ordered and self._matches:
            self._grid_host.setVisible(False)
            self._empty_label.setVisible(True)
            label_name = "Passport Sheets" if self._type_filter == "sheets" else "Single Photos"
            self._empty_label.setText(
                f"No matched photos under '{label_name}'. Switch filter to 'All' to view all matches."
            )
            return

        if ordered:
            self._empty_label.setVisible(False)
            self._grid_host.setVisible(True)

        for idx, m in enumerate(ordered):
            card = self._cards.get(m.file_path)
            if card is None:
                continue
            r, c = divmod(idx, cols)
            self._grid.addWidget(card, r, c)
            card.setVisible(True)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        new_cols = self._compute_columns()
        if new_cols != self._columns and self._matches:
            self._reflow()

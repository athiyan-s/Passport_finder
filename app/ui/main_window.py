"""Main application window for Passport Photo Finder."""

from __future__ import annotations

import datetime
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME, __version__
from app.config import AppSettings, get_database_path
from app.crawler import SearchMatch, SearchProgress
from app.database import EmbeddingCache
from app.face_engine import FaceEngine
from app.ui.preview_dialog import ComparePreviewDialog
from app.ui.reference_panel import ReferencePhotoPanel
from app.ui.results_grid import ResultsGrid
from app.ui.update_dialog import UpdateDialog
from app.ui.workers import IndexWorker, SearchWorker, UpdateCheckWorker
from app.updater import UpdateInfo

MIN_MATCH_PRESETS: list[tuple[str, int]] = [
    ("Above 90% (Default — High Accuracy)", 90),
    ("Above 95% (Exact Print Only)", 95),
    ("Above 85% (Faded / Old Scans)", 85),
    ("Above 80% (Broad Search)", 80),
]

DATE_WINDOW_OPTIONS: list[tuple[str, int]] = [
    ("All dates (closest first)", 0),
    ("Within ± 15 days", 15),
    ("Within ± 30 days (1 month)", 30),
    ("Within ± 90 days (3 months)", 90),
    ("Within ± 180 days (6 months)", 180),
    ("Within ± 365 days (1 year)", 365),
]


class MainWindow(QMainWindow):
    """Studio workstation UI for matching scanned passport photos against archive folders."""

    def __init__(self, face_engine: FaceEngine) -> None:
        super().__init__()
        self._engine = face_engine
        self._settings = AppSettings.load()
        self._cache = EmbeddingCache(get_database_path())
        self._search_worker: SearchWorker | None = None
        self._index_worker: IndexWorker | None = None
        self._update_worker: UpdateCheckWorker | None = None
        self._available_update: UpdateInfo | None = None

        self.setWindowTitle(f"{APP_NAME} v{__version__}")
        self.resize(1280, 820)
        self.setMinimumSize(1020, 680)

        self._build_ui()
        self._apply_saved_settings()
        self._refresh_cache_stats()
        self._update_search_button_state()

        # Quietly check for OTA updates 2s after startup if enabled (offline-safe)
        if self._settings.auto_check_updates:
            QTimer.singleShot(2000, lambda: self._check_for_updates(manual=False))

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ── Top Header Bar ──
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(20, 12, 20, 12)
        top_layout.setSpacing(12)

        badge = QLabel("PF")
        badge.setObjectName("BrandBadge")
        top_layout.addWidget(badge)

        brand = QLabel(APP_NAME)
        brand.setObjectName("AppTitle")
        top_layout.addWidget(brand)

        top_layout.addSpacing(8)

        home_lbl = QLabel("Home Folder:")
        home_lbl.setObjectName("MutedText")
        top_layout.addWidget(home_lbl)

        self._home_input = QLineEdit()
        self._home_input.setObjectName("HomeInput")
        self._home_input.setReadOnly(True)
        self._home_input.setPlaceholderText(
            "Select the studio folder containing your dated photo archive..."
        )
        top_layout.addWidget(self._home_input, 1)

        self._btn_choose_home = QPushButton("Change Folder")
        self._btn_choose_home.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_choose_home.clicked.connect(self._choose_home_directory)
        top_layout.addWidget(self._btn_choose_home)

        self._cache_pill = QLabel("0 indexed")
        self._cache_pill.setObjectName("CachePill")
        self._cache_pill.setToolTip(
            "Photos already analyzed are cached locally for instant repeat searches."
        )
        top_layout.addWidget(self._cache_pill)

        self._btn_index = QPushButton("Pre-Index Archive")
        self._btn_index.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_index.setToolTip(
            "Pre-index all photos in the Home Folder so future searches finish in under a second."
        )
        self._btn_index.clicked.connect(self._toggle_indexing)
        top_layout.addWidget(self._btn_index)

        self._btn_version = QPushButton(f"v{__version__} • Check Updates")
        self._btn_version.setObjectName("VersionButton")
        self._btn_version.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_version.setToolTip("Check online for a newer version of Passport Photo Finder")
        self._btn_version.clicked.connect(lambda: self._check_for_updates(manual=True))
        top_layout.addWidget(self._btn_version)

        main_layout.addWidget(top_bar)

        # ── Collapsible OTA Update Banner (shown only when a newer published release exists) ──
        self._update_banner = QFrame()
        self._update_banner.setObjectName("UpdateBanner")
        ub_layout = QHBoxLayout(self._update_banner)
        ub_layout.setContentsMargins(20, 8, 20, 8)
        ub_layout.setSpacing(10)

        self._update_banner_lbl = QLabel("A new update is available.")
        self._update_banner_lbl.setObjectName("UpdateBannerText")
        ub_layout.addWidget(self._update_banner_lbl, 1)

        btn_update_now = QPushButton("Update Now")
        btn_update_now.setObjectName("UpdateNowButton")
        btn_update_now.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_update_now.clicked.connect(self._open_update_dialog)
        ub_layout.addWidget(btn_update_now)

        btn_dismiss_update = QPushButton("Later")
        btn_dismiss_update.setObjectName("CompactButton")
        btn_dismiss_update.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_dismiss_update.clicked.connect(lambda: self._update_banner.setVisible(False))
        ub_layout.addWidget(btn_dismiss_update)

        self._update_banner.setVisible(False)
        main_layout.addWidget(self._update_banner)

        # ── Main Content Split ──
        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(18, 16, 18, 16)
        body_layout.setSpacing(18)

        # Left Controls Sidebar (fixed 376px, zero horizontal clipping)
        sidebar_scroll = QScrollArea()
        sidebar_scroll.setObjectName("SidebarScroll")
        sidebar_scroll.setWidgetResizable(True)
        sidebar_scroll.setFrameShape(QFrame.Shape.NoFrame)
        sidebar_scroll.setFixedWidth(376)
        sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        sidebar = QWidget()
        sidebar.setObjectName("SidebarContent")
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(0, 0, 8, 8)
        side_layout.setSpacing(12)

        # Step 1: Reference Photo Panel
        self._ref_panel = ReferencePhotoPanel(self._engine)
        self._ref_panel.reference_changed.connect(self._on_reference_changed)
        side_layout.addWidget(self._ref_panel)

        # Step 2: Search Order
        order_card = QFrame()
        order_card.setObjectName("SideCard")
        order_layout = QVBoxLayout(order_card)
        order_layout.setContentsMargins(14, 14, 14, 14)
        order_layout.setSpacing(8)

        lbl_order = QLabel("2. Search Order")
        lbl_order.setObjectName("CardHeading")
        order_layout.addWidget(lbl_order)

        self._rb_latest = QRadioButton("Latest → Oldest (Newest first)")
        self._rb_latest.setChecked(True)
        self._rb_latest.toggled.connect(self._on_search_mode_changed)
        order_layout.addWidget(self._rb_latest)

        self._rb_estimated = QRadioButton("Around Estimated Photo Date")
        self._rb_estimated.toggled.connect(self._on_search_mode_changed)
        order_layout.addWidget(self._rb_estimated)

        self._date_controls = QWidget()
        dc_layout = QVBoxLayout(self._date_controls)
        dc_layout.setContentsMargins(20, 4, 0, 0)
        dc_layout.setSpacing(8)

        date_row = QHBoxLayout()
        lbl_est = QLabel("Date:")
        lbl_est.setObjectName("MutedText")
        lbl_est.setFixedWidth(48)
        self._date_edit = QDateEdit()
        self._date_edit.setCalendarPopup(True)
        self._date_edit.setDisplayFormat("dd MMM yyyy")
        self._date_edit.setDate(QDate.currentDate().addMonths(-3))
        date_row.addWidget(lbl_est)
        date_row.addWidget(self._date_edit, 1)
        dc_layout.addLayout(date_row)

        range_row = QHBoxLayout()
        lbl_rng = QLabel("Range:")
        lbl_rng.setObjectName("MutedText")
        lbl_rng.setFixedWidth(48)
        self._window_combo = QComboBox()
        for label, days in DATE_WINDOW_OPTIONS:
            self._window_combo.addItem(label, days)
        self._window_combo.currentIndexChanged.connect(self._save_settings)
        range_row.addWidget(lbl_rng)
        range_row.addWidget(self._window_combo, 1)
        dc_layout.addLayout(range_row)

        self._date_controls.setVisible(False)
        order_layout.addWidget(self._date_controls)
        side_layout.addWidget(order_card)

        # Step 3: Minimum Match Filter (default > 90%)
        filter_card = QFrame()
        filter_card.setObjectName("SideCard")
        filter_layout = QVBoxLayout(filter_card)
        filter_layout.setContentsMargins(14, 12, 14, 14)
        filter_layout.setSpacing(6)

        lbl_sens = QLabel("3. Minimum Match Threshold")
        lbl_sens.setObjectName("CardHeading")
        filter_layout.addWidget(lbl_sens)

        self._min_match_combo = QComboBox()
        for label, pct in MIN_MATCH_PRESETS:
            self._min_match_combo.addItem(label, pct)
        self._min_match_combo.setCurrentIndex(0)
        self._min_match_combo.currentIndexChanged.connect(self._save_settings)
        filter_layout.addWidget(self._min_match_combo)
        side_layout.addWidget(filter_card)

        # Primary Search / Stop Button
        self._btn_search = QPushButton("Find Matching Photos")
        self._btn_search.setObjectName("PrimaryButton")
        self._btn_search.setMinimumHeight(46)
        self._btn_search.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_search.clicked.connect(self._toggle_search)
        side_layout.addWidget(self._btn_search)

        side_layout.addStretch(1)
        sidebar_scroll.setWidget(sidebar)
        body_layout.addWidget(sidebar_scroll)

        # ── Right Pane: Status & Filter Toolbar + Live Results Grid ──
        right_pane = QWidget()
        right_layout = QVBoxLayout(right_pane)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(12)

        status_frame = QFrame()
        status_frame.setObjectName("StatusBarFrame")
        status_vbox = QVBoxLayout(status_frame)
        status_vbox.setContentsMargins(16, 12, 16, 12)
        status_vbox.setSpacing(8)

        # Row 1: Headline + detail counter
        self._status_headline = QLabel("Ready — Upload a customer reference photo to start.")
        self._status_headline.setObjectName("StatusHeadline")
        status_vbox.addWidget(self._status_headline)

        # Sleek 5px progress bar — visible ONLY while searching or indexing
        self._progress_bar = QProgressBar()
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setRange(0, 0)
        self._progress_bar.setVisible(False)
        status_vbox.addWidget(self._progress_bar)

        # Row 2: Detail text on left + Type filter pills & Sort on right
        controls_row = QHBoxLayout()
        controls_row.setSpacing(8)

        self._status_detail = QLabel(
            "Showing matches > 90% — ready-to-print passport sheets are badged and ranked first."
        )
        self._status_detail.setObjectName("MutedText")
        controls_row.addWidget(self._status_detail, 1)

        # Type filter pills: All | Passport Sheets | Single Photos
        self._filter_group = QButtonGroup(self)
        self._filter_group.setExclusive(True)
        for text, key in (
            ("All", "all"),
            ("Passport Sheets", "sheets"),
            ("Single Photos", "single"),
        ):
            pill = QPushButton(text)
            pill.setObjectName("FilterPill")
            pill.setCheckable(True)
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.setProperty("filterKey", key)
            if key == "all":
                pill.setChecked(True)
            pill.clicked.connect(lambda _checked, k=key: self._on_type_filter_changed(k))
            self._filter_group.addButton(pill)
            controls_row.addWidget(pill)

        lbl_sort = QLabel("Sort:")
        lbl_sort.setObjectName("MutedText")
        controls_row.addWidget(lbl_sort)

        self._sort_combo = QComboBox()
        self._sort_combo.setMinimumWidth(140)
        self._sort_combo.addItem("Best Match", "best_match")
        self._sort_combo.addItem("Newest Date", "newest")
        self._sort_combo.addItem("Closest Date", "closest_date")
        self._sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        controls_row.addWidget(self._sort_combo)
        status_vbox.addLayout(controls_row)

        right_layout.addWidget(status_frame)

        self._results_grid = ResultsGrid(max_display=self._settings.max_results)
        self._results_grid.preview_requested.connect(self._open_compare_dialog)
        right_layout.addWidget(self._results_grid, 1)

        body_layout.addWidget(right_pane, 1)
        main_layout.addWidget(body, 1)

    def _apply_saved_settings(self) -> None:
        if self._settings.home_directory and Path(self._settings.home_directory).is_dir():
            self._home_input.setText(self._settings.home_directory)

        if self._settings.search_mode == "estimated_date":
            self._rb_estimated.setChecked(True)
        else:
            self._rb_latest.setChecked(True)
        self._date_controls.setVisible(self._rb_estimated.isChecked())

        for idx, (_, days) in enumerate(DATE_WINDOW_OPTIONS):
            if days == self._settings.date_window_days:
                self._window_combo.setCurrentIndex(idx)
                break

        best_idx = 0
        min_diff = 999
        for idx, (_, pct) in enumerate(MIN_MATCH_PRESETS):
            if abs(pct - self._settings.min_match_percent) < min_diff:
                min_diff = abs(pct - self._settings.min_match_percent)
                best_idx = idx
        self._min_match_combo.setCurrentIndex(best_idx)

    def _save_settings(self) -> None:
        self._settings.home_directory = self._home_input.text().strip()
        self._settings.search_mode = (
            "estimated_date" if self._rb_estimated.isChecked() else "latest_first"
        )
        self._settings.date_window_days = int(self._window_combo.currentData() or 0)
        self._settings.min_match_percent = int(self._min_match_combo.currentData() or 90)
        self._settings.save()

    def _choose_home_directory(self) -> None:
        start_dir = self._home_input.text().strip() or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Studio Photo Home Directory", start_dir
        )
        if chosen:
            self._home_input.setText(chosen)
            self._save_settings()
            self._refresh_cache_stats()
            self._update_search_button_state()

    def _refresh_cache_stats(self) -> None:
        home = self._home_input.text().strip()
        if not home or not Path(home).is_dir():
            self._cache_pill.setText("0 indexed")
            return
        stats = self._cache.get_stats(home)
        self._cache_pill.setText(f"{stats.total_files:,} indexed")

    def _on_reference_changed(self, _is_ready: bool) -> None:
        self._update_search_button_state()

    def _on_search_mode_changed(self) -> None:
        is_est = self._rb_estimated.isChecked()
        self._date_controls.setVisible(is_est)
        self._save_settings()

    def _get_selected_target_date(self) -> datetime.date | None:
        if not self._rb_estimated.isChecked():
            return None
        qd = self._date_edit.date()
        return datetime.date(qd.year(), qd.month(), qd.day())

    def _on_sort_changed(self) -> None:
        sort_mode = str(self._sort_combo.currentData() or "best_match")
        self._results_grid.set_sort_mode(sort_mode, self._get_selected_target_date())

    def _on_type_filter_changed(self, filter_key: str) -> None:
        self._results_grid.set_type_filter(filter_key)

    def _is_busy_indexing(self) -> bool:
        return self._index_worker is not None and self._index_worker.isRunning()

    def _is_busy_searching(self) -> bool:
        return self._search_worker is not None and self._search_worker.isRunning()

    def _update_search_button_state(self) -> None:
        if self._is_busy_searching():
            self._btn_search.setText("Stop Search")
            self._btn_search.setObjectName("StopButton")
            self._btn_search.setEnabled(True)
            self._repolish(self._btn_search)
            return

        self._btn_search.setText("Find Matching Photos")
        self._btn_search.setObjectName("PrimaryButton")
        has_home = bool(self._home_input.text().strip()) and Path(
            self._home_input.text().strip()
        ).is_dir()
        has_face = self._ref_panel.selected_face is not None
        self._btn_search.setEnabled(has_home and has_face and not self._is_busy_indexing())
        self._repolish(self._btn_search)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # ── Live Search Flow ──

    def _toggle_search(self) -> None:
        if self._is_busy_searching() and self._search_worker is not None:
            self._search_worker.request_stop()
            self._status_headline.setText("Stopping search...")
            self._btn_search.setEnabled(False)
            return
        self._start_search()

    def _start_search(self) -> None:
        home = self._home_input.text().strip()
        ref_face = self._ref_panel.selected_face
        if not home or not Path(home).is_dir():
            QMessageBox.warning(
                self, "Home Folder Needed", "Please select your studio Home Folder first."
            )
            return
        if ref_face is None:
            QMessageBox.warning(
                self,
                "Reference Photo Needed",
                "Please upload a customer reference photo with a detected face.",
            )
            return

        self._save_settings()
        search_mode = (
            "estimated_date" if self._rb_estimated.isChecked() else "latest_first"
        )
        target_date = self._get_selected_target_date()
        date_window = int(self._window_combo.currentData() or 0)
        min_pct = int(self._min_match_combo.currentData() or 90)
        self._active_min_pct = min_pct

        self._results_grid.set_sort_mode(
            str(self._sort_combo.currentData() or "best_match"), target_date
        )
        self._results_grid.show_searching_empty_state()

        if search_mode == "estimated_date" and target_date is not None:
            mode_desc = f"around {target_date.strftime('%d %b %Y')}"
        else:
            mode_desc = "latest folders first"

        self._status_headline.setText(f"Searching (> {min_pct}%) — {mode_desc}...")
        self._status_detail.setText("Starting directory crawl...")
        self._progress_bar.setRange(0, 0)
        self._progress_bar.setVisible(True)

        self._btn_index.setEnabled(False)
        self._btn_choose_home.setEnabled(False)

        self._search_worker = SearchWorker(
            home_dir=home,
            reference_face=ref_face,
            face_engine=self._engine,
            cache=self._cache,
            min_match_percent=min_pct,
            search_mode=search_mode,
            target_date=target_date,
            date_window_days=date_window,
            skip_hidden=self._settings.skip_hidden_dirs,
        )
        self._search_worker.match_found.connect(self._on_match_found)
        self._search_worker.progress_updated.connect(self._on_search_progress)
        self._search_worker.search_finished.connect(self._on_search_finished)
        self._search_worker.error_occurred.connect(self._on_worker_error)
        self._search_worker.start()
        self._update_search_button_state()

    def _on_match_found(self, match: SearchMatch) -> None:
        self._results_grid.add_match(match)

    def _on_search_progress(self, progress: SearchProgress) -> None:
        self._status_headline.setText(
            f"Scanning {progress.current_folder} ({progress.current_date})  •  "
            f"{progress.matches_found} match(es) > {self._active_min_pct}%"
        )
        self._status_detail.setText(
            f"Checked {progress.scanned_files:,} photos "
            f"({progress.cached_hits:,} cached, {progress.newly_indexed:,} newly analyzed)  •  "
            f"{progress.elapsed_sec:.1f}s"
        )

    def _on_search_finished(self, progress: SearchProgress, was_stopped: bool) -> None:
        self._progress_bar.setVisible(False)
        self._btn_index.setEnabled(True)
        self._btn_choose_home.setEnabled(True)

        prefix = "Search stopped" if was_stopped else "Search complete"
        self._status_headline.setText(
            f"{prefix} — {progress.matches_found} match(es) above {self._active_min_pct}% "
            f"in {progress.elapsed_sec:.1f}s"
        )
        self._status_detail.setText(
            f"Checked {progress.scanned_files:,} photos "
            f"({progress.cached_hits:,} from cache, {progress.newly_indexed:,} newly indexed)."
        )
        if progress.matches_found == 0:
            self._results_grid.show_no_matches_state(
                progress.scanned_files, self._active_min_pct
            )

        self._refresh_cache_stats()
        self._update_search_button_state()

    # ── Optional Background Pre-Indexing Flow ──

    def _toggle_indexing(self) -> None:
        if self._is_busy_indexing() and self._index_worker is not None:
            self._index_worker.request_stop()
            self._btn_index.setEnabled(False)
            self._status_headline.setText("Stopping archive indexing...")
            return

        home = self._home_input.text().strip()
        if not home or not Path(home).is_dir():
            QMessageBox.warning(
                self, "Home Folder Needed", "Please select your studio Home Folder first."
            )
            return

        self._btn_index.setText("Stop Indexing")
        self._btn_choose_home.setEnabled(False)
        self._progress_bar.setRange(0, 0)
        self._progress_bar.setVisible(True)
        self._status_headline.setText("Pre-indexing studio archive (newest folders first)...")
        self._status_detail.setText(
            "You can stop anytime — all progress so far is safely saved to cache."
        )

        self._index_worker = IndexWorker(
            home_dir=home,
            face_engine=self._engine,
            cache=self._cache,
            skip_hidden=self._settings.skip_hidden_dirs,
        )
        self._index_worker.progress_updated.connect(self._on_index_progress)
        self._index_worker.indexing_finished.connect(self._on_index_finished)
        self._index_worker.error_occurred.connect(self._on_worker_error)
        self._index_worker.start()
        self._update_search_button_state()

    def _on_index_progress(self, progress: SearchProgress) -> None:
        self._status_headline.setText(
            f"Indexing: {progress.current_folder} ({progress.current_date})"
        )
        self._status_detail.setText(
            f"Processed {progress.scanned_files:,} photos "
            f"({progress.newly_indexed:,} newly indexed, {progress.cached_hits:,} already cached)  •  "
            f"{progress.elapsed_sec:.1f}s"
        )

    def _on_index_finished(self, progress: SearchProgress, was_stopped: bool) -> None:
        self._progress_bar.setVisible(False)
        self._btn_index.setText("Pre-Index Archive")
        self._btn_index.setEnabled(True)
        self._btn_choose_home.setEnabled(True)

        prefix = "Indexing paused" if was_stopped else "Archive indexing complete"
        self._status_headline.setText(
            f"{prefix} — {progress.scanned_files:,} photos processed in {progress.elapsed_sec:.1f}s"
        )
        self._status_detail.setText(
            f"{progress.newly_indexed:,} newly indexed, {progress.cached_hits:,} already cached. "
            "Future searches will run at maximum speed."
        )
        self._refresh_cache_stats()
        self._update_search_button_state()

    def _on_worker_error(self, error_msg: str) -> None:
        self._progress_bar.setVisible(False)
        self._btn_index.setText("Pre-Index Archive")
        self._btn_index.setEnabled(True)
        self._btn_choose_home.setEnabled(True)
        self._update_search_button_state()
        QMessageBox.critical(self, "Error", f"An error occurred:\n\n{error_msg}")

    def _open_compare_dialog(self, match: SearchMatch) -> None:
        dlg = ComparePreviewDialog(
            match=match,
            reference_bgr=self._ref_panel.oriented_image_bgr,
            parent=self,
        )
        dlg.exec()

    # ── OTA Update Flow ──

    def _check_for_updates(self, manual: bool = False) -> None:
        if self._update_worker and self._update_worker.isRunning():
            return
        if manual:
            self._btn_version.setText("Checking...")
            self._btn_version.setEnabled(False)

        self._update_worker = UpdateCheckWorker(manual=manual)
        self._update_worker.update_available.connect(self._on_update_available)
        self._update_worker.up_to_date.connect(
            lambda m=manual: self._on_up_to_date(m)
        )
        self._update_worker.check_failed.connect(
            lambda err, m=manual: self._on_update_check_failed(err, m)
        )
        self._update_worker.start()

    def _on_update_available(self, info: UpdateInfo) -> None:
        self._btn_version.setText(f"Update v{info.version} Ready")
        self._btn_version.setEnabled(True)
        self._available_update = info

        is_manual = self._update_worker.manual if self._update_worker else False
        if not is_manual and self._settings.skipped_version == info.version:
            return

        self._update_banner_lbl.setText(
            f"New Update Available: {APP_NAME} v{info.version} is ready to install "
            f"(currently on v{__version__})."
        )
        self._update_banner.setVisible(True)
        if is_manual:
            self._open_update_dialog()

    def _on_up_to_date(self, manual: bool) -> None:
        self._btn_version.setText(f"v{__version__} • Check Updates")
        self._btn_version.setEnabled(True)
        if manual:
            QMessageBox.information(
                self,
                "Up to Date",
                f"You are already running the latest version ({APP_NAME} v{__version__}).",
            )

    def _on_update_check_failed(self, _err: str, manual: bool) -> None:
        self._btn_version.setText(f"v{__version__} • Check Updates")
        self._btn_version.setEnabled(True)
        if manual:
            QMessageBox.information(
                self,
                "Unable to Check Updates",
                "Could not reach the update server right now.\n\n"
                "Please verify your internet connection and try again.",
            )

    def _open_update_dialog(self) -> None:
        if self._available_update is None:
            return
        dlg = UpdateDialog(self._available_update, parent=self)
        dlg.skip_version_requested.connect(self._on_skip_version)
        dlg.install_started.connect(self._on_install_started)
        dlg.exec()

    def _on_skip_version(self, version: str) -> None:
        self._settings.skipped_version = version
        self._settings.save()
        self._update_banner.setVisible(False)

    def _on_install_started(self) -> None:
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def closeEvent(self, event) -> None:
        if self._search_worker and self._search_worker.isRunning():
            self._search_worker.request_stop()
            self._search_worker.wait(3000)
        if self._index_worker and self._index_worker.isRunning():
            self._index_worker.request_stop()
            self._index_worker.wait(3000)
        if self._update_worker and self._update_worker.isRunning():
            self._update_worker.wait(1000)
        self._save_settings()
        self._cache.close()
        super().closeEvent(event)

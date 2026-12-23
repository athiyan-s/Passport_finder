"""Qt background worker threads wrapping the crawler and pre-indexer."""

from __future__ import annotations

import datetime
import threading

from PySide6.QtCore import QThread, Signal

from app.crawler import (
    SearchMatch,
    SearchProgress,
    run_archive_indexing,
    run_priority_search,
)
from app.database import EmbeddingCache
from app.face_engine import DetectedFace, FaceEngine


class SearchWorker(QThread):
    """Runs priority face matching on a background thread and streams live results."""

    match_found = Signal(object)  # SearchMatch
    progress_updated = Signal(object)  # SearchProgress
    search_finished = Signal(object, bool)  # (SearchProgress, was_stopped)
    error_occurred = Signal(str)

    def __init__(
        self,
        home_dir: str,
        reference_face: DetectedFace,
        face_engine: FaceEngine,
        cache: EmbeddingCache,
        min_match_percent: int,
        search_mode: str,
        target_date: datetime.date | None,
        date_window_days: int,
        skip_hidden: bool = True,
    ) -> None:
        super().__init__()
        self._home_dir = home_dir
        self._reference_face = reference_face
        self._face_engine = face_engine
        self._cache = cache
        self._min_match_percent = min_match_percent
        self._search_mode = search_mode
        self._target_date = target_date
        self._date_window_days = date_window_days
        self._skip_hidden = skip_hidden
        self._stop_event = threading.Event()

    def request_stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        try:
            _, final_progress = run_priority_search(
                home_dir=self._home_dir,
                reference_face=self._reference_face,
                face_engine=self._face_engine,
                cache=self._cache,
                min_match_percent=self._min_match_percent,
                search_mode=self._search_mode,
                target_date=self._target_date,
                date_window_days=self._date_window_days,
                skip_hidden=self._skip_hidden,
                should_stop=self._stop_event.is_set,
                on_match=lambda m: self.match_found.emit(m),
                on_progress=lambda p: self.progress_updated.emit(p),
            )
            self.search_finished.emit(final_progress, self._stop_event.is_set())
        except Exception as exc:
            self.error_occurred.emit(str(exc))


class IndexWorker(QThread):
    """Pre-indexes all studio archive photos into the local SQLite cache."""

    progress_updated = Signal(object)  # SearchProgress
    indexing_finished = Signal(object, bool)  # (SearchProgress, was_stopped)
    error_occurred = Signal(str)

    def __init__(
        self,
        home_dir: str,
        face_engine: FaceEngine,
        cache: EmbeddingCache,
        skip_hidden: bool = True,
    ) -> None:
        super().__init__()
        self._home_dir = home_dir
        self._face_engine = face_engine
        self._cache = cache
        self._skip_hidden = skip_hidden
        self._stop_event = threading.Event()

    def request_stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        try:
            final_progress = run_archive_indexing(
                home_dir=self._home_dir,
                face_engine=self._face_engine,
                cache=self._cache,
                skip_hidden=self._skip_hidden,
                should_stop=self._stop_event.is_set,
                on_progress=lambda p: self.progress_updated.emit(p),
            )
            self.indexing_finished.emit(final_progress, self._stop_event.is_set())
        except Exception as exc:
            self.error_occurred.emit(str(exc))

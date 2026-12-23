"""Date-priority studio folder crawler and live search engine."""

from __future__ import annotations

import datetime
import heapq
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

import numpy as np

from app.database import CachedFace, EmbeddingCache
from app.date_parser import (
    directory_priority_key,
    file_priority_key,
    infer_folder_date_hint,
    resolve_photo_date,
)
from app.face_engine import (
    DetectedFace,
    FaceEngine,
    compute_face_similarity,
    cosine_to_match_percent,
    match_quality_label,
)
from app.platform_utils import (
    extract_photo_number,
    is_supported_image,
    load_image_bgr,
    normalize_path,
    should_skip_directory,
)


@dataclass(frozen=True)
class DiscoveredPhoto:
    path: Path
    mtime: float
    file_size: int
    effective_date: datetime.date
    date_source: str
    relative_folder: str


@dataclass(frozen=True)
class SearchMatch:
    file_path: str
    relative_folder: str
    photo_number: str
    effective_date: str
    date_source: str
    face_similarity: float
    rank_score: float
    match_percent: int
    quality_label: str
    norm_bbox: tuple[float, float, float, float]
    from_cache: bool
    total_faces: int = 1
    matching_faces: int = 1
    is_passport_sheet: bool = False


@dataclass(frozen=True)
class SearchProgress:
    scanned_files: int
    cached_hits: int
    newly_indexed: int
    matches_found: int
    current_folder: str
    current_date: str
    elapsed_sec: float


def iter_prioritized_photos(
    home_dir: str | Path,
    search_mode: str = "latest_first",
    target_date: datetime.date | None = None,
    date_window_days: int = 0,
    skip_hidden: bool = True,
    should_stop: Callable[[], bool] | None = None,
) -> Iterator[DiscoveredPhoto]:
    """Yield studio photos ordered by date priority without blocking on full-disk traversal.

    - ``latest_first``: visits newest folders & photos first, working backwards in time.
    - ``estimated_date``: starts at folders containing ``target_date`` and expands outward.
      If ``date_window_days > 0``, prunes dated folders and photos outside ``±date_window_days``.
    """
    root = Path(home_dir).resolve()
    if not root.is_dir():
        return

    counter = 0
    heap: list[tuple[tuple, int, Path]] = []
    try:
        root_mtime = root.stat().st_mtime
    except OSError:
        root_mtime = time.time()

    root_key = directory_priority_key(root, root, root_mtime, search_mode, target_date)
    heapq.heappush(heap, (root_key, counter, root))
    counter += 1

    while heap:
        if should_stop and should_stop():
            return

        _, _, current_dir = heapq.heappop(heap)

        subdirs: list[tuple[Path, float]] = []
        photos: list[tuple[tuple, DiscoveredPhoto]] = []

        try:
            with os.scandir(current_dir) as it:
                for entry in it:
                    if should_stop and should_stop():
                        return
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if should_skip_directory(entry.name, skip_hidden=skip_hidden):
                                continue
                            subdir_path = Path(entry.path)
                            if (
                                search_mode == "estimated_date"
                                and target_date is not None
                                and date_window_days > 0
                            ):
                                hint = infer_folder_date_hint(subdir_path, root)
                                if hint is not None and hint.distance_to(target_date) > date_window_days:
                                    continue
                            st = entry.stat(follow_symlinks=False)
                            subdirs.append((subdir_path, st.st_mtime))

                        elif entry.is_file(follow_symlinks=False):
                            file_path = Path(entry.path)
                            if not is_supported_image(file_path):
                                continue
                            st = entry.stat(follow_symlinks=False)
                            eff_date, date_source = resolve_photo_date(
                                file_path, root, st.st_mtime
                            )
                            if (
                                search_mode == "estimated_date"
                                and target_date is not None
                                and date_window_days > 0
                                and abs((eff_date - target_date).days) > date_window_days
                            ):
                                continue

                            try:
                                rel_folder = str(
                                    file_path.parent.relative_to(root)
                                )
                                if rel_folder == ".":
                                    rel_folder = "(Home Folder)"
                            except ValueError:
                                rel_folder = file_path.parent.name

                            photo = DiscoveredPhoto(
                                path=file_path,
                                mtime=st.st_mtime,
                                file_size=st.st_size,
                                effective_date=eff_date,
                                date_source=date_source,
                                relative_folder=rel_folder,
                            )
                            pkey = file_priority_key(
                                eff_date, st.st_mtime, search_mode, target_date
                            )
                            photos.append((pkey, photo))
                    except OSError:
                        continue
        except OSError:
            continue

        for subdir_path, subdir_mtime in subdirs:
            dkey = directory_priority_key(
                subdir_path, root, subdir_mtime, search_mode, target_date
            )
            heapq.heappush(heap, (dkey, counter, subdir_path))
            counter += 1

        if photos:
            photos.sort(key=lambda item: item[0])
            for _, photo in photos:
                if should_stop and should_stop():
                    return
                yield photo


def run_priority_search(
    home_dir: str | Path,
    reference_face: DetectedFace,
    face_engine: FaceEngine,
    cache: EmbeddingCache,
    min_match_percent: int = 90,
    search_mode: str = "latest_first",
    target_date: datetime.date | None = None,
    date_window_days: int = 0,
    skip_hidden: bool = True,
    should_stop: Callable[[], bool] | None = None,
    on_match: Callable[[SearchMatch], None] | None = None,
    on_progress: Callable[[SearchProgress], None] | None = None,
) -> tuple[list[SearchMatch], SearchProgress]:
    """Execute a live date-priority face search with transparent SQLite caching.

    Returns every photo in ``home_dir`` whose calibrated match percentage is strictly
    greater than ``min_match_percent`` (default: ``> 90%``, i.e. 91%–100%).
    """
    start_time = time.monotonic()
    scanned = 0
    cached_hits = 0
    newly_indexed = 0
    matches: list[SearchMatch] = []
    last_folder = ""
    last_date = ""
    last_progress_emit = 0.0

    ref_emb = np.asarray(reference_face.embedding, dtype=np.float32)
    ref_hist = reference_face.color_hist

    try:
        for photo in iter_prioritized_photos(
            home_dir=home_dir,
            search_mode=search_mode,
            target_date=target_date,
            date_window_days=date_window_days,
            skip_hidden=skip_hidden,
            should_stop=should_stop,
        ):
            if should_stop and should_stop():
                break

            norm_file = normalize_path(photo.path)
            scanned += 1
            last_folder = photo.relative_folder
            last_date = photo.effective_date.isoformat()

            cached_entry = cache.get_if_fresh(norm_file, photo.mtime, photo.file_size)
            from_cache = cached_entry is not None

            if cached_entry is not None:
                cached_hits += 1
                candidate_faces = cached_entry.faces
            else:
                img_bgr = load_image_bgr(photo.path, max_dim=1280)
                if img_bgr is None:
                    continue
                detected = face_engine.extract_archive_faces(img_bgr)
                candidate_faces = [
                    CachedFace(
                        face_index=idx,
                        norm_bbox=df.norm_bbox,
                        embedding=df.embedding,
                        color_hist=df.color_hist,
                        det_score=df.det_score,
                    )
                    for idx, df in enumerate(detected)
                ]
                cache.upsert_file(
                    file_path=norm_file,
                    mtime=photo.mtime,
                    file_size=photo.file_size,
                    effective_date=last_date,
                    date_source=photo.date_source,
                    faces=candidate_faces,
                    commit_every=25,
                )
                newly_indexed += 1

            # Compare reference face against all faces in this photo
            best_face_sim = -1.0
            best_rank_score = -1.0
            best_bbox: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
            matching_faces = 0

            for cf in candidate_faces:
                face_sim, rank_score = compute_face_similarity(
                    ref_emb, cf.embedding, ref_hist, cf.color_hist
                )
                pct = cosine_to_match_percent(face_sim)
                if pct > min_match_percent:
                    matching_faces += 1
                if face_sim > best_face_sim:
                    best_face_sim = face_sim
                    best_rank_score = rank_score
                    best_bbox = cf.norm_bbox

            best_pct = cosine_to_match_percent(best_face_sim)
            if best_pct > min_match_percent:
                total_faces = len(candidate_faces)
                # Multi-copy studio passport sheet (e.g. 4, 6, 8, 12 copies of the same person)
                is_sheet = total_faces >= 2 and matching_faces >= 2
                # Slightly prioritize ready-to-print passport sheets over raw camera shots at equal match
                rank_with_sheet = best_rank_score + (0.03 if is_sheet else 0.0)

                match = SearchMatch(
                    file_path=norm_file,
                    relative_folder=photo.relative_folder,
                    photo_number=extract_photo_number(photo.path),
                    effective_date=last_date,
                    date_source=photo.date_source,
                    face_similarity=best_face_sim,
                    rank_score=rank_with_sheet,
                    match_percent=best_pct,
                    quality_label=match_quality_label(best_pct),
                    norm_bbox=best_bbox,
                    from_cache=from_cache,
                    total_faces=total_faces,
                    matching_faces=matching_faces,
                    is_passport_sheet=is_sheet,
                )
                matches.append(match)
                if on_match:
                    on_match(match)

            now = time.monotonic()
            if on_progress and (scanned <= 5 or scanned % 10 == 0 or (now - last_progress_emit) >= 0.25):
                last_progress_emit = now
                on_progress(
                    SearchProgress(
                        scanned_files=scanned,
                        cached_hits=cached_hits,
                        newly_indexed=newly_indexed,
                        matches_found=len(matches),
                        current_folder=last_folder,
                        current_date=last_date,
                        elapsed_sec=now - start_time,
                    )
                )
    finally:
        cache.flush()

    final_progress = SearchProgress(
        scanned_files=scanned,
        cached_hits=cached_hits,
        newly_indexed=newly_indexed,
        matches_found=len(matches),
        current_folder=last_folder,
        current_date=last_date,
        elapsed_sec=time.monotonic() - start_time,
    )
    if on_progress:
        on_progress(final_progress)

    matches.sort(key=lambda m: m.rank_score, reverse=True)
    return matches, final_progress


def run_archive_indexing(
    home_dir: str | Path,
    face_engine: FaceEngine,
    cache: EmbeddingCache,
    skip_hidden: bool = True,
    should_stop: Callable[[], bool] | None = None,
    on_progress: Callable[[SearchProgress], None] | None = None,
) -> SearchProgress:
    """Pre-index all photos in ``home_dir`` (latest first) into the SQLite cache."""
    start_time = time.monotonic()
    scanned = 0
    cached_hits = 0
    newly_indexed = 0
    faces_total = 0
    last_folder = ""
    last_date = ""
    last_emit = 0.0

    try:
        for photo in iter_prioritized_photos(
            home_dir=home_dir,
            search_mode="latest_first",
            skip_hidden=skip_hidden,
            should_stop=should_stop,
        ):
            if should_stop and should_stop():
                break

            norm_file = normalize_path(photo.path)
            scanned += 1
            last_folder = photo.relative_folder
            last_date = photo.effective_date.isoformat()

            cached_entry = cache.get_if_fresh(norm_file, photo.mtime, photo.file_size)
            if cached_entry is not None:
                cached_hits += 1
                faces_total += len(cached_entry.faces)
            else:
                img_bgr = load_image_bgr(photo.path, max_dim=1280)
                if img_bgr is None:
                    continue
                detected = face_engine.extract_archive_faces(img_bgr)
                candidate_faces = [
                    CachedFace(
                        face_index=idx,
                        norm_bbox=df.norm_bbox,
                        embedding=df.embedding,
                        color_hist=df.color_hist,
                        det_score=df.det_score,
                    )
                    for idx, df in enumerate(detected)
                ]
                cache.upsert_file(
                    file_path=norm_file,
                    mtime=photo.mtime,
                    file_size=photo.file_size,
                    effective_date=last_date,
                    date_source=photo.date_source,
                    faces=candidate_faces,
                    commit_every=30,
                )
                newly_indexed += 1
                faces_total += len(candidate_faces)

            now = time.monotonic()
            if on_progress and (scanned % 10 == 0 or (now - last_emit) >= 0.25):
                last_emit = now
                on_progress(
                    SearchProgress(
                        scanned_files=scanned,
                        cached_hits=cached_hits,
                        newly_indexed=newly_indexed,
                        matches_found=faces_total,
                        current_folder=last_folder,
                        current_date=last_date,
                        elapsed_sec=now - start_time,
                    )
                )
    finally:
        cache.flush()

    final_progress = SearchProgress(
        scanned_files=scanned,
        cached_hits=cached_hits,
        newly_indexed=newly_indexed,
        matches_found=faces_total,
        current_folder=last_folder,
        current_date=last_date,
        elapsed_sec=time.monotonic() - start_time,
    )
    if on_progress:
        on_progress(final_progress)
    return final_progress

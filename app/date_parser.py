"""Smart date extraction from studio folder structures and date-priority ordering."""

from __future__ import annotations

import calendar
import datetime
import re
from dataclasses import dataclass
from pathlib import Path

MONTH_MAP: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_MONTH_NAMES_RE = "|".join(sorted(MONTH_MAP.keys(), key=len, reverse=True))

# Full date patterns inside a single folder name
_RE_YMD = re.compile(r"(?<!\d)((?:19|20)\d{2})[-_.\s](\d{1,2})[-_.\s](\d{1,2})(?!\d)")
_RE_DMY = re.compile(r"(?<!\d)(\d{1,2})[-_.\s](\d{1,2})[-_.\s]((?:19|20)\d{2})(?!\d)")
_RE_YMD_COMPACT = re.compile(r"(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})(?!\d)")
_RE_D_MON_Y = re.compile(
    rf"(?<!\d)(\d{{1,2}})[-_.\s]*({_MONTH_NAMES_RE})[-_.\s]*((?:19|20)\d{{2}})(?!\d)",
    re.IGNORECASE,
)
_RE_MON_D_Y = re.compile(
    rf"(?<![a-zA-Z])({_MONTH_NAMES_RE})[-_.\s]+(\d{{1,2}})[-_.\s,]+((?:19|20)\d{{2}})(?!\d)",
    re.IGNORECASE,
)

# Year + Month patterns inside a single folder name
_RE_YM = re.compile(r"(?<!\d)((?:19|20)\d{2})[-_.\s](\d{1,2})(?!\d)")
_RE_MY = re.compile(r"(?<!\d)(\d{1,2})[-_.\s]((?:19|20)\d{2})(?!\d)")
_RE_MON_Y = re.compile(
    rf"(?<![a-zA-Z])({_MONTH_NAMES_RE})[-_.\s]*((?:19|20)\d{{2}})(?!\d)",
    re.IGNORECASE,
)
_RE_Y_MON = re.compile(
    rf"(?<!\d)((?:19|20)\d{{2}})[-_.\s]*({_MONTH_NAMES_RE})(?![a-zA-Z])",
    re.IGNORECASE,
)

# Single-component folder patterns (e.g. 2024 / March / 15 or 2024 / 03-Mar / 15)
_RE_YEAR_ONLY = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_RE_MONTH_NAME = re.compile(rf"(?<![a-zA-Z])({_MONTH_NAMES_RE})(?![a-zA-Z])", re.IGNORECASE)
_RE_NUMERIC_SEG = re.compile(r"^\s*(\d{1,2})(?:\s*[-_.\s].*)?$")


@dataclass(frozen=True)
class ParsedDateHint:
    """Date range inferred from a folder path."""

    min_date: datetime.date
    max_date: datetime.date
    specificity: int  # 3 = exact day, 2 = month, 1 = year

    @property
    def midpoint(self) -> datetime.date:
        delta = (self.max_date - self.min_date).days // 2
        return self.min_date + datetime.timedelta(days=delta)

    def distance_to(self, target: datetime.date) -> int:
        """Minimum distance in days from ``target`` to this date range (0 if inside)."""
        if self.min_date <= target <= self.max_date:
            return 0
        if target < self.min_date:
            return (self.min_date - target).days
        return (target - self.max_date).days


def _valid_date(year: int, month: int, day: int) -> datetime.date | None:
    if not (1980 <= year <= 2040 and 1 <= month <= 12):
        return None
    max_day = calendar.monthrange(year, month)[1]
    if not (1 <= day <= max_day):
        return None
    return datetime.date(year, month, day)


def _parse_single_segment(segment: str) -> tuple[int | None, int | None, int | None]:
    """Attempt to extract (year, month, day) from a single folder name."""
    # 1. Full YYYY-MM-DD
    m = _RE_YMD.search(segment)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if _valid_date(y, mo, d):
            return y, mo, d

    # 2. Full DD-Mon-YYYY
    m = _RE_D_MON_Y.search(segment)
    if m:
        d, mo, y = int(m.group(1)), MONTH_MAP[m.group(2).lower()], int(m.group(3))
        if _valid_date(y, mo, d):
            return y, mo, d

    # 3. Full Mon-DD-YYYY
    m = _RE_MON_D_Y.search(segment)
    if m:
        mo, d, y = MONTH_MAP[m.group(1).lower()], int(m.group(2)), int(m.group(3))
        if _valid_date(y, mo, d):
            return y, mo, d

    # 4. Full DD-MM-YYYY (or MM-DD-YYYY if second number > 12)
    m = _RE_DMY.search(segment)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if _valid_date(y, b, a):
            return y, b, a
        if _valid_date(y, a, b):
            return y, a, b

    # 5. Compact YYYYMMDD
    m = _RE_YMD_COMPACT.search(segment)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if _valid_date(y, mo, d):
            return y, mo, d

    # 6. Year + Month Name
    m = _RE_Y_MON.search(segment)
    if m:
        y, mo = int(m.group(1)), MONTH_MAP[m.group(2).lower()]
        if 1980 <= y <= 2040:
            return y, mo, None

    m = _RE_MON_Y.search(segment)
    if m:
        mo, y = MONTH_MAP[m.group(1).lower()], int(m.group(2))
        if 1980 <= y <= 2040:
            return y, mo, None

    # 7. Numeric YYYY-MM or MM-YYYY
    m = _RE_YM.search(segment)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if 1980 <= y <= 2040 and 1 <= mo <= 12:
            return y, mo, None

    m = _RE_MY.search(segment)
    if m:
        mo, y = int(m.group(1)), int(m.group(2))
        if 1980 <= y <= 2040 and 1 <= mo <= 12:
            return y, mo, None

    # 8. Standalone Year
    m = _RE_YEAR_ONLY.search(segment)
    if m:
        y = int(m.group(1))
        if 1980 <= y <= 2040:
            return y, None, None

    # 9. Standalone Month name (e.g., "03-March" or "March")
    m = _RE_MONTH_NAME.search(segment)
    if m:
        return None, MONTH_MAP[m.group(1).lower()], None

    return None, None, None


def infer_folder_date_hint(folder_path: Path, home_dir: Path) -> ParsedDateHint | None:
    """Infer a date range from folder names relative to ``home_dir``.

    Supports both single-folder dates (e.g. ``2024-03-15``) and nested hierarchies
    (e.g. ``2024/March/15`` or ``2024/03/15``).
    """
    try:
        rel_parts = folder_path.resolve().relative_to(home_dir.resolve()).parts
    except ValueError:
        rel_parts = folder_path.parts[-4:]

    year: int | None = None
    month: int | None = None
    day: int | None = None

    for seg in rel_parts:
        seg_y, seg_m, seg_d = _parse_single_segment(seg)

        if seg_y is not None and seg_m is not None and seg_d is not None:
            year, month, day = seg_y, seg_m, seg_d
            continue

        if seg_y is not None and seg_m is not None:
            year, month, day = seg_y, seg_m, None
            continue

        if seg_y is not None:
            year, month, day = seg_y, None, None
            continue

        if seg_m is not None:
            if year is not None:
                month, day = seg_m, None
            continue

        # Pure numeric segment (e.g., "03" for month or "15" for day)
        num_match = _RE_NUMERIC_SEG.match(seg)
        if num_match and year is not None:
            val = int(num_match.group(1))
            if month is None and 1 <= val <= 12:
                month = val
            elif month is not None and day is None:
                max_day = calendar.monthrange(year, month)[1]
                if 1 <= val <= max_day:
                    day = val

    if year is None:
        return None

    if month is not None and day is not None:
        exact = _valid_date(year, month, day)
        if exact:
            return ParsedDateHint(min_date=exact, max_date=exact, specificity=3)

    if month is not None:
        last_day = calendar.monthrange(year, month)[1]
        return ParsedDateHint(
            min_date=datetime.date(year, month, 1),
            max_date=datetime.date(year, month, last_day),
            specificity=2,
        )

    return ParsedDateHint(
        min_date=datetime.date(year, 1, 1),
        max_date=datetime.date(year, 12, 31),
        specificity=1,
    )


def resolve_photo_date(
    file_path: Path, home_dir: Path, mtime: float
) -> tuple[datetime.date, str]:
    """Return ``(effective_date, date_source)`` for a photo file.

    Uses folder-derived date when available (refining year/month-only folders with
    file mtime if mtime falls inside the folder's range), otherwise falls back to
    file modification timestamp.
    """
    mtime_date = datetime.date.fromtimestamp(mtime)
    hint = infer_folder_date_hint(file_path.parent, home_dir)
    if hint is None:
        return mtime_date, "mtime"

    if hint.specificity == 3:
        return hint.min_date, "folder"

    # Year or Year+Month folder: refine with mtime if consistent with folder range
    if hint.min_date <= mtime_date <= hint.max_date:
        return mtime_date, "folder"

    return hint.midpoint, "folder"


def directory_priority_key(
    dir_path: Path,
    home_dir: Path,
    dir_mtime: float,
    search_mode: str,
    target_date: datetime.date | None = None,
) -> tuple:
    """Compute a sort key for ordering subdirectories before crawling them.

    Smaller tuples are visited first.
    """
    hint = infer_folder_date_hint(dir_path, home_dir)
    mtime_date = datetime.date.fromtimestamp(dir_mtime)

    if search_mode == "estimated_date" and target_date is not None:
        if hint is not None:
            dist = hint.distance_to(target_date)
            # Folders containing the target date come first (dist == 0),
            # more specific matching folders first (-specificity), then closer ranges.
            return (dist, -hint.specificity, -hint.max_date.toordinal())
        # Non-date folders (e.g. "Passport", "Customers") might contain date subfolders
        # inside them, so visit them with high priority (dist = 0, specificity = 0)
        # while ordering among non-date folders by mtime proximity.
        mtime_dist = abs((mtime_date - target_date).days)
        return (0, 1, mtime_dist)

    # Default: latest_first
    if hint is not None:
        return (0, -hint.max_date.toordinal(), -hint.specificity, -dir_mtime)
    # Non-date folders: sort by directory mtime descending, visited right alongside dated folders
    return (0, -mtime_date.toordinal(), 0, -dir_mtime)


def file_priority_key(
    effective_date: datetime.date,
    mtime: float,
    search_mode: str,
    target_date: datetime.date | None = None,
) -> tuple:
    """Compute a sort key for ordering image files inside a folder.

    Smaller tuples are analyzed first.
    """
    if search_mode == "estimated_date" and target_date is not None:
        dist = abs((effective_date - target_date).days)
        return (dist, -effective_date.toordinal(), -mtime)
    return (-effective_date.toordinal(), -mtime)

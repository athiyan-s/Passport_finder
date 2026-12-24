"""Offline-safe OTA update checker, SHA-256 verifier, and Windows installer launcher.

Checks published GitHub Releases (ignoring drafts and prereleases so maintainer review
gates every public rollout). Automatically detects Microsoft Store (MSIX) installations
so Store builds delegate updates to the Microsoft Store in compliance with Store policy.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from app import APP_NAME, GITHUB_REPO, __version__

USER_AGENT = f"PassportPhotoFinder/{__version__}"
_SEMVER_RE = re.compile(r"^\s*v?(\d+)(?:\.(\d+))?(?:\.(\d+))?")


@dataclass(frozen=True)
class UpdateInfo:
    """Metadata describing an available published release."""

    version: str
    tag_name: str
    release_name: str
    release_notes: str
    html_url: str
    installer_url: str | None
    installer_name: str | None
    installer_size: int
    checksums_url: str | None
    published_at: str


def parse_version(version_str: str) -> tuple[int, int, int]:
    """Parse a semantic version string (e.g. 'v1.2.3' or '1.2') into a 3-int tuple."""
    match = _SEMVER_RE.match(version_str or "")
    if not match:
        return (0, 0, 0)
    major = int(match.group(1) or 0)
    minor = int(match.group(2) or 0)
    patch = int(match.group(3) or 0)
    return (major, minor, patch)


def is_newer_version(latest: str, current: str = __version__) -> bool:
    """Return True if ``latest`` is strictly newer than ``current``."""
    return parse_version(latest) > parse_version(current)


def is_msix_store_install() -> bool:
    """Return True when running as a packaged Microsoft Store (MSIX) app on Windows."""
    if sys.platform != "win32":
        return False
    # Check Windows AppModel API (GetCurrentPackageFullName returns 0 when inside MSIX)
    try:
        length = ctypes.c_uint32(0)
        rc = ctypes.windll.kernel32.GetCurrentPackageFullName(  # type: ignore[attr-defined]
            ctypes.byref(length), None
        )
        # APPMODEL_ERROR_NO_PACKAGE = 15700; ERROR_INSUFFICIENT_BUFFER = 122 (means packaged!)
        if rc == 122 or (rc == 0 and length.value > 0):
            return True
    except Exception:
        pass
    exe_lower = os.path.abspath(sys.executable).lower()
    return "\\windowsapps\\" in exe_lower


def parse_release_payload(payload: dict) -> UpdateInfo | None:
    """Convert a GitHub Releases API JSON object into ``UpdateInfo``."""
    if not isinstance(payload, dict):
        return None
    if payload.get("draft") or payload.get("prerelease"):
        return None

    tag = str(payload.get("tag_name") or "").strip()
    if not tag:
        return None
    version = tag.lstrip("vV")

    installer_url: str | None = None
    installer_name: str | None = None
    installer_size = 0
    checksums_url: str | None = None

    for asset in payload.get("assets") or []:
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        lower = name.lower()
        if lower.endswith(".exe") and ("setup" in lower or "installer" in lower):
            installer_url = url
            installer_name = name
            installer_size = int(asset.get("size") or 0)
        elif lower.endswith(".exe") and installer_url is None:
            installer_url = url
            installer_name = name
            installer_size = int(asset.get("size") or 0)
        elif lower in {"sha256sums.txt", "checksums.txt"}:
            checksums_url = url

    return UpdateInfo(
        version=version,
        tag_name=tag,
        release_name=str(payload.get("name") or f"{APP_NAME} v{version}"),
        release_notes=str(payload.get("body") or "Bug fixes and improvements.").strip(),
        html_url=str(
            payload.get("html_url")
            or f"https://github.com/{GITHUB_REPO}/releases/latest"
        ),
        installer_url=installer_url,
        installer_name=installer_name,
        installer_size=installer_size,
        checksums_url=checksums_url,
        published_at=str(payload.get("published_at") or ""),
    )


def check_for_update(
    current_version: str = __version__,
    repo: str = GITHUB_REPO,
    timeout_sec: float = 6.0,
) -> UpdateInfo | None:
    """Query GitHub Releases for a newer published version.

    Returns ``UpdateInfo`` if a strictly newer published version exists, or ``None`` if
    already up to date. Raises ``OSError`` / ``urllib.error.URLError`` when offline.
    """
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            # Repository has no published releases yet
            return None
        raise

    info = parse_release_payload(data)
    if info is None:
        return None
    if not is_newer_version(info.version, current_version):
        return None
    return info


def parse_sha256sums(text: str, filename: str) -> str | None:
    """Extract the expected lowercase SHA-256 hex digest for ``filename``."""
    target = filename.lower()
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2:
            digest = parts[0].lower()
            name = parts[-1].lstrip("*").lower()
            if name == target and len(digest) == 64:
                return digest
    return None


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 128), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def download_installer(
    update: UpdateInfo,
    dest_dir: Path | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    timeout_sec: float = 30.0,
) -> Path:
    """Download the Windows update installer and verify SHA-256 if ``SHA256SUMS.txt`` is published."""
    if not update.installer_url or not update.installer_name:
        raise ValueError("This release does not include a Windows .exe installer asset.")

    target_dir = dest_dir or (Path(tempfile.gettempdir()) / "PassportPhotoFinder_Updates")
    target_dir.mkdir(parents=True, exist_ok=True)
    dest_file = target_dir / update.installer_name
    tmp_file = dest_file.with_suffix(".download")

    req = urllib.request.Request(
        update.installer_url,
        headers={"User-Agent": USER_AGENT},
    )
    downloaded = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp, tmp_file.open("wb") as out:
            total = int(resp.headers.get("Content-Length") or update.installer_size or 0)
            while True:
                if should_cancel and should_cancel():
                    raise InterruptedError("Update download cancelled.")
                chunk = resp.read(1024 * 64)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if progress_cb:
                    progress_cb(downloaded, total)
    except Exception:
        if tmp_file.exists():
            try:
                tmp_file.unlink()
            except OSError:
                pass
        raise

    # Verify SHA-256 checksum if the release includes SHA256SUMS.txt
    if update.checksums_url:
        cs_req = urllib.request.Request(
            update.checksums_url, headers={"User-Agent": USER_AGENT}
        )
        with urllib.request.urlopen(cs_req, timeout=10.0) as resp:
            sums_text = resp.read().decode("utf-8", errors="replace")
        expected_hash = parse_sha256sums(sums_text, update.installer_name)
        if expected_hash:
            actual_hash = compute_file_sha256(tmp_file)
            if actual_hash != expected_hash:
                tmp_file.unlink(missing_ok=True)
                raise ValueError(
                    "Downloaded update failed integrity verification (SHA-256 mismatch). "
                    "Please try again."
                )

    tmp_file.replace(dest_file)
    return dest_file


def launch_windows_updater(installer_path: Path, silent: bool = True) -> bool:
    """Launch the downloaded Inno Setup installer to upgrade in place and restart the app."""
    if not installer_path.is_file():
        return False

    if sys.platform == "win32":
        args = [str(installer_path), "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"]
        if silent:
            args.insert(1, "/SILENT")
        subprocess.Popen(args, close_fds=True)
        return True
    return False

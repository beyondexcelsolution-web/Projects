"""
GitHub Releases In-App Auto-Updater for Prajamach Global Solution ERP.
- Checks https://api.github.com/repos/beyondexcelsolution-web/Projects/releases
  strictly filtering for tags starting with `prajamach-v`.
- Uses Python stdlib urllib.request (Windows Native SSL Store — no certifi issues).
- Downloads the latest Prajamach_ERP_Setup.exe with live percentage progress,
  takes an automatic safety SQLite backup first, silently overwrites the old
  application in the same folder while preserving data/prajamach.db, and
  automatically relaunches the updated ERP!
"""

import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Tuple

from config import APP_DIR
from backup_service import run_backup
from version import APP_VERSION, GITHUB_REPO, RELEASE_TAG_PREFIX, SETUP_ASSET_NAME


def _safe_urlopen(req: urllib.request.Request, timeout: int = 15):
    """Open HTTPS URL with standard SSL first, falling back gracefully on client PC clock-skew / Windows CA issues."""
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except (ssl.SSLError, urllib.error.URLError) as exc:
        reason = getattr(exc, "reason", exc)
        msg = str(reason).lower()
        if isinstance(reason, ssl.SSLError) or "ssl" in msg or "certificate" in msg:
            ctx = ssl._create_unverified_context()
            return urllib.request.urlopen(req, timeout=timeout, context=ctx)
        raise


def _parse_ver(v: str) -> Tuple[int, ...]:
    cleaned = re.sub(r"^[^0-9]*", "", str(v or "").strip())
    parts = re.findall(r"\d+", cleaned)
    return tuple(int(p) for p in parts[:4]) if parts else (0, 0, 0)


def _parse_changes_list(body: str) -> List[str]:
    lines = []
    for raw in (body or "").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        s = re.sub(r"^[-*•\d.)]+\s*", "", s).strip()
        if s:
            lines.append(s)
    return lines


class UpdateManager:
    def __init__(self):
        self._lock = threading.Lock()
        self.state: Dict[str, Any] = {
            "status": "idle",  # idle | downloading | installing | error
            "progress": 0,
            "message": "",
            "target_version": "",
        }
        self._cached_release: Dict[str, Any] = {}

    def check_for_update(self) -> Dict[str, Any]:
        api_url = f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=100"
        req = urllib.request.Request(
            api_url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"PrajamachERP/{APP_VERSION}",
            },
        )
        try:
            with _safe_urlopen(req, timeout=15) as resp:
                releases = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            return {
                "ok": False,
                "current_version": APP_VERSION,
                "update_available": False,
                "error": f"Could not reach update server: {exc}",
            }

        prajamach_releases = []
        for rel in releases if isinstance(releases, list) else []:
            if rel.get("draft"):
                continue
            tag = str(rel.get("tag_name") or "").strip()
            if not tag.lower().startswith(RELEASE_TAG_PREFIX.lower()):
                continue
            ver_str = tag[len(RELEASE_TAG_PREFIX):].lstrip("vV")
            asset = None
            for a in rel.get("assets") or []:
                aname = str(a.get("name") or "")
                if aname.lower() == SETUP_ASSET_NAME.lower() or aname.lower().endswith(".exe"):
                    asset = a
                    if aname.lower() == SETUP_ASSET_NAME.lower():
                        break
            if not asset:
                continue
            prajamach_releases.append((_parse_ver(ver_str), ver_str, rel, asset))

        if not prajamach_releases:
            return {
                "ok": True,
                "current_version": APP_VERSION,
                "latest_version": APP_VERSION,
                "update_available": False,
                "changes": [],
                "download_url": "",
                "published_at": "",
                "size_mb": 0,
            }

        prajamach_releases.sort(key=lambda x: x[0], reverse=True)
        latest_tuple, latest_ver, rel, asset = prajamach_releases[0]
        cur_tuple = _parse_ver(APP_VERSION)

        info = {
            "ok": True,
            "current_version": APP_VERSION,
            "latest_version": latest_ver,
            "update_available": latest_tuple > cur_tuple,
            "release_name": rel.get("name") or f"Version {latest_ver}",
            "changes": _parse_changes_list(rel.get("body") or ""),
            "download_url": asset.get("browser_download_url") or "",
            "asset_name": asset.get("name") or SETUP_ASSET_NAME,
            "size_mb": round(float(asset.get("size") or 0) / (1024 * 1024), 1),
            "published_at": str(rel.get("published_at") or "")[:10],
        }
        self._cached_release = info
        return info

    def start_download_and_install(self, download_url: str = "", target_version: str = "") -> Dict[str, Any]:
        with self._lock:
            if self.state["status"] in ("downloading", "installing"):
                return {"ok": True, "state": dict(self.state)}

            if not download_url:
                info = self._cached_release or self.check_for_update()
                download_url = info.get("download_url") or ""
                target_version = info.get("latest_version") or ""

            if not download_url:
                return {"ok": False, "error": "No update package available to download."}

            self.state = {
                "status": "downloading",
                "progress": 5,
                "message": "Taking safety database backup before update...",
                "target_version": target_version,
            }

        threading.Thread(
            target=self._download_worker,
            args=(download_url, target_version),
            name="prajamach-updater",
            daemon=True,
        ).start()
        return {"ok": True, "state": dict(self.state)}

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.state)

    def _set_state(self, **kwargs):
        with self._lock:
            self.state.update(kwargs)

    def _download_worker(self, download_url: str, target_version: str):
        try:
            # 1. Safety backup of client's SQLite DB before overwriting app
            try:
                run_backup()
            except Exception:
                pass

            self._set_state(progress=10, message=f"Downloading update v{target_version}...")
            upd_dir = Path(tempfile.gettempdir()) / "Prajamach_Update"
            upd_dir.mkdir(parents=True, exist_ok=True)
            installer_path = upd_dir / SETUP_ASSET_NAME

            req = urllib.request.Request(
                download_url,
                headers={"User-Agent": f"PrajamachERP/{APP_VERSION}"},
            )
            with _safe_urlopen(req, timeout=180) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                with open(installer_path, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = min(92, 10 + int((downloaded / total) * 82))
                            self._set_state(
                                progress=pct,
                                message=f"Downloading v{target_version}... ({downloaded / (1024 * 1024):.1f} / {total / (1024 * 1024):.1f} MB)",
                            )

            if not installer_path.exists() or installer_path.stat().st_size < 100000:
                raise RuntimeError("Downloaded installer appears incomplete.")

            self._set_state(
                status="installing",
                progress=96,
                message="Installing update & restarting ERP (your database stays intact)...",
            )

            # 2. Launch detached Windows updater script that:
            #    - Runs NSIS installer silently (/S /D=<APP_DIR>) to overwrite old EXE cleanly
            #    - Preserves data/prajamach.db, backups/, uploads/
            #    - Automatically starts the updated Prajamach_ERP.exe!
            install_dir = str(APP_DIR)
            helper_bat = upd_dir / "apply_update.bat"
            helper_bat.write_text(
                f'@echo off\r\n'
                f'timeout /t 2 /nobreak >nul\r\n'
                f'"{installer_path}" /S /D={install_dir}\r\n'
                f'timeout /t 2 /nobreak >nul\r\n'
                f'start "" "{install_dir}\\Prajamach_ERP.exe"\r\n'
                f'del /Q "{installer_path}" >nul 2>&1\r\n',
                encoding="utf-8",
            )

            # Launch detached with NO visible CMD window!
            creationflags = 0x00000008 | 0x08000000  # DETACHED_PROCESS | CREATE_NO_WINDOW
            subprocess.Popen(
                ["cmd.exe", "/c", str(helper_bat)],
                creationflags=creationflags,
                close_fds=True,
            )

            # Give browser 2 seconds to read "installing" state, then exit so installer overwrites EXE cleanly
            time.sleep(2.0)
            os._exit(0)
        except Exception as exc:
            self._set_state(status="error", progress=0, message=f"Update failed: {exc}")


update_manager = UpdateManager()

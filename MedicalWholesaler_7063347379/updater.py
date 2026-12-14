"""Thread-safe In-App Software Updater with live download progress and Setup execution."""
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time

import requests

import db
from version import APP_SLUG, APP_VERSION, UPDATE_METADATA_URL

logger = logging.getLogger(__name__)

_download_lock = threading.Lock()
_download_state = {
    "status": "idle",
    "progress": 0,
    "downloaded_bytes": 0,
    "total_bytes": 0,
    "downloaded_mb": 0.0,
    "total_mb": 0.0,
    "speed": "",
    "error_message": None,
    "file_path": None,
    "version": None,
    "backup_file": "",
}


def parse_version_tuple(v_str) -> tuple:
    clean = str(v_str or "0").strip().lstrip("vV")
    parts = []
    for piece in clean.split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def _local_manifest() -> dict:
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base_dir, "version.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle) or {}
    except Exception:
        return {}


def _empty_info(error: str = "") -> dict:
    local = _local_manifest()
    return {
        "success": not bool(error),
        "update_available": False,
        "current_version": APP_VERSION,
        "latest_version": local.get("version", APP_VERSION),
        "title": local.get("title", ""),
        "release_date": local.get("release_date", ""),
        "summary": local.get("summary", ""),
        "highlights": local.get("highlights", []),
        "download_url": local.get("download_url", ""),
        "filesize_mb": local.get("filesize_mb", ""),
        "mandatory": bool(local.get("mandatory", False)),
        "history": local.get("history", []),
        "is_downloaded": False,
        "error": error,
        "checked_at": time.strftime("%d-%b-%Y %I:%M %p"),
    }


def check_for_updates() -> dict:
    current = parse_version_tuple(APP_VERSION)
    try:
        response = requests.get(
            UPDATE_METADATA_URL,
            params={"t": int(time.time())},
            timeout=8,
            headers={
                "User-Agent": f"{APP_SLUG}-Updater",
                "Cache-Control": "no-cache",
            },
        )
        response.raise_for_status()
        data = response.json() or {}
    except Exception as exc:
        logger.warning("Update check failed: %s", exc)
        return _empty_info()

    remote_version = str(data.get("version", APP_VERSION))
    is_newer = parse_version_tuple(remote_version) > current
    cached = os.path.join(tempfile.gettempdir(), f"{APP_SLUG}_Setup_v{remote_version}.exe")
    is_downloaded = os.path.exists(cached) and os.path.getsize(cached) >= 100 * 1024
    if is_downloaded:
        with _download_lock:
            _download_state["status"] = "completed"
            _download_state["progress"] = 100
            _download_state["file_path"] = cached
            _download_state["version"] = remote_version

    return {
        "success": True,
        "update_available": is_newer,
        "current_version": APP_VERSION,
        "latest_version": remote_version,
        "title": data.get("title", f"Release v{remote_version}"),
        "release_date": data.get("release_date", ""),
        "summary": data.get("summary", ""),
        "highlights": data.get("highlights", []),
        "download_url": data.get("download_url", ""),
        "filesize_mb": data.get("filesize_mb", ""),
        "mandatory": bool(data.get("mandatory", False)),
        "history": data.get("history", []),
        "is_downloaded": is_downloaded,
        "error": "",
        "checked_at": time.strftime("%d-%b-%Y %I:%M %p"),
    }


def get_download_status() -> dict:
    with _download_lock:
        return dict(_download_state)


def _download_worker(download_url: str, target_version: str):
    dest_path = os.path.join(tempfile.gettempdir(), f"{APP_SLUG}_Setup_v{target_version}.exe")
    try:
        # Automatic pre-update SQLite safety backup (data stays safely in %LOCALAPPDATA%)
        backup_name = ""
        try:
            bkp_path = db.create_sqlite_backup("pre_update")
            backup_name = os.path.basename(bkp_path)
            db.sync_backup_to_local_folder("pre_update")
        except Exception:
            pass

        with requests.get(
            download_url,
            stream=True,
            timeout=60,
            allow_redirects=True,
            headers={"User-Agent": f"{APP_SLUG}-Updater"},
        ) as response:
            response.raise_for_status()
            total_size = int(response.headers.get("content-length", 0))
            with _download_lock:
                _download_state["status"] = "downloading"
                _download_state["total_bytes"] = total_size
                _download_state["total_mb"] = round(total_size / (1024 * 1024), 2)
                _download_state["downloaded_bytes"] = 0
                _download_state["downloaded_mb"] = 0.0
                _download_state["progress"] = 0
                _download_state["speed"] = "Starting..."
                _download_state["version"] = target_version
                _download_state["error_message"] = None
                _download_state["backup_file"] = backup_name

            downloaded = 0
            last_check = time.time()
            bytes_since = 0
            speed_str = ""
            with open(dest_path, "wb") as handle:
                for chunk in response.iter_content(chunk_size=64 * 1024):
                    if not chunk:
                        continue
                    handle.write(chunk)
                    downloaded += len(chunk)
                    bytes_since += len(chunk)
                    now = time.time()
                    if now - last_check >= 0.5:
                        elapsed = max(0.01, now - last_check)
                        speed = bytes_since / elapsed
                        speed_str = (
                            f"{speed / (1024 * 1024):.1f} MB/s"
                            if speed >= 1024 * 1024
                            else f"{speed / 1024:.0f} KB/s"
                        )
                        bytes_since = 0
                        last_check = now
                    percent = int((downloaded / total_size) * 100) if total_size else 50
                    with _download_lock:
                        _download_state["downloaded_bytes"] = downloaded
                        _download_state["downloaded_mb"] = round(downloaded / (1024 * 1024), 2)
                        _download_state["progress"] = min(99, percent)
                        if speed_str:
                            _download_state["speed"] = speed_str

        if downloaded < 100 * 1024:
            raise RuntimeError("The downloaded setup package is incomplete or unavailable.")
        with open(dest_path, "rb") as vf:
            if vf.read(2) != b"MZ":
                raise RuntimeError("Invalid setup installer package received.")

        with _download_lock:
            _download_state["status"] = "completed"
            _download_state["progress"] = 100
            _download_state["downloaded_bytes"] = downloaded
            _download_state["downloaded_mb"] = round(downloaded / (1024 * 1024), 2)
            _download_state["file_path"] = dest_path
    except Exception as exc:
        logger.error("Download failed: %s", exc)
        if os.path.exists(dest_path):
            try:
                os.remove(dest_path)
            except OSError:
                pass
        with _download_lock:
            _download_state["status"] = "error"
            _download_state["error_message"] = str(exc)


def start_update_download(download_url: str, version_str: str):
    with _download_lock:
        if _download_state["status"] == "downloading":
            return False, "Download already in progress."
        _download_state["status"] = "downloading"
        _download_state["progress"] = 0
        _download_state["downloaded_bytes"] = 0
        _download_state["total_bytes"] = 0
        _download_state["downloaded_mb"] = 0.0
        _download_state["total_mb"] = 0.0
        _download_state["speed"] = ""
        _download_state["error_message"] = None
        _download_state["file_path"] = None
        _download_state["backup_file"] = ""
    threading.Thread(
        target=_download_worker,
        args=(download_url, str(version_str or APP_VERSION)),
        daemon=True,
    ).start()
    return True, "Download started."


def trigger_installer_execution(silent: bool = False):
    """Open the downloaded Setup wizard cleanly and exit this process after ~4s."""
    with _download_lock:
        installer_path = _download_state.get("file_path")

    if not installer_path or not os.path.exists(installer_path):
        temp_dir = tempfile.gettempdir()
        for name in sorted(os.listdir(temp_dir), reverse=True):
            if name.startswith(f"{APP_SLUG}_Setup_") and name.endswith(".exe"):
                candidate = os.path.join(temp_dir, name)
                if os.path.getsize(candidate) >= 100 * 1024:
                    installer_path = candidate
                    break

    if not installer_path or not os.path.exists(installer_path):
        return False, "Setup file was not found. Please download the update first."

    clean_env = {
        k: v for k, v in os.environ.items()
        if not k.upper().startswith("_MEI") and k.upper() not in ("TCL_LIBRARY", "TK_LIBRARY")
    }
    args = [installer_path] + (["/VERYSILENT", "/NORESTART"] if silent else [])
    if os.name == "nt" and not silent:
        try:
            os.startfile(installer_path)
        except Exception as exc:
            logger.warning("startfile failed: %s", exc)
            subprocess.Popen(
                args,
                env=clean_env,
                close_fds=True,
                creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            )
    else:
        subprocess.Popen(args, env=clean_env, close_fds=True)

    def shutdown_process():
        time.sleep(4)
        os._exit(0)

    threading.Thread(target=shutdown_process, daemon=True).start()
    return True, "The setup window is open. Click Next, Install, then Finish."


def cleanup_staging():
    """Remove stale temporary update folders if present."""
    import shutil
    staging = os.path.join(db.BASE_DIR, "_update_staging")
    if os.path.isdir(staging):
        shutil.rmtree(staging, ignore_errors=True)

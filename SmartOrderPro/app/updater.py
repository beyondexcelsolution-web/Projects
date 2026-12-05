"""Download a published SmartOrder Pro setup and open it on this PC."""
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time

import requests

from app import backup_manager
from version import APP_NAME, APP_VERSION, UPDATE_METADATA_URL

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


def parse_version_tuple(v_str):
    clean = str(v_str).strip().lstrip("vV")
    parts = []
    for piece in clean.split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def _local_manifest():
    base_dir = getattr(
        sys,
        "_MEIPASS",
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    )
    path = os.path.join(base_dir, "version.json")
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _empty_info(error=""):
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
        "mandatory": False,
        "history": local.get("history", []),
        "is_downloaded": False,
        "error": error,
        "checked_at": time.strftime("%d-%b-%Y %I:%M %p"),
    }


def check_for_updates():
    current = parse_version_tuple(APP_VERSION)
    try:
        response = requests.get(
            UPDATE_METADATA_URL,
            params={"t": int(time.time())},
            timeout=8,
            headers={
                "User-Agent": "SmartOrderPro-Updater",
                "Cache-Control": "no-cache",
            },
        )
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        logger.warning("Update check failed: %s", exc)
        return _empty_info()

    remote_version = str(data.get("version", "0.0.0"))
    is_newer = parse_version_tuple(remote_version) > current
    cached = os.path.join(tempfile.gettempdir(), f"SmartOrderPro_Setup_v{remote_version}.exe")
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
        "mandatory": data.get("mandatory", False),
        "history": data.get("history", []),
        "is_downloaded": is_downloaded,
        "error": "",
        "checked_at": time.strftime("%d-%b-%Y %I:%M %p"),
    }


def get_download_status():
    with _download_lock:
        return dict(_download_state)


def _download_worker(download_url, target_version, db_path=""):
    dest_path = os.path.join(tempfile.gettempdir(), f"SmartOrderPro_Setup_v{target_version}.exe")
    try:
        # Automatic pre-download SQLite safety backup (data stays 100% protected in %APPDATA%)
        backup_name = ""
        if db_path and os.path.exists(db_path):
            b_meta, _ = backup_manager.create_sqlite_backup(db_path, label="pre_update")
            if b_meta:
                backup_name = b_meta.get("filename", "")

        with requests.get(
            download_url,
            stream=True,
            timeout=60,
            headers={"User-Agent": "SmartOrderPro-Updater"},
        ) as response:
            response.raise_for_status()
            total_size = int(response.headers.get("content-length", 0))
            with _download_lock:
                _download_state["status"] = "downloading"
                _download_state["total_bytes"] = total_size
                _download_state["total_mb"] = round(total_size / (1024 * 1024), 2)
                _download_state["downloaded_bytes"] = 0
                _download_state["progress"] = 0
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
                        speed = bytes_since / (now - last_check)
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
                        _download_state["progress"] = percent
                        _download_state["speed"] = speed_str

        if downloaded < 100 * 1024:
            raise RuntimeError(
                "The update package is not available yet. Please try again after the next release is published."
            )

        with _download_lock:
            _download_state["status"] = "completed"
            _download_state["progress"] = 100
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


def start_update_download(download_url, version_str, db_path=""):
    with _download_lock:
        if _download_state["status"] == "downloading":
            return False, "Download already in progress."
        _download_state["status"] = "downloading"
        _download_state["progress"] = 0
        _download_state["error_message"] = None
        _download_state["file_path"] = None
        _download_state["backup_file"] = ""
    threading.Thread(
        target=_download_worker,
        args=(download_url, version_str, db_path),
        daemon=True,
    ).start()
    return True, "Download started."


def trigger_installer_execution(silent=False):
    """Open the setup window on this PC. The user clicks Next, Install, Finish."""
    with _download_lock:
        installer_path = _download_state.get("file_path")

    if not installer_path or not os.path.exists(installer_path):
        temp_dir = tempfile.gettempdir()
        for name in os.listdir(temp_dir):
            if name.startswith("SmartOrderPro_Setup_") and name.endswith(".exe"):
                candidate = os.path.join(temp_dir, name)
                if os.path.getsize(candidate) >= 100 * 1024:
                    installer_path = candidate
                    break

    if not installer_path or not os.path.exists(installer_path):
        return False, "The setup file was not found. Download the update and try again."

    try:
        os.startfile(installer_path)
    except Exception as exc:
        logger.warning("startfile failed: %s", exc)
        subprocess.Popen([installer_path])

    def shutdown_process():
        time.sleep(4)
        os._exit(0)

    threading.Thread(target=shutdown_process, daemon=True).start()
    return True, "The setup window is open. Choose Next, Install, then Finish."


def cleanup_staging():
    """Remove leftover temporary staging directory if present from older builds."""
    import shutil
    from app.trial_manager import get_data_dir

    staging = os.path.join(get_data_dir(), "_update_staging")
    if os.path.isdir(staging):
        shutil.rmtree(staging, ignore_errors=True)

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime

import requests

from version import APP_SLUG, APP_VERSION, UPDATE_METADATA_URL

_state_lock = threading.Lock()
_download_state = {
    "status": "idle",  # idle | downloading | completed | error
    "progress": 0,
    "downloaded_bytes": 0,
    "total_bytes": 0,
    "downloaded_mb": "0.0",
    "total_mb": "0.0",
    "speed": "0 KB/s",
    "error_message": "",
    "file_path": "",
    "version": "",
}


def parse_version_tuple(v_str):
    """Strip leading v/V and parse semantic version string into a 3-tuple of ints."""
    if not v_str:
        return (0, 0, 0)
    cleaned = str(v_str).strip().lstrip("vV").split("-")[0].split("+")[0]
    parts = []
    for seg in cleaned.split("."):
        digits = "".join(ch for ch in seg if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def _resource_path(rel_path):
    """Resolve bundled file path in both development and PyInstaller frozen mode."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel_path)


def _local_manifest():
    """Load bundled version.json as an offline fallback."""
    path = _resource_path("version.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {
            "version": APP_VERSION,
            "version_code": 100,
            "release_date": "",
            "title": f"v{APP_VERSION}",
            "summary": "Offline fallback manifest.",
            "highlights": [],
            "download_url": "",
            "filesize_mb": "0.0 MB",
            "mandatory": False,
            "history": [],
        }


def _cached_installer_path(version_str):
    clean_v = str(version_str or APP_VERSION).strip().lstrip("vV")
    return os.path.join(tempfile.gettempdir(), f"{APP_SLUG}_Setup_v{clean_v}.exe")


def check_for_updates():
    """Fetch remote version.json with cache busting; fall back cleanly when offline."""
    checked_at = datetime.now().strftime("%d %b %Y, %I:%M %p")
    fallback = _local_manifest()

    try:
        resp = requests.get(
            UPDATE_METADATA_URL,
            params={"t": int(time.time())},
            headers={"Cache-Control": "no-cache", "Pragma": "no-cache"},
            timeout=8,
        )
        resp.raise_for_status()
        manifest = resp.json()
        success = True
        error_msg = ""
    except Exception as exc:
        manifest = fallback
        success = False
        error_msg = f"Unable to reach update server ({exc}). Showing local release info."

    remote_version = str(manifest.get("version") or APP_VERSION).strip()
    update_available = parse_version_tuple(remote_version) > parse_version_tuple(APP_VERSION)

    cached_path = _cached_installer_path(remote_version)
    is_downloaded = os.path.exists(cached_path) and os.path.getsize(cached_path) >= 100 * 1024

    if is_downloaded:
        with _state_lock:
            if _download_state["status"] != "downloading":
                size_bytes = os.path.getsize(cached_path)
                size_mb = f"{size_bytes / (1024 * 1024):.1f}"
                _download_state.update(
                    {
                        "status": "completed",
                        "progress": 100,
                        "downloaded_bytes": size_bytes,
                        "total_bytes": size_bytes,
                        "downloaded_mb": size_mb,
                        "total_mb": size_mb,
                        "speed": "Cached",
                        "error_message": "",
                        "file_path": cached_path,
                        "version": remote_version,
                    }
                )

    return {
        "success": success,
        "update_available": update_available,
        "current_version": APP_VERSION,
        "latest_version": remote_version,
        "title": manifest.get("title", f"v{remote_version}"),
        "release_date": manifest.get("release_date", ""),
        "summary": manifest.get("summary", ""),
        "highlights": manifest.get("highlights", []),
        "download_url": manifest.get("download_url", ""),
        "filesize_mb": manifest.get("filesize_mb", "0.0 MB"),
        "mandatory": bool(manifest.get("mandatory", False)),
        "history": manifest.get("history", []),
        "is_downloaded": is_downloaded,
        "error": error_msg,
        "checked_at": checked_at,
    }


def get_download_status():
    with _state_lock:
        return dict(_download_state)


def _format_speed(bytes_per_sec):
    if bytes_per_sec >= 1024 * 1024:
        return f"{bytes_per_sec / (1024 * 1024):.1f} MB/s"
    return f"{max(1, int(bytes_per_sec / 1024))} KB/s"


def _download_worker(download_url, version_str, target_path):
    min_valid_bytes = 100 * 1024
    try:
        with requests.get(download_url, stream=True, timeout=60) as resp:
            resp.raise_for_status()
            content_type = (resp.headers.get("Content-Type") or "").lower()
            if "text/html" in content_type:
                raise ValueError("Server returned an HTML page instead of an installer executable.")

            total_bytes = int(resp.headers.get("Content-Length") or 0)
            total_mb = f"{total_bytes / (1024 * 1024):.1f}" if total_bytes > 0 else "0.0"

            with _state_lock:
                _download_state["total_bytes"] = total_bytes
                _download_state["total_mb"] = total_mb

            downloaded = 0
            last_ui_ts = time.time()
            last_bytes = 0

            with open(target_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=64 * 1024):
                    if not chunk:
                        continue
                    f.write(chunk)
                    downloaded += len(chunk)

                    now = time.time()
                    elapsed = now - last_ui_ts
                    if elapsed >= 0.5:
                        speed_bps = (downloaded - last_bytes) / max(elapsed, 0.01)
                        pct = int((downloaded / total_bytes) * 100) if total_bytes > 0 else 0
                        with _state_lock:
                            _download_state.update(
                                {
                                    "downloaded_bytes": downloaded,
                                    "downloaded_mb": f"{downloaded / (1024 * 1024):.1f}",
                                    "progress": min(pct, 99) if total_bytes > 0 else 50,
                                    "speed": _format_speed(speed_bps),
                                }
                            )
                        last_ui_ts = now
                        last_bytes = downloaded

        if downloaded < min_valid_bytes:
            raise ValueError("Downloaded file is smaller than 100 KB and appears incomplete.")

        final_mb = f"{downloaded / (1024 * 1024):.1f}"
        with _state_lock:
            _download_state.update(
                {
                    "status": "completed",
                    "progress": 100,
                    "downloaded_bytes": downloaded,
                    "total_bytes": total_bytes or downloaded,
                    "downloaded_mb": final_mb,
                    "total_mb": final_mb if total_bytes <= 0 else total_mb,
                    "speed": "Done",
                    "error_message": "",
                    "file_path": target_path,
                    "version": version_str,
                }
            )
    except Exception as exc:
        if os.path.exists(target_path):
            try:
                os.remove(target_path)
            except Exception:
                pass
        with _state_lock:
            _download_state.update(
                {
                    "status": "error",
                    "progress": 0,
                    "speed": "0 KB/s",
                    "error_message": str(exc),
                    "file_path": "",
                }
            )


def start_update_download(download_url, version_str):
    if not download_url:
        return False, "Download URL is not configured."

    target_path = _cached_installer_path(version_str)

    with _state_lock:
        if _download_state["status"] == "downloading":
            return False, "A download is already in progress."

        _download_state.update(
            {
                "status": "downloading",
                "progress": 0,
                "downloaded_bytes": 0,
                "total_bytes": 0,
                "downloaded_mb": "0.0",
                "total_mb": "0.0",
                "speed": "Starting...",
                "error_message": "",
                "file_path": target_path,
                "version": str(version_str or APP_VERSION),
            }
        )

    t = threading.Thread(
        target=_download_worker,
        args=(download_url, str(version_str or APP_VERSION), target_path),
        daemon=True,
    )
    t.start()
    return True, "Download started."


def _delayed_exit(delay_sec=4.0):
    time.sleep(delay_sec)
    os._exit(0)


def trigger_installer_execution(silent=False):
    with _state_lock:
        installer_path = _download_state.get("file_path") or ""
        ver = _download_state.get("version") or ""

    if not installer_path or not os.path.exists(installer_path):
        # Search tempdir for matching cached setup exe
        if ver:
            cand = _cached_installer_path(ver)
            if os.path.exists(cand):
                installer_path = cand

    if not installer_path or not os.path.exists(installer_path):
        temp_dir = tempfile.gettempdir()
        cands = [
            os.path.join(temp_dir, fn)
            for fn in os.listdir(temp_dir)
            if fn.startswith(f"{APP_SLUG}_Setup_v") and fn.endswith(".exe")
        ]
        cands.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        if cands:
            installer_path = cands[0]

    if not installer_path or not os.path.exists(installer_path):
        return False, "Installer file not found. Please download the update again."

    if os.path.getsize(installer_path) < 100 * 1024:
        return False, "Installer file is incomplete. Please re-download."

    try:
        if silent:
            subprocess.Popen([installer_path, "/VERYSILENT", "/NORESTART"])
        else:
            try:
                os.startfile(installer_path)
            except Exception:
                subprocess.Popen([installer_path])
    except Exception as exc:
        return False, f"Failed to launch installer: {exc}"

    threading.Thread(target=_delayed_exit, args=(4.0,), daemon=True).start()
    return True, "Installer launched. The application will close in 4 seconds so setup can complete."

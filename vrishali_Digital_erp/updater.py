import os
import sys
import ssl
import json
import time
import threading
import subprocess
import urllib.request
import urllib.error
from version import (
    APP_NAME, APP_VERSION, DEFAULT_GITHUB_REPO,
    RELEASE_TAG_PREFIX, INSTALLER_ASSET_KEYWORD, CURRENT_VERSION_CHANGES
)
import trial_manager
import backup_manager

try:
    import certifi
except Exception:
    certifi = None

_download_state = {
    "state": "idle",   # idle, downloading, ready, updating, error
    "percent": 0,
    "downloaded_mb": 0.0,
    "total_mb": 0.0,
    "file_path": "",
    "asset_name": "",
    "message": ""
}
_lock = threading.Lock()


def _get_ssl_context():
    """Returns a verified SSL context backed by certifi (essential for Windows & PyInstaller EXE)."""
    try:
        if certifi is not None:
            ca_path = certifi.where()
            if ca_path and os.path.exists(ca_path):
                return ssl.create_default_context(cafile=ca_path)
    except Exception:
        pass
    return ssl.create_default_context()


def _extract_version_from_tag(tag_str: str) -> str:
    clean = str(tag_str or "0.0.0").strip()
    if RELEASE_TAG_PREFIX and clean.lower().startswith(RELEASE_TAG_PREFIX.lower()):
        clean = clean[len(RELEASE_TAG_PREFIX):]
    return clean.lstrip("vV")


def _parse_ver(v_str: str) -> tuple:
    clean = _extract_version_from_tag(v_str)
    parts = []
    for p in clean.split("."):
        num = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(num) if num else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def _parse_changes_lines(body_text: str) -> list[str]:
    if not body_text:
        return ["Performance improvements and latest feature updates."]
    lines = []
    for raw in str(body_text).splitlines():
        line = raw.strip().lstrip("-*•").strip()
        if line and not line.startswith("#") and "full changelog" not in line.lower() and "github.com" not in line.lower():
            lines.append(line)
    return lines or ["Performance improvements and latest feature updates."]


def _pick_exe_asset(assets: list):
    for a in assets:
        aname = a.get("name", "")
        if aname.lower().endswith(".exe") and (INSTALLER_ASSET_KEYWORD.lower() in aname.lower() or "setup" in aname.lower()):
            return a
    for a in assets:
        if a.get("name", "").lower().endswith(".exe"):
            return a
    return None


def get_updates_dir():
    d = os.path.join(trial_manager.get_data_dir(), "updates")
    os.makedirs(d, exist_ok=True)
    return d


def cleanup_temp_updates():
    """Removes any leftover temporary update installer after an in-place upgrade finishes."""
    try:
        u_dir = get_updates_dir()
        for fname in os.listdir(u_dir):
            if fname.lower().endswith(".exe"):
                try:
                    os.remove(os.path.join(u_dir, fname))
                except Exception:
                    pass
    except Exception:
        pass


def check_for_updates(repo_slug: str = None) -> dict:
    """Checks for the latest release cleanly without exposing internal repository details to end users."""
    repo = (repo_slug or DEFAULT_GITHUB_REPO or "").strip().strip("/")
    api_url = f"https://api.github.com/repos/{repo}/releases?per_page=15"
    req = urllib.request.Request(
        api_url,
        headers={
            "User-Agent": f"{APP_NAME}/{APP_VERSION}",
            "Accept": "application/vnd.github+json"
        }
    )

    try:
        ctx = _get_ssl_context()
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            releases_raw = json.loads(resp.read().decode("utf-8"))

        if not isinstance(releases_raw, list) or len(releases_raw) == 0:
            return {
                "success": True,
                "current_version": APP_VERSION,
                "latest_version": APP_VERSION,
                "update_available": False,
                "download_url": "",
                "asset_name": "",
                "asset_size_mb": 0.0,
                "current_changes": CURRENT_VERSION_CHANGES,
                "message": f"You are running the latest version (v{APP_VERSION})."
            }

        latest_rel = None
        for rel in releases_raw:
            if rel.get("draft"):
                continue
            tag = str(rel.get("tag_name") or rel.get("name") or "")
            asset = _pick_exe_asset(rel.get("assets", []))
            is_our_release = (
                (RELEASE_TAG_PREFIX and tag.lower().startswith(RELEASE_TAG_PREFIX.lower()))
                or (asset and INSTALLER_ASSET_KEYWORD.lower() in asset.get("name", "").lower())
            )
            if not is_our_release:
                continue
            ver = _extract_version_from_tag(tag)
            clean_title = str(rel.get("name") or f"Version {ver}").replace(RELEASE_TAG_PREFIX, "v")
            candidate = {
                "version": ver,
                "title": clean_title,
                "published_at": (rel.get("published_at") or "")[:10],
                "changes": _parse_changes_lines(rel.get("body", "")),
                "asset_name": asset.get("name") if asset else "",
                "asset_size_mb": round((asset.get("size", 0) or 0) / (1024 * 1024), 2) if asset else 0.0,
                "download_url": asset.get("browser_download_url") if asset else "",
                "is_newer": _parse_ver(ver) > _parse_ver(APP_VERSION)
            }
            if latest_rel is None or _parse_ver(candidate["version"]) > _parse_ver(latest_rel["version"]):
                latest_rel = candidate

        if not latest_rel:
            return {
                "success": True,
                "current_version": APP_VERSION,
                "latest_version": APP_VERSION,
                "update_available": False,
                "download_url": "",
                "asset_name": "",
                "asset_size_mb": 0.0,
                "current_changes": CURRENT_VERSION_CHANGES,
                "message": f"You are running the latest version (v{APP_VERSION})."
            }

        return {
            "success": True,
            "current_version": APP_VERSION,
            "latest_version": latest_rel["version"],
            "update_available": latest_rel["is_newer"],
            "release_name": latest_rel["title"],
            "changes": latest_rel["changes"],
            "published_at": latest_rel["published_at"],
            "asset_name": latest_rel["asset_name"],
            "asset_size_mb": latest_rel["asset_size_mb"],
            "download_url": latest_rel["download_url"],
            "current_changes": CURRENT_VERSION_CHANGES
        }
    except Exception:
        return {
            "success": True,
            "current_version": APP_VERSION,
            "latest_version": APP_VERSION,
            "update_available": False,
            "download_url": "",
            "asset_name": "",
            "asset_size_mb": 0.0,
            "current_changes": CURRENT_VERSION_CHANGES,
            "message": f"You are running Version v{APP_VERSION}. New updates will appear here automatically."
        }


def get_download_progress() -> dict:
    with _lock:
        return dict(_download_state)


def apply_inplace_update(fpath: str, db_path: str = ""):
    """
    Overwrites ONLY the existing installed application files in-place without showing a new-install wizard
    and without ever touching the user's SQLite database/data. Automatically relaunches the updated app.
    """
    if not fpath or not os.path.exists(fpath):
        return False, "Update package not found."

    # 1. Automatic SQLite safety backup before overwriting app files (data is never deleted/modified)
    if db_path and os.path.exists(db_path):
        try:
            backup_manager.create_sqlite_backup(db_path, label="pre_update_safety")
        except Exception:
            pass

    try:
        if os.name == "nt":
            args = [
                fpath,
                "/SILENT",
                "/SP-",
                "/SUPPRESSMSGBOXES",
                "/NORESTART",
                "/CLOSEAPPLICATIONS",
                "/RESTARTAPPLICATIONS",
            ]
            # Lock exact existing install folder when running from frozen EXE so it strictly overwrites in-place
            if getattr(sys, "frozen", False):
                existing_dir = os.path.dirname(os.path.abspath(sys.executable))
                if existing_dir:
                    args.append(f"/DIR={existing_dir}")

            subprocess.Popen(
                args,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            )
        else:
            subprocess.Popen([fpath])

        return True, "Applying update in-place (your data is 100% safe). App will restart automatically in a few seconds..."
    except Exception as e:
        return False, f"Failed to apply update: {str(e)}"


def start_download_update(download_url: str, asset_name: str, db_path: str = "", auto_launch: bool = True):
    if not download_url:
        return False, "No newer update is available right now."

    # Always reuse a single temp file so multiple EXEs never pile up on disk
    cleanup_temp_updates()
    dest_path = os.path.join(get_updates_dir(), f"{APP_NAME}_latest_update.exe")

    def _worker():
        with _lock:
            _download_state.update({
                "state": "downloading",
                "percent": 0,
                "downloaded_mb": 0.0,
                "total_mb": 0.0,
                "file_path": dest_path,
                "asset_name": os.path.basename(asset_name or f"{APP_NAME}_latest_update.exe"),
                "message": "Downloading latest update..."
            })
        try:
            ctx = _get_ssl_context()
            req = urllib.request.Request(download_url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                with open(dest_path, "wb") as out_f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)
                        pct = int((downloaded / total) * 100) if total > 0 else 50
                        with _lock:
                            _download_state.update({
                                "percent": min(99, pct),
                                "downloaded_mb": round(downloaded / (1024 * 1024), 2),
                                "total_mb": round(total / (1024 * 1024), 2),
                                "message": "Downloading latest changes..."
                            })

            if auto_launch:
                with _lock:
                    _download_state.update({
                        "state": "ready",
                        "percent": 100,
                        "message": "Download complete! Overwriting app files in-place (your data stays safe)..."
                    })
                ok, launch_msg = apply_inplace_update(dest_path, db_path=db_path)
                with _lock:
                    _download_state.update({
                        "state": "updating" if ok else "ready",
                        "percent": 100,
                        "message": launch_msg
                    })
            else:
                with _lock:
                    _download_state.update({
                        "state": "ready",
                        "percent": 100,
                        "message": "Download complete! Ready to update."
                    })
        except Exception:
            with _lock:
                _download_state.update({
                    "state": "error",
                    "message": "Download interrupted. Please click Download & Update again."
                })

    threading.Thread(target=_worker, daemon=True).start()
    return True, "Downloading latest update... Your existing app will update in-place automatically."


def install_downloaded_update(db_path: str = ""):
    with _lock:
        fpath = _download_state.get("file_path", "")
        state = _download_state.get("state", "idle")

    if state not in ("ready", "updating") or not fpath or not os.path.exists(fpath):
        return False, "No downloaded update ready."

    return apply_inplace_update(fpath, db_path=db_path)

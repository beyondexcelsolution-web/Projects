import os
import sys
import ssl
import json
import sqlite3
import threading
import subprocess
import urllib.request
from datetime import datetime

from version import (
    APP_NAME,
    APP_DISPLAY_NAME,
    APP_VERSION,
    DEFAULT_GITHUB_REPO,
    RELEASE_TAG_PREFIX,
    INSTALLER_ASSET_KEYWORD,
    CURRENT_VERSION_CHANGES,
)

try:
    import certifi
except Exception:
    certifi = None

_download_state = {
    "state": "idle",   # idle, backing_up, downloading, ready, updating, error
    "percent": 0,
    "downloaded_mb": 0.0,
    "total_mb": 0.0,
    "file_path": "",
    "asset_name": "",
    "backup_file": "",
    "message": "",
}
_lock = threading.Lock()


def get_app_data_dir():
    base = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
    d = os.path.join(base, APP_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def get_updates_dir():
    d = os.path.join(get_app_data_dir(), "updates")
    os.makedirs(d, exist_ok=True)
    return d


def get_backups_dir():
    d = os.path.join(get_app_data_dir(), "backups")
    os.makedirs(d, exist_ok=True)
    return d


def _get_ssl_context():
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


def _parse_changes_lines(body_text: str):
    if not body_text:
        return ["Performance improvements and latest feature updates."]
    lines = []
    for raw in str(body_text).splitlines():
        line = raw.strip().lstrip("-*•").strip()
        if (
            line
            and not line.startswith("#")
            and "full changelog" not in line.lower()
            and "github.com" not in line.lower()
        ):
            lines.append(line)
    return lines or ["Performance improvements and latest feature updates."]


def _pick_exe_asset(assets: list):
    for a in assets:
        aname = a.get("name", "")
        if aname.lower().endswith(".exe") and (
            INSTALLER_ASSET_KEYWORD.lower() in aname.lower() or "setup" in aname.lower()
        ):
            return a
    for a in assets:
        if a.get("name", "").lower().endswith(".exe"):
            return a
    return None


def create_pre_update_backup(db_path: str):
    """Creates a safe, atomic SQLite backup of the client's existing database before updating."""
    if not db_path or not os.path.exists(db_path):
        return True, "", "No existing database to backup."

    try:
        bdir = get_backups_dir()
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = f"pre_update_v{APP_VERSION}_{ts}.db"
        dest = os.path.join(bdir, fname)

        src_conn = sqlite3.connect(db_path)
        dst_conn = sqlite3.connect(dest)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        # Keep latest 15 automatic backups to avoid clutter
        existing = sorted(
            [os.path.join(bdir, f) for f in os.listdir(bdir) if f.endswith(".db")],
            key=os.path.getmtime,
            reverse=True,
        )
        for old_f in existing[15:]:
            try:
                os.remove(old_f)
            except Exception:
                pass

        return True, fname, f"Safety backup saved ({fname})."
    except Exception as e:
        return False, "", f"Pre-update safety backup failed: {e}"


def cleanup_temp_updates():
    """Removes old temporary downloaded installers after an update completes."""
    try:
        u_dir = get_updates_dir()
        for fname in os.listdir(u_dir):
            if fname.lower().endswith((".exe", ".bat")):
                try:
                    os.remove(os.path.join(u_dir, fname))
                except Exception:
                    pass
    except Exception:
        pass


def check_for_updates(repo_slug: str = None) -> dict:
    """Fetches Ampack Rigid Pro releases & change lists from GitHub Releases."""
    repo = (repo_slug or DEFAULT_GITHUB_REPO or "").strip().strip("/")
    api_url = f"https://api.github.com/repos/{repo}/releases?per_page=30"
    req = urllib.request.Request(
        api_url,
        headers={
            "User-Agent": f"{APP_NAME}/{APP_VERSION}",
            "Accept": "application/vnd.github+json",
        },
    )

    fallback = {
        "success": True,
        "current_version": APP_VERSION,
        "latest_version": APP_VERSION,
        "update_available": False,
        "download_url": "",
        "asset_name": "",
        "asset_size_mb": 0.0,
        "changes": CURRENT_VERSION_CHANGES,
        "release_history": [
            {
                "version": APP_VERSION,
                "title": f"{APP_DISPLAY_NAME} v{APP_VERSION}",
                "published_at": "Current",
                "changes": CURRENT_VERSION_CHANGES,
                "is_newer": False,
            }
        ],
    }

    try:
        with urllib.request.urlopen(req, timeout=10, context=_get_ssl_context()) as resp:
            releases_raw = json.loads(resp.read().decode("utf-8"))

        matched_releases = []
        for rel in (releases_raw if isinstance(releases_raw, list) else []):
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
            clean_title = str(rel.get("name") or f"{APP_DISPLAY_NAME} v{ver}")
            matched_releases.append({
                "version": ver,
                "title": clean_title,
                "published_at": (rel.get("published_at") or "")[:10],
                "changes": _parse_changes_lines(rel.get("body", "")),
                "asset_name": asset.get("name") if asset else "",
                "asset_size_mb": round((asset.get("size", 0) or 0) / (1024 * 1024), 2) if asset else 0.0,
                "download_url": asset.get("browser_download_url") if asset else "",
                "is_newer": _parse_ver(ver) > _parse_ver(APP_VERSION),
            })

        matched_releases.sort(key=lambda r: _parse_ver(r["version"]), reverse=True)

        if not matched_releases:
            fallback["message"] = f"You are running the latest version (v{APP_VERSION})."
            return fallback

        latest_rel = matched_releases[0]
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
            "release_history": matched_releases[:10],
            "current_changes": CURRENT_VERSION_CHANGES,
            "message": (
                f"New version v{latest_rel['version']} is available to download!"
                if latest_rel["is_newer"]
                else f"You are up to date (v{APP_VERSION})."
            ),
        }
    except Exception:
        fallback["message"] = f"Running v{APP_VERSION}. Connect to internet to check for updates."
        return fallback


def get_download_progress() -> dict:
    with _lock:
        return dict(_download_state)


def apply_inplace_update(fpath: str):
    """
    Silently overwrites ONLY the installed app executable & binaries in-place.
    Client database at %LOCALAPPDATA%\\AmpackRigidPro\\rigid_pro.db is NEVER touched
    and automatically reconnects when the updated app relaunches.
    """
    if not fpath or not os.path.exists(fpath):
        return False, "Update installer file not found."

    try:
        if os.name == "nt":
            if getattr(sys, "frozen", False):
                existing_dir = os.path.dirname(os.path.abspath(sys.executable))
                exe_to_launch = os.path.abspath(sys.executable)
            else:
                existing_dir = os.path.join(
                    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                    "Programs",
                    APP_DISPLAY_NAME,
                )
                exe_to_launch = os.path.join(existing_dir, "RigidPro.exe")

            helper_bat = os.path.join(get_updates_dir(), "apply_rigid_update.bat")
            dir_arg = f'/DIR="{existing_dir}"' if existing_dir else ""
            bat_content = (
                "@echo off\r\n"
                "timeout /t 2 /nobreak >nul\r\n"
                "taskkill /F /IM RigidPro.exe >nul 2>&1\r\n"
                "timeout /t 1 /nobreak >nul\r\n"
                f'start "" /wait "{fpath}" /VERYSILENT /SP- /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /FORCECLOSEAPPLICATIONS {dir_arg}\r\n'
                f'if exist "{exe_to_launch}" start "" "{exe_to_launch}"\r\n'
            )
            with open(helper_bat, "w", encoding="utf-8") as bf:
                bf.write(bat_content)

            subprocess.Popen(
                ["cmd.exe", "/c", helper_bat],
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | 0x08000000,
            )
        else:
            subprocess.Popen([fpath])

        return True, "Installing update over old app (your database is 100% safe). App will restart automatically..."
    except Exception as e:
        return False, f"Failed to launch updater: {e}"


def start_download_and_update(download_url: str, asset_name: str, db_path: str = "", auto_launch: bool = True):
    """
    1. Creates an automatic safety backup of existing SQLite DB
    2. Downloads latest Windows Setup EXE with live progress
    3. Overwrites ONLY old app files in-place and relaunches connected to existing DB
    """
    if not download_url:
        return False, "No update download URL available."

    with _lock:
        if _download_state["state"] in ("backing_up", "downloading", "updating"):
            return True, _download_state["message"]
        _download_state.update({
            "state": "backing_up",
            "percent": 4,
            "downloaded_mb": 0.0,
            "total_mb": 0.0,
            "file_path": "",
            "asset_name": asset_name or "Ampack_Rigid_Pro_Setup.exe",
            "backup_file": "",
            "message": "Step 1/3: Creating safety backup of your existing database...",
        })

    def _worker():
        try:
            # STEP 1: Safety DB backup before anything touches disk
            if db_path and os.path.exists(db_path):
                ok_bk, bk_name, msg_bk = create_pre_update_backup(db_path)
                if not ok_bk:
                    with _lock:
                        _download_state.update({"state": "error", "message": msg_bk})
                    return
                with _lock:
                    _download_state.update({
                        "state": "downloading",
                        "percent": 10,
                        "backup_file": bk_name,
                        "message": f"Database backed up ({bk_name}). Step 2/3: Downloading update...",
                    })
            else:
                with _lock:
                    _download_state.update({
                        "state": "downloading",
                        "percent": 10,
                        "message": "Step 2/3: Downloading update...",
                    })

            # STEP 2: Download setup EXE
            safe_name = os.path.basename(asset_name or "Ampack_Rigid_Pro_Setup.exe")
            dest_path = os.path.join(get_updates_dir(), safe_name)
            req = urllib.request.Request(
                download_url,
                headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=60, context=_get_ssl_context()) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                with open(dest_path, "wb") as out_f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)
                        pct = int(10 + (downloaded / total) * 85) if total > 0 else 55
                        with _lock:
                            _download_state.update({
                                "state": "downloading",
                                "percent": min(95, pct),
                                "downloaded_mb": round(downloaded / (1024 * 1024), 2),
                                "total_mb": round(total / (1024 * 1024), 2),
                                "file_path": dest_path,
                                "message": f"Step 2/3: Downloading update ({round(downloaded / (1024 * 1024), 1)} MB)...",
                            })

            # STEP 3: Silent in-place overwrite (DB untouched)
            if auto_launch:
                with _lock:
                    _download_state.update({
                        "state": "updating",
                        "percent": 100,
                        "file_path": dest_path,
                        "message": "Step 3/3: Overwriting old app (existing database untouched)...",
                    })
                ok, launch_msg = apply_inplace_update(dest_path)
                with _lock:
                    _download_state.update({
                        "state": "updating" if ok else "ready",
                        "percent": 100,
                        "message": launch_msg,
                    })
            else:
                with _lock:
                    _download_state.update({
                        "state": "ready",
                        "percent": 100,
                        "file_path": dest_path,
                        "message": "Download complete! Ready to install.",
                    })
        except Exception as e:
            with _lock:
                _download_state.update({
                    "state": "error",
                    "message": f"Update interrupted: {e}",
                })

    threading.Thread(target=_worker, daemon=True).start()
    return True, "Safety backup started, downloading update next..."

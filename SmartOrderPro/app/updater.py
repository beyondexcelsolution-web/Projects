import json
import os
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from typing import Optional

from app import backup_manager
from app.version import (
    APP_DISPLAY_NAME,
    APP_NAME,
    APP_VERSION,
    CURRENT_VERSION_CHANGES,
    DEFAULT_GITHUB_REPO,
    INSTALLER_ASSET_KEYWORD,
    RELEASE_TAG_PREFIX,
    REPO_SUBFOLDER,
)

try:
    import certifi
except Exception:
    certifi = None

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGING_DIR = os.path.join(BASE_DIR, "_update_staging")
SYNC_STATE_PATH = os.path.join(BASE_DIR, ".sync_state.json")

_download_state = {
    "state": "idle",  # idle | backing_up | downloading | ready | installing | done | error
    "percent": 0,
    "downloaded_mb": 0.0,
    "total_mb": 0.0,
    "file_path": "",
    "asset_name": "",
    "update_mode": "",
    "target_sha": "",
    "target_version": "",
    "backup_file": "",
    "message": "",
}
_lock = threading.Lock()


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
        clean = clean[len(RELEASE_TAG_PREFIX) :]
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


def _parse_changes_lines(body_text: str) -> list:
    if not body_text:
        return ["Latest improvements and fixes."]
    lines = []
    for raw in str(body_text).splitlines():
        line = raw.strip().lstrip("-*•").strip()
        if line and not line.startswith("#") and "github.com" not in line.lower():
            lines.append(line)
    return lines or ["Latest improvements and fixes."]


def get_sync_state() -> dict:
    if os.path.exists(SYNC_STATE_PATH):
        try:
            with open(SYNC_STATE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"installed_commit_sha": "", "installed_version": APP_VERSION, "installed_at": ""}


def save_sync_state(commit_sha: str, version: str = APP_VERSION) -> None:
    data = {
        "installed_commit_sha": commit_sha or "",
        "installed_version": version or APP_VERSION,
        "installed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(SYNC_STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def cleanup_staging() -> None:
    """Removes internal staging folder so zero duplicate copies remain on disk."""
    try:
        if os.path.isdir(STAGING_DIR):
            shutil.rmtree(STAGING_DIR, ignore_errors=True)
    except Exception:
        pass


def _github_get_json(url: str):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"{APP_NAME}/{APP_VERSION}",
            "Accept": "application/vnd.github+json",
            "Cache-Control": "no-cache",
        },
    )
    ctx = _get_ssl_context()
    with urllib.request.urlopen(req, timeout=12, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _pick_exe_asset(assets: list):
    for a in assets:
        aname = a.get("name", "")
        if aname.lower().endswith(".exe") and (
            INSTALLER_ASSET_KEYWORD.lower() in aname.lower() or "setup" in aname.lower()
        ):
            return a
    return None


def check_for_updates(repo_slug: Optional[str] = None) -> dict:
    repo = (repo_slug or DEFAULT_GITHUB_REPO or "").strip().strip("/")
    sync_state = get_sync_state()
    installed_sha = sync_state.get("installed_commit_sha", "")
    ts_bust = int(time.time())

    pushed_changes = []
    latest_commit_sha = ""
    latest_commit_msg = ""
    latest_commit_date = ""
    fetch_error = ""

    # 1. Fetch live pushed commits for SmartOrderPro subfolder
    try:
        commits_url = (
            f"https://api.github.com/repos/{repo}/commits"
            f"?path={REPO_SUBFOLDER}&per_page=20&_t={ts_bust}"
        )
        commits_raw = _github_get_json(commits_url)
        if isinstance(commits_raw, list):
            for idx, c in enumerate(commits_raw):
                sha = str(c.get("sha") or "")
                cinfo = c.get("commit") or {}
                author = (cinfo.get("author") or {}).get("name") or "Developer"
                date_iso = (cinfo.get("author") or {}).get("date") or ""
                msg = str(cinfo.get("message") or "").splitlines()[0].strip()
                is_new = bool(installed_sha and sha != installed_sha and idx == 0)
                if installed_sha:
                    # Mark commits newer than installed_sha
                    pass
                pushed_changes.append(
                    {
                        "sha": sha,
                        "short_sha": sha[:7],
                        "message": msg,
                        "author": author,
                        "date": date_iso.replace("T", " ").replace("Z", "")[:16],
                        "is_installed": sha == installed_sha,
                    }
                )
            if pushed_changes:
                latest_commit_sha = pushed_changes[0]["sha"]
                latest_commit_msg = pushed_changes[0]["message"]
                latest_commit_date = pushed_changes[0]["date"]
    except Exception as e:
        fetch_error = str(e)

    # Mark pending (uninstalled) commits cleanly
    found_installed = False
    pending_commits_count = 0
    for item in pushed_changes:
        if item["sha"] == installed_sha and installed_sha:
            found_installed = True
            item["status"] = "Installed"
        elif not found_installed and installed_sha:
            item["status"] = "New Update"
            pending_commits_count += 1
        elif not installed_sha:
            item["status"] = "Latest on Repo" if item == pushed_changes[0] else "History"
        else:
            item["status"] = "Previous"

    # 2. Fetch GitHub Releases (if an EXE installer release exists)
    latest_rel = None
    try:
        rel_url = f"https://api.github.com/repos/{repo}/releases?per_page=15&_t={ts_bust}"
        releases_raw = _github_get_json(rel_url)
        if isinstance(releases_raw, list):
            for rel in releases_raw:
                if rel.get("draft"):
                    continue
                tag = str(rel.get("tag_name") or rel.get("name") or "")
                asset = _pick_exe_asset(rel.get("assets", []))
                is_our = (
                    (RELEASE_TAG_PREFIX and tag.lower().startswith(RELEASE_TAG_PREFIX.lower()))
                    or (asset and INSTALLER_ASSET_KEYWORD.lower() in asset.get("name", "").lower())
                )
                if not is_our:
                    continue
                ver = _extract_version_from_tag(tag)
                cand = {
                    "version": ver,
                    "title": str(rel.get("name") or f"v{ver}"),
                    "published_at": (rel.get("published_at") or "")[:10],
                    "changes": _parse_changes_lines(rel.get("body", "")),
                    "asset_name": asset.get("name") if asset else "",
                    "asset_size_mb": round((asset.get("size", 0) or 0) / (1024 * 1024), 2) if asset else 0.0,
                    "download_url": asset.get("browser_download_url") if asset else "",
                    "is_newer": _parse_ver(ver) > _parse_ver(APP_VERSION),
                }
                if latest_rel is None or _parse_ver(cand["version"]) > _parse_ver(latest_rel["version"]):
                    latest_rel = cand
    except Exception:
        pass

    has_newer_exe = bool(latest_rel and latest_rel["is_newer"] and latest_rel["download_url"])
    has_newer_commits = bool(latest_commit_sha and installed_sha and latest_commit_sha != installed_sha)
    if not installed_sha and latest_commit_sha:
        # First-time link: allow syncing latest commit if user wants
        has_newer_commits = False

    update_available = has_newer_exe or has_newer_commits
    zip_url = f"https://api.github.com/repos/{repo}/zipball/main"

    if has_newer_exe:
        update_mode = "exe_release"
        dl_url = latest_rel["download_url"]
        asset_name = latest_rel["asset_name"]
        target_ver = latest_rel["version"]
    else:
        update_mode = "source_sync"
        dl_url = zip_url if latest_commit_sha else ""
        asset_name = f"{APP_NAME}_inplace_package.zip"
        target_ver = latest_rel["version"] if latest_rel else APP_VERSION

    return {
        "success": True,
        "app_name": APP_DISPLAY_NAME,
        "repo": repo,
        "repo_subfolder": REPO_SUBFOLDER,
        "current_version": APP_VERSION,
        "current_commit_sha": installed_sha,
        "current_commit_short": installed_sha[:7] if installed_sha else "Local",
        "installed_at": sync_state.get("installed_at", ""),
        "latest_version": target_ver,
        "latest_commit_sha": latest_commit_sha,
        "latest_commit_short": latest_commit_sha[:7] if latest_commit_sha else "",
        "latest_commit_message": latest_commit_msg,
        "latest_commit_date": latest_commit_date,
        "pending_commits_count": pending_commits_count,
        "update_available": update_available,
        "update_mode": update_mode,
        "download_url": dl_url,
        "asset_name": asset_name,
        "asset_size_mb": latest_rel["asset_size_mb"] if has_newer_exe else 0.0,
        "release_changes": latest_rel["changes"] if latest_rel else CURRENT_VERSION_CHANGES,
        "current_changes": CURRENT_VERSION_CHANGES,
        "pushed_changes": pushed_changes,
        "fetch_error": fetch_error,
        "is_frozen_exe": bool(getattr(sys, "frozen", False)),
    }


def get_download_progress() -> dict:
    with _lock:
        return dict(_download_state)


def start_download_update(db_path: str, force_sync: bool = False):
    """
    1. Automatically creates and verifies SQLite backup BEFORE downloading.
    2. Downloads latest update ONLY into internal _update_staging (never Downloads folder).
    3. Leaves package staged for 1-click In-Place Install (no duplicate copies).
    """
    with _lock:
        if _download_state["state"] in ("backing_up", "downloading", "installing"):
            return False, "An update operation is already in progress."

    info = check_for_updates()
    dl_url = info.get("download_url")
    if not dl_url:
        return False, "No remote package available yet. Push SmartOrderPro to GitHub first."

    if not info.get("update_available") and not force_sync:
        # Still allow manual re-sync if user explicitly wants, or let UI pass force_sync=True
        pass

    def _worker():
        backup_fname = ""
        with _lock:
            _download_state.update(
                {
                    "state": "backing_up",
                    "percent": 5,
                    "downloaded_mb": 0.0,
                    "total_mb": 0.0,
                    "file_path": "",
                    "asset_name": info["asset_name"],
                    "update_mode": info["update_mode"],
                    "target_sha": info["latest_commit_sha"],
                    "target_version": info["latest_version"],
                    "backup_file": "",
                    "message": "Step 1/2: Creating verified SQLite safety backup before download...",
                }
            )

        # Mandatory pre-download backup
        if db_path and os.path.exists(db_path):
            b_meta, b_err = backup_manager.create_sqlite_backup(db_path, label="pre_update")
            if b_err or not b_meta:
                with _lock:
                    _download_state.update(
                        {
                            "state": "error",
                            "percent": 0,
                            "message": f"Backup failed, download aborted to protect data: {b_err}",
                        }
                    )
                return
            backup_fname = b_meta["filename"]

        # Clean staging folder so only one package ever exists
        cleanup_staging()
        os.makedirs(STAGING_DIR, exist_ok=True)
        dest_path = os.path.join(STAGING_DIR, info["asset_name"])

        with _lock:
            _download_state.update(
                {
                    "state": "downloading",
                    "percent": 15,
                    "backup_file": backup_fname,
                    "file_path": dest_path,
                    "message": f"Step 2/2: Backup saved ({backup_fname}). Downloading latest changes internally...",
                }
            )

        try:
            ctx = _get_ssl_context()
            req = urllib.request.Request(
                dl_url,
                headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            )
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
                        pct = int(15 + (downloaded / total) * 84) if total > 0 else min(95, 20 + int(downloaded / 50000))
                        with _lock:
                            _download_state.update(
                                {
                                    "percent": min(99, pct),
                                    "downloaded_mb": round(downloaded / (1024 * 1024), 2),
                                    "total_mb": round(total / (1024 * 1024), 2),
                                    "message": "Downloading latest update into internal staging...",
                                }
                            )

            with _lock:
                _download_state.update(
                    {
                        "state": "ready",
                        "percent": 100,
                        "file_path": dest_path,
                        "message": (
                            f"Backup ({backup_fname}) & download complete! "
                            f"Click 'Install & Overwrite In-Place' to apply update without creating copies."
                        ),
                    }
                )
        except Exception as e:
            cleanup_staging()
            with _lock:
                _download_state.update(
                    {
                        "state": "error",
                        "percent": 0,
                        "message": f"Download failed: {e}",
                    }
                )

    threading.Thread(target=_worker, daemon=True).start()
    return True, "Pre-update backup and internal download started."


def apply_inplace_update(db_path: str) -> tuple:
    """
    Installs the staged update directly OVER the current installation in-place:
    - Never touches smart_order_decider.db, backups/, or ORDERS SHEET.xlsx
    - Cleans up staging files so zero extra copies remain
    """
    with _lock:
        st = dict(_download_state)

    fpath = st.get("file_path", "")
    if not fpath or not os.path.exists(fpath):
        return False, "No downloaded update found in staging. Click Download Update first."

    with _lock:
        _download_state["state"] = "installing"
        _download_state["message"] = "Overwriting application files in-place (database & backups untouched)..."

    try:
        # Case A: Windows Inno Setup EXE (silent in-place overwrite into exact current dir)
        if fpath.lower().endswith(".exe"):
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
                if getattr(sys, "frozen", False):
                    existing_dir = os.path.dirname(os.path.abspath(sys.executable))
                    if existing_dir:
                        args.append(f"/DIR={existing_dir}")
                subprocess.Popen(
                    args,
                    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                )
            else:
                subprocess.Popen([fpath])

            with _lock:
                _download_state["state"] = "done"
                _download_state["message"] = "In-place installer launched. App will restart automatically in a few seconds."
            return True, _download_state["message"]

        # Case B: Source sync zipball -> overwrite ONLY SmartOrderPro app files in BASE_DIR
        protected_top = {
            "smart_order_decider.db",
            "smart_order_decider.db-wal",
            "smart_order_decider.db-shm",
            "smart_order_decider.db-journal",
            "backups",
            "_update_staging",
            ".sync_state.json",
            ".git",
            "ORDERS SHEET.xlsx",
        }

        updated_files = 0
        with zipfile.ZipFile(fpath, "r") as zf:
            marker = f"/{REPO_SUBFOLDER}/"
            for member in zf.infolist():
                if member.is_dir():
                    continue
                norm = member.filename.replace("\\", "/")
                idx = norm.find(marker)
                if idx == -1:
                    continue
                rel_path = norm[idx + len(marker) :].lstrip("/")
                if not rel_path:
                    continue
                top_seg = rel_path.split("/")[0]
                if top_seg in protected_top or rel_path.endswith((".db", ".sqlite", ".db-wal", ".db-shm")):
                    continue

                target_path = os.path.normpath(os.path.join(BASE_DIR, rel_path))
                if not target_path.startswith(os.path.normpath(BASE_DIR)):
                    continue
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                with zf.open(member, "r") as src_f, open(target_path, "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f)
                updated_files += 1

        if updated_files == 0:
            raise RuntimeError(f"No files found under {REPO_SUBFOLDER}/ in update archive.")

        if st.get("target_sha"):
            save_sync_state(st["target_sha"], st.get("target_version") or APP_VERSION)

        cleanup_staging()

        with _lock:
            _download_state.update(
                {
                    "state": "done",
                    "percent": 100,
                    "file_path": "",
                    "message": f"Updated {updated_files} file(s) in-place! Your database and backups were preserved.",
                }
            )
        return True, _download_state["message"]
    except Exception as e:
        with _lock:
            _download_state.update({"state": "error", "message": f"Install failed: {e}"})
        return False, f"Install failed: {e}"

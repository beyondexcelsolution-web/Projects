import os
import sys
import json
import time
import shutil
import hashlib
import sqlite3
import tempfile
import threading
import subprocess
import urllib.request
from datetime import datetime

from db import DB_PATH, INSTANCE_DIR, IS_FROZEN, BASE_DIR
from version import APP_VERSION, MANIFEST_URL, MANIFEST_CDN_URL, INSTALLER_URL, CHANGELOG

UPDATE_STATE = {
    "status": "idle",       # idle | backing_up | downloading | installing | done | error
    "progress": 0,
    "message": "",
    "backup_file": "",
    "error": "",
}


def parse_version(v):
    try:
        return tuple(int(x) for x in str(v or "0").strip().lstrip("v").split("."))
    except Exception:
        return (0, 0, 0)


def backup_database():
    """Creates an atomic, consistent SQLite backup before any update."""
    backup_dir = os.path.join(INSTANCE_DIR, "backups")
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(backup_dir, f"dsa_pnl_backup_v{APP_VERSION}_{ts}.db")

    if not os.path.exists(DB_PATH):
        raise FileNotFoundError("Active database file not found.")

    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(backup_path)
    try:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode = DELETE")
        dst.commit()
    finally:
        dst.close()
        src.close()

    if not os.path.exists(backup_path) or os.path.getsize(backup_path) < 4096:
        raise RuntimeError("Database backup verification failed.")
    return backup_path


def fetch_remote_manifest():
    """Fetches update_manifest.json from GitHub (cache-busted)."""
    ts = int(time.time())
    urls = [f"{MANIFEST_URL}?t={ts}", f"{MANIFEST_CDN_URL}?t={ts}"]
    last_err = None
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "PnLManager-Updater/2.2"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data
        except Exception as ex:
            last_err = ex
    raise RuntimeError(f"Unable to reach update server: {last_err}")


def check_for_updates():
    try:
        manifest = fetch_remote_manifest()
        latest_ver = manifest.get("version", APP_VERSION)
        changes = manifest.get("changes", [])
        download_url = manifest.get("download_url") or INSTALLER_URL
        sha256 = manifest.get("sha256", "")
        has_update = parse_version(latest_ver) > parse_version(APP_VERSION)
        return {
            "ok": True,
            "current_version": APP_VERSION,
            "latest_version": latest_ver,
            "has_update": has_update,
            "release_date": manifest.get("release_date", ""),
            "changes": changes if changes else CHANGELOG,
            "download_url": download_url,
            "sha256": sha256,
            "is_installed_app": IS_FROZEN,
        }
    except Exception as ex:
        return {
            "ok": False,
            "current_version": APP_VERSION,
            "latest_version": APP_VERSION,
            "has_update": False,
            "changes": CHANGELOG,
            "error": str(ex),
            "is_installed_app": IS_FROZEN,
        }


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _download_file(url, dest_path):
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "PnLManager-Updater/2.2"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        with open(dest_path, "wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if total > 0:
                    UPDATE_STATE["progress"] = min(92, 15 + int((done / total) * 75))


def start_update_install():
    """
    1. Safely backs up the SQLite database first.
    2. Downloads the latest PnL_Manager_Setup.exe & verifies SHA-256.
    3. Launches a detached Windows updater batch script that waits for the app
       to exit, silently overwrites the EXACT SAME install directory (no duplicate app!),
       preserves PnL_Manager_Data\\dsa_pnl.db, and relaunches the updated app!
    """
    if UPDATE_STATE["status"] in ("backing_up", "downloading", "installing"):
        return {"ok": False, "error": "Update is already in progress."}

    info = check_for_updates()
    if not info.get("ok"):
        return {"ok": False, "error": info.get("error") or "Cannot reach update server."}

    UPDATE_STATE.update({"status": "backing_up", "progress": 5, "message": "Backing up your database...", "error": "", "backup_file": ""})

    def worker():
        try:
            # 1. Atomic SQLite Backup FIRST
            bpath = backup_database()
            UPDATE_STATE["backup_file"] = bpath
            UPDATE_STATE["progress"] = 15

            # 2. Download new Setup Installer
            UPDATE_STATE["status"] = "downloading"
            UPDATE_STATE["message"] = f"Downloading v{info['latest_version']}..."
            tmp_dir = tempfile.gettempdir()
            setup_tmp = os.path.join(tmp_dir, "PnL_Manager_Setup_Update.exe")
            _download_file(info["download_url"], setup_tmp)

            # Verify SHA-256 if provided
            expected_hash = (info.get("sha256") or "").strip().lower()
            if expected_hash:
                actual_hash = _sha256_file(setup_tmp).lower()
                if actual_hash != expected_hash:
                    raise RuntimeError("Downloaded installer verification failed (checksum mismatch). Your old app & data are untouched.")

            UPDATE_STATE["status"] = "installing"
            UPDATE_STATE["progress"] = 95
            UPDATE_STATE["message"] = "Installing update over existing app & restarting..."

            # Determine exact target install directory (same folder so NEVER 2 apps!)
            install_dir = BASE_DIR if IS_FROZEN else os.path.join(os.environ.get("LOCALAPPDATA", tmp_dir), "PnL_Manager")
            exe_to_launch = os.path.join(install_dir, "PnL_Manager.exe")
            cur_pid = os.getpid()

            bat_path = os.path.join(tmp_dir, "pnl_apply_update.bat")
            bat_script = f"""@echo off
title Updating P&L Manager...
ping -n 3 127.0.0.1 >nul
taskkill /F /T /PID {cur_pid} >nul 2>&1
taskkill /F /T /IM PnL_Manager.exe >nul 2>&1
ping -n 3 127.0.0.1 >nul
start "" /wait "{setup_tmp}" /S /D={install_dir}
ping -n 2 127.0.0.1 >nul
if exist "{exe_to_launch}" start "" "{exe_to_launch}"
del /f /q "{setup_tmp}" >nul 2>&1
del /f /q "%~f0" >nul 2>&1
"""
            with open(bat_path, "w", encoding="utf-8") as bf:
                bf.write(bat_script)

            UPDATE_STATE["status"] = "done"
            UPDATE_STATE["progress"] = 100
            UPDATE_STATE["message"] = "Update ready! Restarting app now..."

            # Spawn updater detached and exit current process cleanly
            if os.name == "nt":
                flags = 0x00000008 | 0x08000000  # DETACHED_PROCESS | CREATE_NO_WINDOW
                subprocess.Popen(["cmd", "/c", bat_path], creationflags=flags, close_fds=True)
            else:
                subprocess.Popen(["sh", bat_path], close_fds=True)

            # Give browser 1.2s to receive status="done", then shut down current app so overwrite succeeds
            def shutdown_self():
                time.sleep(1.5)
                os._exit(0)

            if IS_FROZEN:
                threading.Thread(target=shutdown_self, daemon=True).start()
        except Exception as ex:
            UPDATE_STATE["status"] = "error"
            UPDATE_STATE["error"] = str(ex)
            UPDATE_STATE["message"] = str(ex)

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "started": True}

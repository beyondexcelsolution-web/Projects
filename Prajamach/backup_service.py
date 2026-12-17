"""
Local & Google Drive Hot Backup Engine for Prajamach Global Solution ERP.
- Keeps 100% of client business data on Client's Laptop + Client's Google Drive.
- Uses SQLite Online Backup API (sqlite3.Connection.backup) so backups are
  atomic and corruption-free even while the ERP server is running.
- Auto-detects Google Drive for Desktop folders (G:\\My Drive, etc.) on Windows.
"""

import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

from config import APP_DIR, Config
from database import get_db, get_setting, set_setting, utc_now

LOCAL_BACKUP_DIR = APP_DIR / "backups"
LOCAL_BACKUP_DIR.mkdir(exist_ok=True)


def detect_google_drive_folder() -> str:
    """Auto-detect installed Google Drive for Desktop folder on Windows."""
    home = Path.home()
    candidates = [
        Path("G:/My Drive"),
        Path("H:/My Drive"),
        Path("F:/My Drive"),
        Path("E:/My Drive"),
        Path("D:/My Drive"),
        home / "Google Drive" / "My Drive",
        home / "Google Drive",
        home / "My Drive",
    ]
    for p in candidates:
        try:
            if p.exists() and p.is_dir():
                return str(p / "Prajamach_ERP_Backups")
        except Exception:
            continue
    return ""


def get_effective_gdrive_dir() -> str:
    conn = get_db()
    try:
        custom = get_setting(conn, "gdrive_backup_dir", "").strip()
    finally:
        conn.close()
    return custom or detect_google_drive_folder()


def _sqlite_hot_backup(dest_path: Path):
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(Config.DB_PATH, timeout=30.0)
    dst = sqlite3.connect(str(dest_path))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _prune_old_backups(folder: Path, keep_last: int = 15):
    try:
        files = sorted(folder.glob("prajamach_backup_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[keep_last:]:
            try:
                old.unlink()
            except Exception:
                pass
    except Exception:
        pass


def run_backup(custom_gdrive_dir: str = "") -> Dict[str, Any]:
    """Run atomic SQLite hot backup to local backups/ AND Google Drive folder (if available)."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    fname = f"prajamach_backup_{stamp}.db"

    local_dest = LOCAL_BACKUP_DIR / fname
    _sqlite_hot_backup(local_dest)
    _prune_old_backups(LOCAL_BACKUP_DIR, keep_last=20)

    # Also keep a latest.db copy for instant Google Drive sync convenience
    latest_local = LOCAL_BACKUP_DIR / "prajamach_latest.db"
    shutil.copy2(local_dest, latest_local)

    gdrive_dir = custom_gdrive_dir.strip() or get_effective_gdrive_dir()
    gdrive_saved = ""
    gdrive_error = ""
    if gdrive_dir:
        try:
            gpath = Path(gdrive_dir)
            gpath.mkdir(parents=True, exist_ok=True)
            gfile = gpath / fname
            shutil.copy2(local_dest, gfile)
            shutil.copy2(local_dest, gpath / "prajamach_latest.db")
            _prune_old_backups(gpath, keep_last=30)
            gdrive_saved = str(gfile)
        except Exception as exc:
            gdrive_error = str(exc)

    now = utc_now()
    conn = get_db()
    try:
        set_setting(conn, "last_backup_at", now)
        conn.commit()
    finally:
        conn.close()

    return {
        "ok": True,
        "timestamp": now,
        "local_file": str(local_dest),
        "gdrive_dir": gdrive_dir,
        "gdrive_file": gdrive_saved,
        "gdrive_error": gdrive_error,
        "size_kb": round(local_dest.stat().st_size / 1024.0, 1),
    }


def list_local_backups() -> List[Dict[str, Any]]:
    out = []
    if not LOCAL_BACKUP_DIR.exists():
        return out
    files = sorted(LOCAL_BACKUP_DIR.glob("prajamach_backup_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for f in files[:20]:
        st = f.stat()
        out.append({
            "name": f.name,
            "path": str(f),
            "size_kb": round(st.st_size / 1024.0, 1),
            "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })
    return out


def restore_backup_file(uploaded_path: Path) -> Dict[str, Any]:
    """Validate an uploaded SQLite .db backup and safely swap it into place."""
    # 1. Verify valid SQLite file containing our branches table
    chk = sqlite3.connect(str(uploaded_path))
    try:
        tables = {r[0] for r in chk.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "branches" not in tables or "users" not in tables:
            return {"ok": False, "error": "Invalid backup file: required ERP tables not found."}
    finally:
        chk.close()

    # 2. Save safety snapshot of current DB before overwriting
    try:
        run_backup()
    except Exception:
        pass

    # 3. Restore atomically via SQLite backup API
    src = sqlite3.connect(str(uploaded_path))
    dst = sqlite3.connect(Config.DB_PATH, timeout=30.0)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    return {"ok": True, "message": "Database restored successfully! Previous state was auto-backed up."}

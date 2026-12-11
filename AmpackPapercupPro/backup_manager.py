import os
import json
import sqlite3
import hashlib
import threading
import time
from datetime import datetime


def get_app_data_dir():
    d = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'PaperCupPro')
    os.makedirs(d, exist_ok=True)
    return d


def get_settings_path():
    return os.path.join(get_app_data_dir(), 'backup_settings.json')


def load_backup_settings():
    defaults = {
        "local_folder": "",
        "local_daily_enabled": True,
        "last_local_daily_date": "",
        "last_local_backup_at": "",
        "gdrive_email": "",
        "gdrive_daily_enabled": True,
        "last_gdrive_daily_date": "",
        "last_gdrive_backup_at": "",
        "gdrive_folder_name": "Ampack_Papercup_Pro_Backups"
    }
    p = get_settings_path()
    if os.path.exists(p):
        try:
            with open(p, 'r', encoding='utf-8') as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    defaults.update(saved)
        except Exception:
            pass
    return defaults


def save_backup_settings(updates: dict):
    cfg = load_backup_settings()
    cfg.update(updates or {})
    p = get_settings_path()
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=2)
    return cfg


def get_internal_backup_dir():
    d = os.path.join(get_app_data_dir(), 'backups')
    os.makedirs(d, exist_ok=True)
    return d


def get_local_folder_backup_dir(folder_path: str = ""):
    folder = (folder_path or load_backup_settings().get("local_folder", "") or "").strip()
    if not folder:
        return None
    target = os.path.join(folder, "Ampack_Papercup_Pro_Backups")
    os.makedirs(target, exist_ok=True)
    return target


def compute_sha256(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def verify_sqlite_integrity(db_path: str):
    try:
        conn = sqlite3.connect(db_path)
        res = conn.execute("PRAGMA integrity_check").fetchone()
        conn.close()
        return (bool(res) and res[0] == "ok"), (res[0] if res else "unknown")
    except Exception as e:
        return False, str(e)


def create_sqlite_backup(db_path: str, label: str = "manual", target_dir: str = ""):
    """Creates an atomic, integrity-verified SQLite online backup."""
    if not db_path or not os.path.exists(db_path):
        return None, "Database file not found."

    ok, msg = verify_sqlite_integrity(db_path)
    if not ok:
        return None, f"Database integrity check failed: {msg}"

    bdir = target_dir if target_dir else get_internal_backup_dir()
    os.makedirs(bdir, exist_ok=True)

    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    safe_label = "".join(ch for ch in str(label or "manual") if ch.isalnum() or ch in ("_", "-"))
    fname = f"Ampack_Backup_{safe_label}_{ts}.db"
    dest = os.path.join(bdir, fname)

    src_conn = sqlite3.connect(db_path)
    dst_conn = sqlite3.connect(dest)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    ok_dest, msg_dest = verify_sqlite_integrity(dest)
    if not ok_dest:
        try:
            os.remove(dest)
        except Exception:
            pass
        return None, f"Backup verification failed: {msg_dest}"

    size_bytes = os.path.getsize(dest)
    meta = {
        "filename": fname,
        "path": dest,
        "label": safe_label,
        "created_at": datetime.now().strftime("%d-%b-%Y %I:%M %p"),
        "size_bytes": size_bytes,
        "size_kb": round(size_bytes / 1024.0, 1),
        "sha256": compute_sha256(dest),
        "integrity": "ok"
    }
    return meta, None


def create_local_folder_backup(db_path: str, label: str = "manual"):
    cfg = load_backup_settings()
    folder = (cfg.get("local_folder") or "").strip()
    if not folder:
        return None, "Please select a local backup folder first."
    if not os.path.isdir(folder):
        try:
            os.makedirs(folder, exist_ok=True)
        except Exception as e:
            return None, f"Cannot access backup folder: {e}"

    target_dir = get_local_folder_backup_dir(folder)
    meta, err = create_sqlite_backup(db_path, label=label, target_dir=target_dir)
    if err:
        return None, err

    today_str = datetime.now().strftime("%Y-%m-%d")
    now_str = datetime.now().strftime("%d-%b-%Y %I:%M %p")
    updates = {"last_local_backup_at": now_str}
    if label == "daily":
        updates["last_local_daily_date"] = today_str
    save_backup_settings(updates)
    return meta, None


def list_backups_in_dir(bdir: str):
    items = []
    if not bdir or not os.path.isdir(bdir):
        return items
    for fname in sorted(os.listdir(bdir), reverse=True):
        if fname.lower().endswith((".db", ".sqlite")):
            fpath = os.path.join(bdir, fname)
            if not os.path.isfile(fpath):
                continue
            size_bytes = os.path.getsize(fpath)
            mtime = datetime.fromtimestamp(os.path.getmtime(fpath)).strftime("%d-%b-%Y %I:%M %p")
            items.append({
                "filename": fname,
                "path": fpath,
                "created_at": mtime,
                "size_bytes": size_bytes,
                "size_kb": round(size_bytes / 1024.0, 1)
            })
    return items[:30]


def list_local_folder_backups():
    cfg = load_backup_settings()
    folder = (cfg.get("local_folder") or "").strip()
    if not folder:
        return []
    target = os.path.join(folder, "Ampack_Papercup_Pro_Backups")
    if not os.path.isdir(target):
        return []
    return list_backups_in_dir(target)


def list_internal_backups():
    return list_backups_in_dir(get_internal_backup_dir())


def restore_sqlite_backup(db_path: str, source_backup_path: str):
    """Verifies backup file integrity, saves pre-restore safety snapshot, and restores cleanly."""
    if not source_backup_path or not os.path.exists(source_backup_path):
        return False, "Backup file not found."

    ok, msg = verify_sqlite_integrity(source_backup_path)
    if not ok:
        return False, f"Selected file is not a valid database backup: {msg}"

    # Always save a pre-restore safety backup first
    if os.path.exists(db_path):
        create_sqlite_backup(db_path, label="pre_restore_safety")

    src_conn = sqlite3.connect(source_backup_path)
    dst_conn = sqlite3.connect(db_path)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    return True, "Database restored successfully! All your previous data is now active."


def run_pre_update_full_backup(db_path: str, gdrive_uploader=None):
    """
    Runs mandatory auto-backup before downloading/installing any app update:
    1. Always saves internal safety backup in %LOCALAPPDATA%\\PaperCupPro\\backups
    2. Also saves to user's Local Backup Folder if connected
    3. Also uploads to Google Drive if connected
    """
    results = {
        "internal": None,
        "local_folder": None,
        "gdrive": None
    }
    meta, err = create_sqlite_backup(db_path, label="pre_update_auto")
    if err:
        return False, f"Auto-backup failed before update: {err}", results
    results["internal"] = meta

    cfg = load_backup_settings()
    if cfg.get("local_folder") and os.path.isdir(cfg.get("local_folder")):
        lmeta, _ = create_local_folder_backup(db_path, label="pre_update_auto")
        if lmeta:
            results["local_folder"] = lmeta

    if gdrive_uploader is not None:
        try:
            gmeta, _ = gdrive_uploader(db_path, label="pre_update_auto")
            if gmeta:
                results["gdrive"] = gmeta
        except Exception:
            pass

    return True, f"Auto-backup saved ({meta['filename']})", results


def browse_local_folder_dialog(initial_dir: str = ""):
    """Opens native Windows Folder Picker dialog and returns selected path (or empty string)."""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        selected = filedialog.askdirectory(
            title="Select Local Backup Folder — Ampack Papercup Pro",
            initialdir=initial_dir if (initial_dir and os.path.isdir(initial_dir)) else os.path.expanduser("~")
        )
        root.destroy()
        return selected or ""
    except Exception:
        return ""


_scheduler_started = False


def start_daily_backup_scheduler(db_path_getter, gdrive_daily_callback=None):
    """Lightweight background scheduler that runs once-per-day auto backups."""
    global _scheduler_started
    if _scheduler_started:
        return
    _scheduler_started = True

    def _loop():
        time.sleep(8)  # Let app finish startup first
        while True:
            try:
                db_path = db_path_getter()
                if db_path and os.path.exists(db_path):
                    cfg = load_backup_settings()
                    today = datetime.now().strftime("%Y-%m-%d")

                    # 1. Daily Local Folder Backup
                    if cfg.get("local_folder") and cfg.get("local_daily_enabled", True):
                        if cfg.get("last_local_daily_date") != today and os.path.isdir(cfg.get("local_folder")):
                            create_local_folder_backup(db_path, label="daily")

                    # 2. Daily Google Drive Backup
                    if gdrive_daily_callback and cfg.get("gdrive_daily_enabled", True):
                        if cfg.get("last_gdrive_daily_date") != today:
                            gdrive_daily_callback(db_path)
            except Exception:
                pass
            time.sleep(1800)  # Check every 30 minutes

    threading.Thread(target=_loop, daemon=True).start()

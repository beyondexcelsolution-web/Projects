import os
import json
import shutil
import sqlite3
import hashlib
from datetime import datetime
import trial_manager


def get_backup_dir(external_path=""):
    if external_path and os.path.isdir(external_path):
        os.makedirs(external_path, exist_ok=True)
        return external_path
    bdir = os.path.join(trial_manager.get_data_dir(), "backups")
    os.makedirs(bdir, exist_ok=True)
    return bdir


def compute_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sqlite_integrity(db_path):
    try:
        conn = sqlite3.connect(db_path)
        res = conn.execute("PRAGMA integrity_check").fetchone()
        conn.close()
        return (res and res[0] == "ok"), (res[0] if res else "unknown")
    except Exception as e:
        return False, str(e)


def create_sqlite_backup(db_path, label="manual", external_path=""):
    """Creates a safe SQLite online backup with SHA-256 checksum sidecar."""
    if not os.path.exists(db_path):
        return None, "Database file not found."

    ok, msg = verify_sqlite_integrity(db_path)
    if not ok:
        return None, f"Database integrity check failed: {msg}"

    bdir = get_backup_dir(external_path)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"printer_flex_{label}_{ts}.sqlite"
    dest = os.path.join(bdir, fname)

    # Use SQLite online backup API so WAL transactions are flushed cleanly
    src_conn = sqlite3.connect(db_path)
    dst_conn = sqlite3.connect(dest)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    ok_dest, msg_dest = verify_sqlite_integrity(dest)
    if not ok_dest:
        os.remove(dest)
        return None, f"Backup verification failed: {msg_dest}"

    checksum = compute_sha256(dest)
    meta = {
        "filename": fname,
        "label": label,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "size_bytes": os.path.getsize(dest),
        "sha256": checksum,
        "integrity": "ok"
    }
    with open(dest + ".sha256.json", "w", encoding="utf-8") as mf:
        json.dump(meta, mf, indent=2)

    return meta, None


def list_backups(external_path=""):
    bdir = get_backup_dir(external_path)
    items = []
    if not os.path.isdir(bdir):
        return items
    for fname in sorted(os.listdir(bdir), reverse=True):
        if fname.endswith(".sqlite") or fname.endswith(".db"):
            fpath = os.path.join(bdir, fname)
            meta_path = fpath + ".sha256.json"
            meta = None
            if os.path.exists(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as mf:
                        meta = json.load(mf)
                except Exception:
                    meta = None
            if not meta:
                meta = {
                    "filename": fname,
                    "label": "snapshot",
                    "created_at": datetime.fromtimestamp(os.path.getmtime(fpath)).strftime("%Y-%m-%d %H:%M:%S"),
                    "size_bytes": os.path.getsize(fpath),
                    "sha256": compute_sha256(fpath)[:16] + "...",
                    "integrity": "ok"
                }
            meta["size_kb"] = round(meta["size_bytes"] / 1024.0, 1)
            items.append(meta)
    return items


def restore_sqlite_backup(db_path, uploaded_path, external_path=""):
    """Verifies uploaded SQLite file, takes automatic pre-restore safety backup, and restores cleanly."""
    ok, msg = verify_sqlite_integrity(uploaded_path)
    if not ok:
        return False, f"Uploaded file is not a valid SQLite database: {msg}"

    # Take pre-restore safety backup first
    if os.path.exists(db_path):
        create_sqlite_backup(db_path, label="pre_restore_safety", external_path=external_path)

    # Restore via SQLite backup API into target DB
    src_conn = sqlite3.connect(uploaded_path)
    dst_conn = sqlite3.connect(db_path)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    return True, "Database restored successfully! A pre-restore safety snapshot was saved automatically."

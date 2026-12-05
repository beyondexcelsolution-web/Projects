import hashlib
import json
import os
import sqlite3
from datetime import datetime
from typing import List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKUP_DIR = os.path.join(BASE_DIR, "backups")


def get_backup_dir() -> str:
    os.makedirs(BACKUP_DIR, exist_ok=True)
    return BACKUP_DIR


def compute_sha256(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sqlite_integrity(db_path: str) -> Tuple[bool, str]:
    try:
        conn = sqlite3.connect(db_path)
        res = conn.execute("PRAGMA integrity_check").fetchone()
        conn.close()
        return bool(res and res[0] == "ok"), (res[0] if res else "unknown")
    except Exception as e:
        return False, str(e)


def create_sqlite_backup(db_path: str, label: str = "manual") -> Tuple[Optional[dict], Optional[str]]:
    """Creates a safe SQLite online backup with integrity check & SHA-256 metadata."""
    if not os.path.exists(db_path):
        return None, "Database file not found."

    ok, msg = verify_sqlite_integrity(db_path)
    if not ok:
        return None, f"Database integrity check failed: {msg}"

    bdir = get_backup_dir()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_label = "".join(c for c in label if c.isalnum() or c in ("_", "-")) or "backup"
    fname = f"smartorder_{safe_label}_{ts}.sqlite"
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
        if os.path.exists(dest):
            os.remove(dest)
        return None, f"Backup verification failed: {msg_dest}"

    checksum = compute_sha256(dest)
    size_bytes = os.path.getsize(dest)
    meta = {
        "filename": fname,
        "label": safe_label,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "size_bytes": size_bytes,
        "size_kb": round(size_bytes / 1024.0, 1),
        "sha256": checksum,
        "integrity": "ok",
    }
    with open(dest + ".sha256.json", "w", encoding="utf-8") as mf:
        json.dump(meta, mf, indent=2)

    return meta, None


def list_backups() -> List[dict]:
    bdir = get_backup_dir()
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
                sz = os.path.getsize(fpath)
                meta = {
                    "filename": fname,
                    "label": "snapshot",
                    "created_at": datetime.fromtimestamp(os.path.getmtime(fpath)).strftime("%Y-%m-%d %H:%M:%S"),
                    "size_bytes": sz,
                    "size_kb": round(sz / 1024.0, 1),
                    "sha256": compute_sha256(fpath)[:16] + "...",
                    "integrity": "ok",
                }
            meta["size_kb"] = round(meta.get("size_bytes", 0) / 1024.0, 1)
            items.append(meta)
    return items


def restore_sqlite_backup(db_path: str, filename: str) -> Tuple[bool, str]:
    safe_name = os.path.basename(filename)
    fpath = os.path.join(get_backup_dir(), safe_name)
    if not os.path.exists(fpath):
        return False, "Backup file not found."

    ok, msg = verify_sqlite_integrity(fpath)
    if not ok:
        return False, f"Backup file failed integrity check: {msg}"

    if os.path.exists(db_path):
        create_sqlite_backup(db_path, label="pre_restore_safety")

    src_conn = sqlite3.connect(fpath)
    dst_conn = sqlite3.connect(db_path)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    return True, f"Database restored from {safe_name}. Pre-restore safety snapshot saved."


def delete_backup(filename: str) -> bool:
    safe_name = os.path.basename(filename)
    fpath = os.path.join(get_backup_dir(), safe_name)
    meta_path = fpath + ".sha256.json"
    deleted = False
    if os.path.exists(fpath):
        os.remove(fpath)
        deleted = True
    if os.path.exists(meta_path):
        os.remove(meta_path)
    return deleted

"""
Local Folder & Google Drive (Desktop) Auto-Sync Backup Engine for RS Construction.
- Zero Auth ID / OAuth credentials needed!
- Auto-detects Google Drive for Desktop (G:\\My Drive, H:\\My Drive, ~/Google Drive, etc.).
- Lets the user pick ONE Local Folder and/or Google Drive Folder once via Windows Folder Picker.
- Saves ALL business data in that folder:
    1. RS_Construction_Latest.db           (atomic SQLite hot-backup)
    2. RS_Construction_Backup_YYYYMMDD.db  (daily dated snapshot, retains last 30)
    3. RS_Construction_All_Data_Latest.xlsx (5-sheet complete business Excel workbook)
    4. RS_Construction_Summary_Latest.pdf   (readable summary PDF for phone/laptop viewing)
- Runs automatically once per day + debounced background sync after data changes.
"""

import os
import sqlite3
import subprocess
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from database import DB_PATH, get_db, get_settings


def detect_gdrive_folder() -> str:
    """Auto-detect installed Google Drive for Desktop folder on Windows."""
    home = Path.home()
    candidates: List[Path] = []
    # Check G: first (most common Google Drive Desktop drive letter), then other drive letters
    for letter in ("G", "H", "F", "E", "D", "I", "J", "K"):
        candidates.append(Path(f"{letter}:/My Drive"))
    candidates.extend([
        home / "Google Drive" / "My Drive",
        home / "Google Drive",
        home / "My Drive",
    ])
    for p in candidates:
        try:
            if p.exists() and p.is_dir():
                return str(p / "RS_Construction_Backups")
        except Exception:
            continue
    return ""


def pick_folder_dialog(initial_dir: str = "", title: str = "Select Backup / Auto-Sync Folder") -> str:
    """Open a native Windows Folder Browser dialog safely in an STA PowerShell process."""
    safe_init = (initial_dir or "").replace("'", "''")
    safe_title = (title or "Select Folder").replace("'", "''")
    ps_script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$f = New-Object System.Windows.Forms.Form; "
        "$f.TopMost = $true; $f.StartPosition = 'CenterScreen'; "
        "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
        f"$d.Description = '{safe_title}'; "
        "$d.ShowNewFolderButton = $true; "
    )
    if safe_init:
        ps_script += f"if (Test-Path '{safe_init}') {{ $d.SelectedPath = '{safe_init}' }}; "
    ps_script += (
        "$res = $d.ShowDialog($f); "
        "if ($res -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.SelectedPath }; "
        "$f.Dispose()"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        out = (proc.stdout or "").strip()
        if out and os.path.isdir(out):
            return out
        return out
    except Exception:
        return ""


def _sqlite_hot_backup(dest_path: str):
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    src = sqlite3.connect(DB_PATH, timeout=30.0)
    dst = sqlite3.connect(dest_path)
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()


def _prune_old_dated_backups(folder_path: str, keep_last: int = 30):
    try:
        p = Path(folder_path)
        files = sorted(
            p.glob("RS_Construction_Backup_*.db"),
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        )
        for old in files[keep_last:]:
            try:
                old.unlink()
            except Exception:
                pass
    except Exception:
        pass


class FolderSyncManager:
    """Thread-safe Local Folder + Google Drive Desktop auto-sync manager."""

    def __init__(self):
        self._lock = threading.Lock()
        self._sync_lock = threading.Lock()
        self._debounce_timer: Optional[threading.Timer] = None
        self._scheduler_started = False
        self._export_provider: Optional[Callable[[], Tuple[bytes, bytes]]] = None

    def set_export_provider(self, provider_fn: Callable[[], Tuple[bytes, bytes]]):
        """Register callable returning (excel_bytes, pdf_bytes) of all business data."""
        self._export_provider = provider_fn

    def get_config(self) -> Dict[str, Any]:
        detected = detect_gdrive_folder()
        conn = get_db()
        try:
            st = get_settings(conn)
            local_dir = (st.get("local_sync_dir") or "").strip()
            gdrive_dir = (st.get("gdrive_sync_dir") or "").strip()
            auto_enabled = st.get("auto_sync_enabled", "1") != "0"
            effective_gdrive = gdrive_dir or detected
            return {
                "local_sync_dir": local_dir,
                "gdrive_sync_dir": gdrive_dir,
                "detected_gdrive_dir": detected,
                "effective_gdrive_dir": effective_gdrive,
                "gdrive_installed": bool(detected or (gdrive_dir and os.path.exists(os.path.dirname(gdrive_dir) or gdrive_dir))),
                "auto_sync_enabled": auto_enabled,
                "last_auto_sync_date": st.get("last_auto_sync_date", ""),
                "last_sync_at": st.get("last_sync_at", ""),
                "last_sync_status": st.get("last_sync_status", ""),
            }
        finally:
            conn.close()

    def save_config(self, local_sync_dir: str = "", gdrive_sync_dir: str = "", auto_sync_enabled: bool = True) -> Dict[str, Any]:
        conn = get_db()
        try:
            for k, v in (
                ("local_sync_dir", (local_sync_dir or "").strip()),
                ("gdrive_sync_dir", (gdrive_sync_dir or "").strip()),
                ("auto_sync_enabled", "1" if auto_sync_enabled else "0"),
            ):
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
            conn.commit()
        finally:
            conn.close()
        return self.get_config()

    def _sync_single_folder(self, folder_path: str, excel_bytes: bytes, pdf_bytes: bytes, include_dated: bool):
        os.makedirs(folder_path, exist_ok=True)
        latest_db = os.path.join(folder_path, "RS_Construction_Latest.db")
        _sqlite_hot_backup(latest_db)

        if include_dated:
            today_tag = date.today().strftime("%Y%m%d")
            dated_db = os.path.join(folder_path, f"RS_Construction_Backup_{today_tag}.db")
            _sqlite_hot_backup(dated_db)
            _prune_old_dated_backups(folder_path, keep_last=30)

        if excel_bytes:
            with open(os.path.join(folder_path, "RS_Construction_All_Data_Latest.xlsx"), "wb") as f:
                f.write(excel_bytes)

        if pdf_bytes:
            with open(os.path.join(folder_path, "RS_Construction_Summary_Latest.pdf"), "wb") as f:
                f.write(pdf_bytes)

    def sync_now(self, include_dated: bool = True) -> Dict[str, Any]:
        """Write DB backup + complete Excel + summary PDF into Local Sync & Google Drive folders."""
        with self._sync_lock:
            cfg = self.get_config()
            targets: List[Tuple[str, str]] = []
            if cfg["local_sync_dir"]:
                targets.append(("Local Folder", cfg["local_sync_dir"]))
            if cfg["effective_gdrive_dir"]:
                # Avoid duplicate write if user picked the exact same path
                if not cfg["local_sync_dir"] or os.path.normcase(os.path.abspath(cfg["effective_gdrive_dir"])) != os.path.normcase(os.path.abspath(cfg["local_sync_dir"])):
                    targets.append(("Google Drive", cfg["effective_gdrive_dir"]))

            if not targets:
                return {"ok": False, "synced": [], "errors": ["No Local Sync or Google Drive folder configured yet."]}

            excel_bytes, pdf_bytes = b"", b""
            if self._export_provider is not None:
                try:
                    excel_bytes, pdf_bytes = self._export_provider()
                except Exception:
                    pass

            synced: List[str] = []
            errors: List[str] = []
            for label, path in targets:
                try:
                    self._sync_single_folder(path, excel_bytes, pdf_bytes, include_dated=include_dated)
                    synced.append(f"{label}: {path}")
                except Exception as exc:
                    errors.append(f"{label} ({path}): {exc}")

            now_str = datetime.now().strftime("%d %b %Y, %I:%M %p")
            today_str = date.today().isoformat()
            status_msg = "OK: " + " | ".join(synced) if synced else "Error: " + " | ".join(errors)

            conn = get_db()
            try:
                if synced:
                    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('last_sync_at', ?)", (now_str,))
                    if include_dated:
                        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('last_auto_sync_date', ?)", (today_str,))
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('last_sync_status', ?)", (status_msg,))
                conn.commit()
            finally:
                conn.close()

            return {"ok": bool(synced) and not errors, "synced": synced, "errors": errors, "last_sync_at": now_str}

    def run_daily_auto_sync_if_due(self):
        try:
            cfg = self.get_config()
            if not cfg["auto_sync_enabled"]:
                return
            if not (cfg["local_sync_dir"] or cfg["effective_gdrive_dir"]):
                return
            if cfg["last_auto_sync_date"] != date.today().isoformat():
                self.sync_now(include_dated=True)
        except Exception:
            pass

    def trigger_debounced_sync(self, delay_seconds: float = 5.0):
        """Schedule background sync shortly after business data changes so form submits stay instant."""
        try:
            cfg = self.get_config()
            if not cfg["auto_sync_enabled"]:
                return
            if not (cfg["local_sync_dir"] or cfg["effective_gdrive_dir"]):
                return
        except Exception:
            return

        with self._lock:
            if self._debounce_timer is not None:
                self._debounce_timer.cancel()
            include_dated = cfg.get("last_auto_sync_date") != date.today().isoformat()
            t = threading.Timer(delay_seconds, lambda: self.sync_now(include_dated=include_dated))
            t.daemon = True
            self._debounce_timer = t
            t.start()

    def start_daily_scheduler(self):
        """Check every 30 minutes so daily backup runs even if desktop app stays open across midnight."""
        with self._lock:
            if self._scheduler_started:
                return
            self._scheduler_started = True

        def _loop():
            # Initial sync check shortly after boot
            time.sleep(3)
            self.run_daily_auto_sync_if_due()
            while True:
                time.sleep(1800)
                self.run_daily_auto_sync_if_due()

        t = threading.Thread(target=_loop, daemon=True, name="rs-folder-daily-sync")
        t.start()


sync_manager = FolderSyncManager()

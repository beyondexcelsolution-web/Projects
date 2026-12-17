"""
Console-less Production Windows Desktop Launcher for Prajamach Global Solution ERP.
- ZERO black CMD window! Runs silently in background with Royal Blue 'P' System Tray icon.
- Single-instance safe: If already running in background, double-clicking the Desktop icon
  instantly opens http://127.0.0.1:5000 in the browser without starting a duplicate server!
- Auto-starts quietly with Windows (--silent mode) so mobile entries NEVER miss syncing.
- Client's Laptop = Main Server (SQLite + Google Drive Backup) + Zero-Storage RTDB Relay.
"""

import argparse
import logging
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from waitress import serve

from config import APP_DIR, BUNDLE_DIR, Config
from database import init_db
from firebase_sync import sync_manager
from backup_service import run_backup
from app import app


def setup_logging():
    log_dir = APP_DIR / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "server.log"

    # In --noconsole PyInstaller mode, sys.stdout/stderr can be None — redirect safely to log file
    if sys.stdout is None or sys.stderr is None:
        fh = open(log_file, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = fh
        if sys.stderr is None:
            sys.stderr = fh

    logging.basicConfig(
        filename=str(log_file),
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )


def is_erp_already_running(port: int) -> bool:
    """Check if Prajamach ERP is already serving on localhost:port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/login", timeout=1.5) as resp:
            if resp.status == 200 and b"Prajamach" in resp.read(4096):
                return True
    except Exception:
        pass
    return False


def find_available_port(preferred: int = 5000) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    return preferred


def start_auto_backup_scheduler():
    def _loop():
        time.sleep(15)
        while True:
            try:
                run_backup()
            except Exception as exc:
                logging.warning("Auto-backup error: %s", exc)
            time.sleep(6 * 3600)

    threading.Thread(target=_loop, name="gdrive-auto-backup", daemon=True).start()


def find_icon_path() -> str:
    for p in (
        APP_DIR / "prajamach.ico",
        BUNDLE_DIR / "installer_assets" / "prajamach.ico",
        BUNDLE_DIR / "prajamach.ico",
    ):
        if p.exists():
            return str(p)
    return ""


def main():
    setup_logging()
    parser = argparse.ArgumentParser(description="Prajamach Global Solution ERP Server")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    parser.add_argument("--silent", action="store_true", help="Start silently in background (Windows startup)")
    parser.add_argument("--no-tray", action="store_true", help="Run without system tray icon (headless test)")
    parser.add_argument("--port", type=int, default=None, help="Override HTTP server port")
    args = parser.parse_args()

    preferred_port = args.port or Config.SERVER_PORT

    # Single-instance check: If ERP is already running silently in background, just open browser & exit!
    if is_erp_already_running(preferred_port):
        if not args.no_browser and not args.silent:
            webbrowser.open(f"http://127.0.0.1:{preferred_port}")
        return

    # 1. Initialize local SQLite DB + Puja Samagri 3-branch seed + Pre-bundled RTDB Relay Preset
    init_db()

    # 2. Start Zero-Storage Firebase RTDB Relay worker (polls every 2.5s & deletes processed entries!)
    sync_manager.start_background_sync(interval_seconds=2.5)

    # 3. Start Local + Google Drive auto-backup scheduler
    start_auto_backup_scheduler()

    port = args.port or find_available_port(preferred_port)
    local_url = f"http://127.0.0.1:{port}"
    logging.info("Starting Prajamach Global Solution ERP on %s (Relay: %s)", local_url, sync_manager.get_rtdb_url())

    # 4. Run Waitress WSGI server in background daemon thread
    server_thread = threading.Thread(
        target=serve,
        args=(app,),
        kwargs={"host": Config.SERVER_HOST, "port": port, "threads": 8},
        name="waitress-erp-server",
        daemon=True,
    )
    server_thread.start()

    # 5. Open browser cleanly once server is ready (unless --silent / --no-browser)
    if not args.no_browser and not args.silent:
        def _open_when_ready():
            for _ in range(30):
                time.sleep(0.3)
                if is_erp_already_running(port):
                    webbrowser.open(local_url)
                    return
            webbrowser.open(local_url)
        threading.Thread(target=_open_when_ready, daemon=True).start()

    # 6. Run native Windows System Tray icon on main thread (ZERO black CMD window!)
    if sys.platform == "win32" and not args.no_tray:
        try:
            from tray_icon import PrajamachTrayApp
            tray = PrajamachTrayApp(
                url=local_url,
                icon_path=find_icon_path(),
                on_backup=run_backup,
                on_exit=lambda: os._exit(0),
            )
            tray.run_forever(show_startup_notice=not args.silent)
            return
        except Exception as exc:
            logging.warning("Tray fallback (%s), keeping server alive.", exc)

    # Headless fallback
    try:
        while server_thread.is_alive():
            time.sleep(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

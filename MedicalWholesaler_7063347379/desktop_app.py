import os
import sys
import time
import socket
import shutil
import subprocess
import threading
import webbrowser

# Support running both from source and from a PyInstaller frozen EXE
if getattr(sys, "frozen", False):
    BUNDLE_DIR = sys._MEIPASS
    APP_HOME = os.path.dirname(sys.executable)
    DATA_HOME = os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
        "MedicalWholesalerManagement",
    )
else:
    BUNDLE_DIR = os.path.dirname(os.path.abspath(__file__))
    APP_HOME = BUNDLE_DIR
    DATA_HOME = BUNDLE_DIR

sys.path.insert(0, BUNDLE_DIR)

import db

# Ensure SQLite data and backups persist safely across app updates/overwrites
db.BASE_DIR = DATA_HOME
db.DATA_DIR = os.path.join(DATA_HOME, "data")
db.BACKUP_DIR = os.path.join(DATA_HOME, "backups")
db.DB_PATH = os.path.join(db.DATA_DIR, "medflow.db")
os.makedirs(db.DATA_DIR, exist_ok=True)
os.makedirs(db.BACKUP_DIR, exist_ok=True)

# One-time seamless migration if a previous EXE stored medflow.db alongside sys.executable
if getattr(sys, "frozen", False):
    legacy_db = os.path.join(APP_HOME, "data", "medflow.db")
    if os.path.exists(legacy_db) and not os.path.exists(db.DB_PATH):
        try:
            shutil.copy2(legacy_db, db.DB_PATH)
        except Exception:
            pass

import app as flask_app

if getattr(sys, "frozen", False):
    flask_app.app.template_folder = os.path.join(BUNDLE_DIR, "templates")
    flask_app.app.static_folder = os.path.join(BUNDLE_DIR, "static")


def find_free_port(preferred: int = 5050) -> int:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", preferred))
            return preferred
    except OSError:
        pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_windows_app_browser():
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return shutil.which("msedge") or shutil.which("chrome")


def start_server(port: int):
    try:
        from waitress import serve
        serve(flask_app.app, host="127.0.0.1", port=port, threads=6)
    except Exception:
        flask_app.app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)


def _post_launch_tasks():
    try:
        db.sync_backup_to_local_folder("startup")
    except Exception:
        pass
    try:
        flask_app._refresh_remote_lock_if_due(force=True)
    except Exception:
        pass


def main():
    db.init_db(seed_demo=True)
    port = find_free_port(int(os.environ.get("PORT", 5079)))
    url = f"http://127.0.0.1:{port}"

    server_thread = threading.Thread(target=start_server, args=(port,), daemon=True)
    server_thread.start()

    # Wait briefly until Waitress binds port cleanly (no slow network block before window opens)
    for _ in range(60):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.03)

    threading.Thread(target=_post_launch_tasks, daemon=True).start()

    browser_exe = find_windows_app_browser()
    if browser_exe:
        profile_dir = os.path.join(db.DATA_DIR, "win_app_profile")
        os.makedirs(profile_dir, exist_ok=True)
        proc = subprocess.Popen(
            [
                browser_exe,
                f"--app={url}",
                f"--user-data-dir={profile_dir}",
                "--start-maximized",
                "--disable-features=TranslateUI",
                "--no-first-run",
            ]
        )
        try:
            proc.wait()
        finally:
            db.sync_backup_to_local_folder("close")
    else:
        webbrowser.open(url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            db.sync_backup_to_local_folder("close")


if __name__ == "__main__":
    main()

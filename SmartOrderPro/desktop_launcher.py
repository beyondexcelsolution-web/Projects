import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser

import uvicorn
from PIL import Image

from app import backup_manager, trial_manager, updater
from app.database import DB_PATH
from app.version import APP_VERSION


def _setup_logging():
    try:
        log_path = os.path.join(trial_manager.get_data_dir(), "smartorder.log")
        if getattr(sys, "frozen", False) or sys.stdout is None:
            log_file = open(log_path, "a", encoding="utf-8", buffering=1)
            sys.stdout = log_file
            sys.stderr = log_file
    except Exception:
        pass


_setup_logging()
updater.cleanup_staging()

from app.main import app  # noqa: E402


def find_free_port(preferred_port: int = 8120) -> int:
    for port in [preferred_port] + list(range(8121, 8160)):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", port))
            s.close()
            return port
        except Exception:
            s.close()
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _find_chromium_app_browser():
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def launch_desktop_window(url: str):
    browser_exe = _find_chromium_app_browser()
    if browser_exe:
        try:
            subprocess.Popen(
                [browser_exe, f"--app={url}", "--window-size=1380,840"],
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW,
            )
            return
        except Exception as e:
            print("App-mode launch failed, falling back to browser:", e)
    try:
        webbrowser.open(url)
    except Exception as e:
        print("Browser fallback failed:", e)


def _startup_auto_backup():
    try:
        if DB_PATH and os.path.exists(DB_PATH):
            backup_manager.create_sqlite_backup(DB_PATH, label="startup")
    except Exception as e:
        print("Startup backup notice:", e)


def _load_tray_icon_image():
    ico_path = os.path.join(trial_manager.get_bundle_dir(), "app_icon.ico")
    if os.path.exists(ico_path):
        try:
            return Image.open(ico_path)
        except Exception:
            pass
    return Image.new("RGB", (64, 64), (37, 70, 199))


def main():
    _startup_auto_backup()
    port = find_free_port(8120)
    url = f"http://127.0.0.1:{port}/?v={APP_VERSION}"

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    time.sleep(0.9)
    launch_desktop_window(url)

    try:
        import pystray

        def on_open(icon, item):
            launch_desktop_window(url)

        def on_exit(icon, item):
            server.should_exit = True
            icon.stop()
            os._exit(0)

        tray_menu = pystray.Menu(
            pystray.MenuItem("Open SmartOrder Pro", on_open, default=True),
            pystray.MenuItem("Exit SmartOrder Pro", on_exit),
        )
        tray = pystray.Icon(
            "SmartOrderPro",
            _load_tray_icon_image(),
            "SmartOrder Pro ERP (Running)",
            tray_menu,
        )
        tray.run()
    except Exception as e:
        print("Tray icon unavailable, keeping server alive:", e)
        try:
            while True:
                time.sleep(5)
        except KeyboardInterrupt:
            sys.exit(0)


if __name__ == "__main__":
    main()

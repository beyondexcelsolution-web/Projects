import os
import sys
import time
import socket
import subprocess
import threading
import webbrowser
import waitress
from PIL import Image
import trial_manager
import backup_manager
import updater


def _setup_logging():
    """Redirect stdout/stderr to %LOCALAPPDATA%/PrinterFlexERP/erp.log when running console-less."""
    try:
        log_path = os.path.join(trial_manager.get_data_dir(), "erp.log")
        if getattr(sys, "frozen", False) or sys.stdout is None:
            log_file = open(log_path, "a", encoding="utf-8", buffering=1)
            sys.stdout = log_file
            sys.stderr = log_file
    except Exception:
        pass


_setup_logging()
updater.cleanup_temp_updates()

from app import app, db_file  # noqa: E402


def find_free_port(preferred_port=5000):
    for port in [preferred_port] + list(range(5001, 5040)):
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


def launch_desktop_window(url):
    """Opens Edge/Chrome in clean native --app desktop window mode; falls back to default browser."""
    browser_exe = _find_chromium_app_browser()
    if browser_exe:
        try:
            subprocess.Popen(
                [browser_exe, f"--app={url}", "--window-size=1366,820"],
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
            )
            return
        except Exception as e:
            print("App-mode launch failed, falling back to webbrowser:", e)
    try:
        webbrowser.open(url)
    except Exception as e:
        print("Browser fallback failed:", e)


def _startup_auto_backup():
    try:
        if db_file and os.path.exists(db_file):
            backup_manager.create_sqlite_backup(db_file, label="startup")
    except Exception as e:
        print("Startup backup notice:", e)


def _load_tray_icon_image():
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    ico_path = os.path.join(base_dir, "app_icon.ico")
    if os.path.exists(ico_path):
        try:
            return Image.open(ico_path)
        except Exception:
            pass
    return Image.new("RGB", (64, 64), (219, 39, 119))


def main():
    _startup_auto_backup()
    port = find_free_port(5000)
    url = f"http://127.0.0.1:{port}/workspace"

    # Run Waitress WSGI server in background daemon thread
    server_thread = threading.Thread(
        target=lambda: waitress.serve(app, host="127.0.0.1", port=port, threads=8, _quiet=True),
        daemon=True
    )
    server_thread.start()

    # Wait briefly for server socket, then launch clean desktop window
    time.sleep(0.8)
    launch_desktop_window(url)

    # Sit cleanly in Windows System Tray
    try:
        import pystray

        def on_open(icon, item):
            launch_desktop_window(url)

        def on_exit(icon, item):
            icon.stop()
            os._exit(0)

        tray_menu = pystray.Menu(
            pystray.MenuItem("Open vrishali_Digital_erp", on_open, default=True),
            pystray.MenuItem("Exit vrishali_Digital_erp", on_exit),
        )
        tray = pystray.Icon(
            "vrishali_Digital_erp",
            _load_tray_icon_image(),
            "vrishali_Digital_erp (Running)",
            tray_menu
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

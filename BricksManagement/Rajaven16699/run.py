import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser


def _ensure_stdio():
    """In PyInstaller console=False builds, sys.stdout/stderr are None, which crashes Flask/Click."""
    if sys.stdout is None or sys.stderr is None:
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        log_dir = os.path.join(appdata, "BricksPlantManager")
        os.makedirs(log_dir, exist_ok=True)
        log_file = open(os.path.join(log_dir, "app.log"), "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = log_file
        if sys.stderr is None:
            sys.stderr = log_file


_ensure_stdio()

from PIL import Image  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402
from app import app  # noqa: E402
from firebase_sync import relay_manager  # noqa: E402
from folder_sync import sync_manager  # noqa: E402
from trial_manager import get_bundle_dir  # noqa: E402
from version import APP_NAME, APP_VERSION  # noqa: E402

HOST = "0.0.0.0"
PORT = 5000
URL = f"http://127.0.0.1:{PORT}/"


def _is_port_in_use(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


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


def launch_desktop_window(url=URL):
    browser_exe = _find_chromium_app_browser()
    if browser_exe:
        try:
            subprocess.Popen(
                [browser_exe, f"--app={url}", "--window-size=1360,830"],
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW,
            )
            return
        except Exception:
            pass
    try:
        webbrowser.open(url)
    except Exception:
        pass


def _load_tray_icon():
    for path in (
        os.path.join(get_bundle_dir(), "app_icon.ico"),
        os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "app_icon.ico"),
    ):
        if os.path.exists(path):
            try:
                return Image.open(path)
            except Exception:
                pass
    return Image.new("RGB", (64, 64), (194, 65, 12))


if __name__ == "__main__":
    try:
        # If already running (e.g., user clicked desktop icon again), open app window & exit cleanly
        if _is_port_in_use("127.0.0.1", PORT):
            launch_desktop_window(URL)
            sys.exit(0)

        print("\n===========================================================")
        print(f"  {APP_NAME} v{APP_VERSION} (15-Day Demo)")
        print(f"  Running at: {URL}")
        print("===========================================================\n")

        relay_manager.start_background_sync(interval_seconds=2.5)
        sync_manager.start_daily_scheduler()
        server = make_server(HOST, PORT, app, threaded=True)
        srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
        srv_thread.start()

        time.sleep(0.6)
        launch_desktop_window(URL)

        try:
            import pystray

            def on_open(icon, item):
                launch_desktop_window(URL)

            def on_updates(icon, item):
                launch_desktop_window(f"http://127.0.0.1:{PORT}/updates")

            def on_exit(icon, item):
                try:
                    server.shutdown()
                except Exception:
                    pass
                icon.stop()
                os._exit(0)

            menu = pystray.Menu(
                pystray.MenuItem(f"Open {APP_NAME}", on_open, default=True),
                pystray.MenuItem("Software Update", on_updates),
                pystray.MenuItem("Exit", on_exit),
            )
            tray = pystray.Icon("BricksPlantManager", _load_tray_icon(), f"{APP_NAME} v{APP_VERSION}", menu)
            tray.run()
        except Exception:
            # Fallback keep-alive if tray is unavailable
            while srv_thread.is_alive():
                time.sleep(1)
    except Exception:
        traceback.print_exc()
        raise

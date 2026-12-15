import os
import socket
import sys
import threading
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

from app import app  # noqa: E402
from version import APP_NAME, APP_VERSION  # noqa: E402

HOST = "127.0.0.1"
PORT = 5000
URL = f"http://{HOST}:{PORT}"


def _is_port_in_use(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def open_browser():
    try:
        webbrowser.open(URL)
    except Exception:
        pass


if __name__ == "__main__":
    try:
        # If already running (e.g., user clicked desktop icon again), open browser & exit cleanly
        if _is_port_in_use(HOST, PORT):
            open_browser()
            sys.exit(0)

        print("\n===========================================================")
        print(f"  {APP_NAME} v{APP_VERSION}")
        print(f"  Running at: {URL}")
        print("===========================================================\n")

        if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
            threading.Timer(1.2, open_browser).start()

        app.run(host=HOST, port=PORT, debug=False, use_reloader=False)
    except Exception:
        traceback.print_exc()
        raise

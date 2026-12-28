import os
import sys
import time
import socket
import ctypes
import logging
import threading
import webbrowser
import json
import subprocess
import urllib.request

from db import init_db, ensure_seed_db_copied, DB_PATH, INSTANCE_DIR
from seed_data import seed_database
from version import APP_VERSION
from app import app


PORT_FILE = os.path.join(INSTANCE_DIR, "active_port.txt")


def get_running_server_version(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/version", timeout=0.8) as r:
            if r.status == 200:
                data = json.loads(r.read().decode("utf-8"))
                return data.get("version")
    except Exception:
        pass
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/auth/demo-accounts", timeout=0.8) as r:
            if r.status == 200:
                return "OLDER"
    except Exception:
        pass
    return None


def _kill_stale_listener_on_port(port):
    """Terminates an older P&L Manager process still holding port 5055 so the new version binds 5055."""
    if os.name != "nt":
        return
    my_pid = os.getpid()
    try:
        out = subprocess.check_output(["netstat", "-ano", "-p", "TCP"], text=True, stderr=subprocess.DEVNULL)
        pids = set()
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[3] == "LISTENING" and parts[1].endswith(f":{port}"):
                if parts[4].isdigit() and int(parts[4]) != my_pid:
                    pids.add(parts[4])
        for pid in pids:
            subprocess.run(["taskkill", "/F", "/T", "/PID", pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if pids:
            time.sleep(1.0)
    except Exception:
        pass


def check_existing_instance():
    """If the SAME version is already running, open browser; if an OLDER version holds port 5055, stop it cleanly."""
    candidate_ports = []
    if os.path.exists(PORT_FILE):
        try:
            with open(PORT_FILE, "r") as f:
                candidate_ports.append(int(f.read().strip()))
        except Exception:
            pass
    if 5055 not in candidate_ports:
        candidate_ports.append(5055)

    for p in candidate_ports:
        running_ver = get_running_server_version(p)
        if running_ver == APP_VERSION:
            url = f"http://localhost:{p}/?v={APP_VERSION}"
            if not os.environ.get("NO_BROWSER"):
                webbrowser.open(url)
            return p
        elif running_ver is not None:
            _kill_stale_listener_on_port(p)
    return None


def find_free_port(preferred=5055, max_tries=45):
    for port in range(preferred, preferred + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    return preferred


def style_windows_console():
    if os.name != "nt":
        return
    try:
        ctypes.windll.kernel32.SetConsoleTitleW("P&L Manager — DSA Finance Suite")
        # Clean Light White background + Royal Navy text (no black CMD window)
        os.system("color F1")
        os.system("mode con: cols=72 lines=24")
        os.system("cls")
    except Exception:
        pass


def open_browser_later(url):
    time.sleep(0.9)
    try:
        webbrowser.open(url)
    except Exception:
        pass


def main():
    # Single-instance check: if already running, open browser immediately and exit
    if not os.environ.get("PORT"):
        running_port = check_existing_instance()
        if running_port:
            return

    if not os.environ.get("NO_BROWSER"):
        style_windows_console()

    # Instant first-launch DB setup
    copied = ensure_seed_db_copied()
    init_db()
    if not copied:
        try:
            seed_database(force=False)
        except Exception as ex:
            print(f"  [Notice] Seed check: {ex}")

    port = int(os.environ.get("PORT", find_free_port(5055)))
    try:
        with open(PORT_FILE, "w") as f:
            f.write(str(port))
    except Exception:
        pass

    local_url = f"http://localhost:{port}/?v={APP_VERSION}"

    print("")
    print("  ==================================================================")
    print(f"    P&L MANAGER v{APP_VERSION}  —  DSA FINANCE SUITE (LOCAL SERVER)")
    print("  ==================================================================")
    print(f"    Status      : RUNNING")
    print(f"    Open App    : {local_url}")
    print(f"    Database    : {DB_PATH}")
    print("  ------------------------------------------------------------------")
    print("    DEMO LOGIN ACCOUNTS  (Password for all: 123456)")
    print("      * Super Admin         : superadmin")
    print("      * Admin               : admin")
    print("      * Sr. Vertical Head   : yogesh")
    print("      * Vertical Head       : prashant")
    print("      * South Vertical Head : subbu")
    print("      * Head P&L Manager    : sridhar")
    print("      * P&L / Branch Mgr    : harish")
    print("      * Employee            : triveni")
    print("  ------------------------------------------------------------------")
    print("    Your browser is opening automatically.")
    print("    Keep this window open while using P&L Manager.")
    print("    Close this window (X) whenever you want to stop the app.")
    print("  ==================================================================")
    print("")

    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    if not os.environ.get("NO_BROWSER"):
        threading.Thread(target=open_browser_later, args=(local_url,), daemon=True).start()

    try:
        app.run(host="127.0.0.1", port=port, debug=False, threaded=True, use_reloader=False)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            if os.path.exists(PORT_FILE):
                os.remove(PORT_FILE)
        except Exception:
            pass


if __name__ == "__main__":
    main()

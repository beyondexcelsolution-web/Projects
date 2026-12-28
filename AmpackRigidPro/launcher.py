import os
import time
import socket
import threading
import subprocess
import webbrowser
import urllib.request
import app


def find_free_port(start_port=5050):
    for port in range(start_port, start_port + 50):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", port))
                return port
        except OSError:
            continue
    return 5050


def start_flask(port):
    app.init_db()
    app.app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True)


def wait_for_server(port, timeout=15):
    url = f"http://127.0.0.1:{port}/"
    start = time.time()
    while time.time() - start < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1) as res:
                if res.status == 200:
                    return True
        except Exception:
            time.sleep(0.2)
    return False


def open_window(port):
    url = f"http://127.0.0.1:{port}"
    profile_dir = os.path.expandvars(r"%LOCALAPPDATA%\AmpackRigidPro\AppProfile")
    os.makedirs(profile_dir, exist_ok=True)

    edge_paths = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
    ]

    edge_exe = None
    for p in edge_paths:
        if os.path.exists(p):
            edge_exe = p
            break

    if edge_exe:
        cmd = [
            edge_exe,
            f"--app={url}",
            f"--user-data-dir={profile_dir}",
            "--window-size=1360,900",
            "--no-first-run",
            "--no-default-browser-check",
        ]
        try:
            return subprocess.Popen(cmd)
        except Exception:
            pass

    webbrowser.open(url)
    return None


def main():
    port = find_free_port(5050)
    server_thread = threading.Thread(target=start_flask, args=(port,), daemon=True)
    server_thread.start()

    if not wait_for_server(port, timeout=15):
        time.sleep(2)

    proc = open_window(port)
    start_time = time.time()
    time.sleep(3)

    while True:
        time.sleep(2)
        now = time.time()
        if proc is not None and proc.poll() is not None:
            if (now - start_time > 10) and (now - app.LAST_HEARTBEAT > 6):
                break
        if now - start_time > 30:
            if now - app.LAST_HEARTBEAT > 12:
                break


if __name__ == "__main__":
    main()

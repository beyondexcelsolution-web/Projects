import os
import re
import shutil
import socket
import subprocess
import threading
from typing import Dict, Optional


def get_lan_ip() -> str:
    """Return the local Wi-Fi/LAN IPv4 address for same-network mobile access."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    try:
        host_ip = socket.gethostbyname(socket.gethostname())
        if host_ip and not host_ip.startswith("127."):
            return host_ip
    except Exception:
        pass
    return "127.0.0.1"


class ShareTunnelManager:
    """Manages LAN URL info and optional Cloudflare Quick Tunnel for instant mobile preview."""

    def __init__(self, port: int = 5000):
        self.port = port
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._public_url: str = ""
        self._status: str = "idle"
        self._error: str = ""

    def _find_cloudflared(self) -> Optional[str]:
        found = shutil.which("cloudflared")
        if found:
            return found
        candidates = [
            os.path.expandvars(r"%ProgramFiles%\cloudflared\cloudflared.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\cloudflared\cloudflared.exe"),
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Cloudflare.cloudflared_Microsoft.Winget.Source_8wekyb3d8bbwe\cloudflared.exe"),
        ]
        for path in candidates:
            if os.path.exists(path):
                return path
        return None

    def get_status(self) -> Dict:
        lan_ip = get_lan_ip()
        with self._lock:
            running = self._proc is not None and self._proc.poll() is None
            if not running and self._status in ("starting", "running"):
                self._status = "stopped"
                self._public_url = ""
            return {
                "lan_ip": lan_ip,
                "lan_url": f"http://{lan_ip}:{self.port}",
                "lan_employee_url": f"http://{lan_ip}:{self.port}/employee-app",
                "cloudflared_available": bool(self._find_cloudflared()),
                "tunnel_status": self._status,
                "public_url": self._public_url,
                "error": self._error,
            }

    def start(self) -> Dict:
        exe = self._find_cloudflared()
        if not exe:
            return {
                "success": False,
                "error": "cloudflared is not installed on this PC. Use Firebase Employee PWA Link or Same-WiFi LAN URL instead.",
            }
        with self._lock:
            if self._proc is not None and self._proc.poll() is None and self._public_url:
                return {"success": True, **self.get_status()}
            self._stop_locked()
            self._status = "starting"
            self._error = ""
            self._public_url = ""
            try:
                self._proc = subprocess.Popen(
                    [exe, "tunnel", "--url", f"http://127.0.0.1:{self.port}", "--no-autoupdate"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                threading.Thread(target=self._watch_output, args=(self._proc,), daemon=True).start()
                return {"success": True, "tunnel_status": "starting"}
            except Exception as exc:
                self._status = "error"
                self._error = str(exc)
                return {"success": False, "error": str(exc)}

    def _watch_output(self, proc: subprocess.Popen):
        pattern = re.compile(r"(https://[a-zA-Z0-9-]+\.trycloudflare\.com)")
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                m = pattern.search(line)
                if m:
                    with self._lock:
                        if self._proc is proc:
                            self._public_url = m.group(1)
                            self._status = "running"
                if proc.poll() is not None:
                    break
        except Exception as exc:
            with self._lock:
                if self._proc is proc:
                    self._error = str(exc)
                    self._status = "error"

    def _stop_locked(self):
        if self._proc is not None:
            try:
                if self._proc.poll() is None:
                    self._proc.terminate()
            except Exception:
                pass
            self._proc = None
        self._public_url = ""
        self._status = "idle"
        self._error = ""

    def stop(self) -> Dict:
        with self._lock:
            self._stop_locked()
        return {"success": True, **self.get_status()}


tunnel_manager = ShareTunnelManager(port=5000)

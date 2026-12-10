import base64
import ctypes
import datetime
import json
import os
import re
import socket
import subprocess
import sys
import threading
import tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tkinter import messagebox, ttk

import qrcode
from PIL import Image, ImageDraw, ImageTk
import win32con
import win32print
import win32ui

try:
    import pystray
    HAS_TRAY = True
except Exception:
    HAS_TRAY = False

DEFAULT_PORT = 9191
DISCOVERY_PORT = 9192
APP_NAME = "Kirana Print Bridge"


def get_resource_path(filename: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, filename)


def get_config_path() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "KiranaPrintBridge")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "config.json")


def load_config() -> dict:
    path = get_config_path()
    default = {
        "port": DEFAULT_PORT,
        "bill_printer": "",
        "barcode_printer": "",
        "bill_mode": "AUTO",      # AUTO (RAW then GDI) | RAW | GDI
        "barcode_mode": "AUTO",   # AUTO (RAW then GDI) | RAW | GDI
    }
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                default.update(data)
        except Exception:
            pass
    return default


def save_config(cfg: dict) -> None:
    path = get_config_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass


def get_windows_printers() -> list:
    printers = []
    try:
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        for item in win32print.EnumPrinters(flags):
            name = item[2]
            if name and name not in printers:
                printers.append(name)
    except Exception:
        pass
    try:
        default_p = win32print.GetDefaultPrinter()
        if default_p and default_p in printers:
            printers.remove(default_p)
            printers.insert(0, default_p)
        elif default_p:
            printers.insert(0, default_p)
    except Exception:
        pass
    return printers


def _is_valid_lan_ip(ip: str) -> bool:
    if not ip:
        return False
    if ip.startswith("127.") or ip.startswith("169.254.") or ip == "0.0.0.0":
        return False
    return bool(re.match(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$", ip))


def _ipconfig_ranked_ips() -> list[str]:
    """Parses Windows ipconfig to rank real Wi-Fi/Hotspot/Ethernet IPs above VirtualBox/VMware/WSL."""
    preferred, secondary, virtual = [], [], []
    virtual_kw = ("virtual", "vmware", "vbox", "hyper-v", "vethernet", "wsl", "loopback", "bluetooth", "npcap", "vpn", "tap-", "tun")
    primary_kw = ("wi-fi", "wifi", "wireless", "wlan", "local area connection*", "ethernet")
    try:
        out = subprocess.check_output(
            ["ipconfig"],
            text=True,
            errors="ignore",
            creationflags=0x08000000,
            timeout=3,
        )
        current_adapter = ""
        for raw_line in out.splitlines():
            line = raw_line.rstrip()
            if line and not line.startswith(" ") and line.endswith(":"):
                current_adapter = line[:-1].lower()
                continue
            m = re.search(r"IPv4[^:]*:\s*(\d{1,3}(?:\.\d{1,3}){3})", line, re.IGNORECASE)
            if not m:
                continue
            ip = m.group(1)
            if not _is_valid_lan_ip(ip):
                continue
            if any(k in current_adapter for k in virtual_kw):
                virtual.append(ip)
            elif any(k in current_adapter for k in primary_kw):
                preferred.append(ip)
            else:
                secondary.append(ip)
    except Exception:
        pass

    ordered = []
    for bucket in (preferred, secondary, virtual):
        for ip in bucket:
            if ip not in ordered:
                ordered.append(ip)
    return ordered


def get_local_ip() -> str:
    # 1. Active route probe (8.8.8.8 for Internet, 10.255.255.255 works offline on LAN/Hotspot!)
    for target in ("8.8.8.8", "10.255.255.255"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.4)
            s.connect((target, 80))
            ip = s.getsockname()[0]
            s.close()
            if _is_valid_lan_ip(ip) and not ip.startswith("192.168.56."):
                return ip
        except Exception:
            pass

    # 2. Windows adapter-ranked IPs (Wi-Fi / Hotspot / Ethernet before Virtual adapters)
    ranked = _ipconfig_ranked_ips()
    if ranked:
        return ranked[0]

    # 3. Hostname interface fallback
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if _is_valid_lan_ip(ip):
                return ip
    except Exception:
        pass

    return "127.0.0.1"


def get_all_local_ips() -> list:
    ips = []
    primary = get_local_ip()
    if _is_valid_lan_ip(primary):
        ips.append(primary)
    for ip in _ipconfig_ranked_ips():
        if ip not in ips and _is_valid_lan_ip(ip):
            ips.append(ip)
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if _is_valid_lan_ip(ip) and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    return ips or ["127.0.0.1"]


def print_raw_to_windows_printer(printer_name: str, raw_bytes: bytes) -> None:
    if not printer_name:
        raise RuntimeError("Windows me koi printer select nahi hai.")
    handle = win32print.OpenPrinter(printer_name)
    try:
        win32print.StartDocPrinter(handle, 1, ("KiranaPOS Print", None, "RAW"))
        try:
            win32print.StartPagePrinter(handle)
            win32print.WritePrinter(handle, raw_bytes)
            win32print.EndPagePrinter(handle)
        finally:
            win32print.EndDocPrinter(handle)
    finally:
        win32print.ClosePrinter(handle)


def print_text_gdi_fallback(printer_name: str, text: str) -> None:
    if not printer_name:
        raise RuntimeError("Windows me koi printer select nahi hai.")
    dc = win32ui.CreateDC()
    dc.CreatePrinterDC(printer_name)
    try:
        dc.StartDoc("KiranaPOS Receipt")
        dc.StartPage()
        font_title = win32ui.CreateFont({"name": "Consolas", "height": 34, "weight": 900})
        font_bold = win32ui.CreateFont({"name": "Consolas", "height": 26, "weight": 800})
        font_normal = win32ui.CreateFont({"name": "Consolas", "height": 24, "weight": 500})
        y = 30
        lines = (text or "Kirana POS Test Print").splitlines()
        title_done = False
        for line in lines:
            stripped = line.strip()
            if not title_done and stripped:
                dc.SelectObject(font_title)
                dc.TextOut(20, y, line)
                y += 40
                title_done = True
            elif stripped.startswith(("TOTAL:", "GRAND TOTAL:", "YOU SAVE:", "MRP TOTAL:")):
                dc.SelectObject(font_bold)
                dc.TextOut(20, y, line)
                y += 34
            else:
                dc.SelectObject(font_normal)
                dc.TextOut(20, y, line)
                y += 30
        dc.EndPage()
        dc.EndDoc()
    finally:
        dc.DeleteDC()


def dispatch_print_job(printer_name: str, raw_bytes: bytes, fallback_text: str, mode: str) -> str:
    if not printer_name:
        raise RuntimeError("Printer select nahi kiya gaya hai. Kirana Print Bridge window me printer select karein.")

    if mode == "GDI":
        print_text_gdi_fallback(printer_name, fallback_text)
        return "GDI"

    if mode == "RAW":
        print_raw_to_windows_printer(printer_name, raw_bytes)
        return "RAW"

    # AUTO mode: Try RAW first (best for thermal & barcode printers), fallback to GDI if driver rejects RAW
    try:
        print_raw_to_windows_printer(printer_name, raw_bytes)
        return "RAW"
    except Exception as raw_err:
        if fallback_text.strip():
            print_text_gdi_fallback(printer_name, fallback_text)
            return "GDI (fallback)"
        raise raw_err


def get_startup_vbs_path() -> str:
    startup_dir = os.path.join(
        os.environ.get("APPDATA", ""),
        "Microsoft",
        "Windows",
        "Start Menu",
        "Programs",
        "Startup",
    )
    return os.path.join(startup_dir, "KiranaPrintBridge.vbs")


def is_autostart_enabled() -> bool:
    return os.path.exists(get_startup_vbs_path())


def set_autostart(enabled: bool) -> None:
    vbs_path = get_startup_vbs_path()
    if enabled:
        os.makedirs(os.path.dirname(vbs_path), exist_ok=True)
        if getattr(sys, "frozen", False):
            cmd = f'"{sys.executable}"'
        else:
            cmd = f'"{sys.executable}" "{os.path.abspath(__file__)}"'
        content = (
            'Set WshShell = CreateObject("WScript.Shell")\n'
            f'WshShell.Run {json.dumps(cmd)}, 0, False\n'
        )
        with open(vbs_path, "w", encoding="utf-8") as f:
            f.write(content)
    else:
        if os.path.exists(vbs_path):
            os.remove(vbs_path)


def has_firewall_rule() -> bool:
    try:
        res = subprocess.run(
            ["netsh", "advfirewall", "firewall", "show", "rule", "name=KiranaPrintBridge"],
            capture_output=True,
            text=True,
            creationflags=0x08000000,
            timeout=3,
        )
        out = (res.stdout or "").lower()
        return res.returncode == 0 and "kiranaprintbridge" in out and "allow" in out
    except Exception:
        return False


def add_firewall_rule(port: int) -> tuple[bool, str]:
    try:
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", "name=KiranaPrintBridge"],
            capture_output=True,
            text=True,
            creationflags=0x08000000,
        )
        res = subprocess.run(
            [
                "netsh",
                "advfirewall",
                "firewall",
                "add",
                "rule",
                "name=KiranaPrintBridge",
                "dir=in",
                "action=allow",
                "protocol=TCP",
                f"localport={port}",
                "profile=any",
            ],
            capture_output=True,
            text=True,
            creationflags=0x08000000,
        )
        if getattr(sys, "frozen", False):
            subprocess.run(
                ["netsh", "advfirewall", "firewall", "delete", "rule", "name=KiranaPrintBridgeExe"],
                capture_output=True,
                text=True,
                creationflags=0x08000000,
            )
            subprocess.run(
                [
                    "netsh",
                    "advfirewall",
                    "firewall",
                    "add",
                    "rule",
                    "name=KiranaPrintBridgeExe",
                    "dir=in",
                    "action=allow",
                    f"program={sys.executable}",
                    "profile=any",
                ],
                capture_output=True,
                text=True,
                creationflags=0x08000000,
            )
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", "name=KiranaPrintBridgeUDP"],
            capture_output=True,
            text=True,
            creationflags=0x08000000,
        )
        subprocess.run(
            [
                "netsh",
                "advfirewall",
                "firewall",
                "add",
                "rule",
                "name=KiranaPrintBridgeUDP",
                "dir=in",
                "action=allow",
                "protocol=UDP",
                f"localport={DISCOVERY_PORT}",
                "profile=any",
            ],
            capture_output=True,
            text=True,
            creationflags=0x08000000,
        )
        if res.returncode == 0:
            return True, f"Windows Firewall opened on Port {port} (Private + Public)."
        msg = (res.stderr or res.stdout or "").strip()
        return False, msg or "Admin rights needed for firewall rule."
    except Exception as e:
        return False, str(e)


class BridgeState:
    def __init__(self, config: dict, log_callback):
        self.config = config
        self.log_callback = log_callback
        self.lock = threading.Lock()


def make_handler(state: BridgeState):
    class PrintBridgeHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return  # Suppress stdout HTTP spam in noconsole mode

        def _send_json(self, code: int, payload: dict):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "*")
            self.end_headers()

        def do_GET(self):
            if self.path == "/ping" or self.path == "/":
                with state.lock:
                    bill_p = state.config.get("bill_printer", "")
                    bar_p = state.config.get("barcode_printer", "")
                    port = int(state.config.get("port", DEFAULT_PORT))
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "app": APP_NAME,
                        "ip": get_local_ip(),
                        "ips": get_all_local_ips(),
                        "hostname": socket.gethostname(),
                        "port": port,
                        "billPrinter": bill_p,
                        "barcodePrinter": bar_p,
                        "printers": get_windows_printers(),
                    },
                )
            else:
                self._send_json(404, {"ok": False, "error": "Not found"})

        def _read_body_bytes(self) -> bytes:
            te = (self.headers.get("Transfer-Encoding") or "").lower()
            if "chunked" in te:
                chunks = []
                while True:
                    size_line = self.rfile.readline()
                    if not size_line:
                        break
                    size_str = size_line.strip().split(b";", 1)[0]
                    if not size_str:
                        continue
                    chunk_len = int(size_str, 16)
                    if chunk_len == 0:
                        # Consume trailing CRLF after final 0-length chunk
                        while True:
                            trail = self.rfile.readline()
                            if not trail or trail in (b"\r\n", b"\n"):
                                break
                        break
                    chunks.append(self.rfile.read(chunk_len))
                    self.rfile.read(2)  # Consume CRLF after chunk payload
                return b"".join(chunks)

            length = int(self.headers.get("Content-Length") or "0")
            if length > 0:
                return self.rfile.read(length)
            return b""

        def do_POST(self):
            if self.path != "/print-raw":
                self._send_json(404, {"ok": False, "error": "Unknown endpoint"})
                return

            try:
                raw_body = self._read_body_bytes()
                if not raw_body:
                    self._send_json(400, {"ok": False, "error": "Empty request body received by PC Bridge."})
                    return
                data = json.loads(raw_body.decode("utf-8"))
                role = (data.get("role") or "bill").strip().lower()
                b64 = data.get("data_base64") or ""
                fallback_text = data.get("fallback_text") or ""
                raw_bytes = base64.b64decode(b64) if b64 else b""

                with state.lock:
                    if role == "barcode":
                        printer_name = state.config.get("barcode_printer", "")
                        mode = state.config.get("barcode_mode", "AUTO")
                    else:
                        printer_name = state.config.get("bill_printer", "")
                        mode = state.config.get("bill_mode", "AUTO")

                if not printer_name:
                    # Fallback to Windows default printer if none explicitly picked
                    printers = get_windows_printers()
                    if printers:
                        printer_name = printers[0]

                used_mode = dispatch_print_job(printer_name, raw_bytes, fallback_text, mode)
                label = "Barcode" if role == "barcode" else "Bill"
                state.log_callback(f"OK [{label}] -> {printer_name} ({used_mode}, {len(raw_bytes)} bytes)")
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "printer": printer_name,
                        "mode": used_mode,
                        "message": f"{label} printed on PC printer: {printer_name}",
                    },
                )
            except Exception as e:
                err_msg = str(e)
                state.log_callback(f"ERROR: {err_msg}")
                self._send_json(500, {"ok": False, "error": err_msg})

    return PrintBridgeHandler


class KiranaBridgeApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Kirana POS - Computer Print Bridge (USB / Bluetooth Dongle)")
        self.root.geometry("820x620")
        self.root.minsize(760, 560)
        self.root.configure(bg="#F4F6F8")

        try:
            ico_path = get_resource_path("kirana_bridge.ico")
            if os.path.exists(ico_path):
                self.root.iconbitmap(default=ico_path)
            png_path = get_resource_path("kirana_bridge.png")
            if os.path.exists(png_path):
                self._win_icon_photo = ImageTk.PhotoImage(Image.open(png_path).resize((64, 64), Image.Resampling.LANCZOS))
                self.root.iconphoto(True, self._win_icon_photo)
        except Exception:
            pass

        self.config = load_config()
        self.state = BridgeState(self.config, self.append_log_threadsafe)
        self.server: ThreadingHTTPServer | None = None
        self.tray_icon = None
        self.qr_photo = None
        self._last_ip_sig = ""

        self.printers = get_windows_printers()
        if not self.config.get("bill_printer") and self.printers:
            self.config["bill_printer"] = self.printers[0]
        if not self.config.get("barcode_printer") and self.printers:
            self.config["barcode_printer"] = self.printers[0]
        save_config(self.config)

        self._build_ui()
        self._start_server()
        self._update_qr_and_ip(force=True)
        self.root.after(3000, self._auto_refresh_ip)

        # Silently try adding firewall rule (succeeds if elevated, harmless otherwise) and update badge
        threading.Thread(target=self._init_firewall_check, daemon=True).start()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        # Header Bar
        hdr = tk.Frame(self.root, bg="#00796B", height=64)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        tk.Label(
            hdr,
            text="Kirana POS — Computer Print Bridge",
            font=("Segoe UI", 16, "bold"),
            fg="white",
            bg="#00796B",
        ).pack(side="left", padx=18, pady=14)

        self.status_badge = tk.Label(
            hdr,
            text="STARTING...",
            font=("Segoe UI", 10, "bold"),
            fg="#004D40",
            bg="#B2DFDB",
            padx=10,
            pady=4,
        )
        self.status_badge.pack(side="right", padx=18)

        # Main Two-Column Body
        body = tk.Frame(self.root, bg="#F4F6F8")
        body.pack(fill="both", expand=True, padx=16, pady=12)

        left = tk.Frame(body, bg="#F4F6F8")
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))

        right = tk.Frame(body, bg="white", bd=1, relief="solid", width=275)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        # --- LEFT: Printer Selection ---
        card1 = tk.LabelFrame(
            left,
            text=" 1. Select Computer Printers (USB / Bluetooth Dongle) ",
            font=("Segoe UI", 10, "bold"),
            bg="white",
            fg="#004D40",
            padx=12,
            pady=10,
        )
        card1.pack(fill="x", pady=(0, 10))

        # Bill Printer
        tk.Label(card1, text="Thermal Bill Printer (Receipt):", font=("Segoe UI", 9, "bold"), bg="white").grid(row=0, column=0, sticky="w")
        self.bill_var = tk.StringVar(value=self.config.get("bill_printer", ""))
        self.bill_combo = ttk.Combobox(card1, textvariable=self.bill_var, values=self.printers, state="readonly", width=34)
        self.bill_combo.grid(row=1, column=0, sticky="ew", pady=(2, 6))
        self.bill_combo.bind("<<ComboboxSelected>>", lambda e: self._save_printer_choices())

        self.bill_mode_var = tk.StringVar(value=self.config.get("bill_mode", "AUTO"))
        ttk.Combobox(
            card1,
            textvariable=self.bill_mode_var,
            values=["AUTO", "RAW", "GDI"],
            state="readonly",
            width=8,
        ).grid(row=1, column=1, padx=(6, 6), pady=(2, 6))

        tk.Button(
            card1,
            text="Test Bill",
            bg="#00796B",
            fg="white",
            relief="flat",
            padx=10,
            command=self._test_bill_print,
        ).grid(row=1, column=2, pady=(2, 6))

        # Barcode Printer
        tk.Label(card1, text="Barcode Sticker Printer (Label):", font=("Segoe UI", 9, "bold"), bg="white").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.bar_var = tk.StringVar(value=self.config.get("barcode_printer", ""))
        self.bar_combo = ttk.Combobox(card1, textvariable=self.bar_var, values=self.printers, state="readonly", width=34)
        self.bar_combo.grid(row=3, column=0, sticky="ew", pady=(2, 6))
        self.bar_combo.bind("<<ComboboxSelected>>", lambda e: self._save_printer_choices())

        self.bar_mode_var = tk.StringVar(value=self.config.get("barcode_mode", "AUTO"))
        ttk.Combobox(
            card1,
            textvariable=self.bar_mode_var,
            values=["AUTO", "RAW", "GDI"],
            state="readonly",
            width=8,
        ).grid(row=3, column=1, padx=(6, 6), pady=(2, 6))

        tk.Button(
            card1,
            text="Test Label",
            bg="#3949AB",
            fg="white",
            relief="flat",
            padx=10,
            command=self._test_barcode_print,
        ).grid(row=3, column=2, pady=(2, 6))

        card1.columnconfigure(0, weight=1)

        btn_row = tk.Frame(card1, bg="white")
        btn_row.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        tk.Button(
            btn_row,
            text="Refresh Printers",
            command=self._refresh_printers,
            bg="#E0F2F1",
            fg="#004D40",
            relief="flat",
            padx=10,
            pady=4,
        ).pack(side="left")

        self.fw_btn = tk.Button(
            btn_row,
            text="Allow Windows Firewall (Port 9191)",
            command=self._fix_firewall_clicked,
            bg="#FFF8E1",
            fg="#E65100",
            relief="flat",
            padx=10,
            pady=4,
        )
        self.fw_btn.pack(side="right")

        # --- LEFT: Windows Startup & Connection Guide ---
        card2 = tk.LabelFrame(
            left,
            text=" 2. Settings & Status ",
            font=("Segoe UI", 10, "bold"),
            bg="white",
            fg="#004D40",
            padx=12,
            pady=8,
        )
        card2.pack(fill="x", pady=(0, 10))

        self.autostart_var = tk.BooleanVar(value=is_autostart_enabled())
        tk.Checkbutton(
            card2,
            text="Start automatically when Windows turns ON (Recommended)",
            variable=self.autostart_var,
            command=self._toggle_autostart,
            bg="white",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")

        tk.Label(
            card2,
            text="Phone aur Computer ek hi Wi-Fi (ya Phone Hotspot) par hone chahiye. Internet na ho tab bhi chalega.",
            bg="white",
            fg="#455A64",
            font=("Segoe UI", 9),
            wraplength=470,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))

        # --- LEFT: Live Print Log ---
        log_frame = tk.LabelFrame(
            left,
            text=" Live Print Activity Log ",
            font=("Segoe UI", 10, "bold"),
            bg="white",
            fg="#004D40",
            padx=10,
            pady=8,
        )
        log_frame.pack(fill="both", expand=True)

        self.log_text = tk.Text(
            log_frame,
            height=9,
            font=("Consolas", 9),
            bg="#FAFAFA",
            state="disabled",
            wrap="word",
        )
        self.log_text.pack(fill="both", expand=True)

        # --- RIGHT: QR Code & IP Panel ---
        tk.Label(
            right,
            text="Connect Mobile App",
            font=("Segoe UI", 12, "bold"),
            bg="white",
            fg="#00796B",
        ).pack(pady=(16, 4))

        tk.Label(
            right,
            text="Mobile me: Settings / POS >\nComputer Printer > Scan QR",
            font=("Segoe UI", 9),
            bg="white",
            fg="#546E7A",
            justify="center",
        ).pack(pady=(0, 10))

        self.qr_label = tk.Label(right, bg="white")
        self.qr_label.pack(pady=4)

        self.ip_label = tk.Label(
            right,
            text="IP: ...",
            font=("Consolas", 13, "bold"),
            bg="#E0F2F1",
            fg="#004D40",
            padx=10,
            pady=6,
        )
        self.ip_label.pack(pady=(10, 4), fill="x", padx=16)

        self.all_ips_label = tk.Label(
            right,
            text="",
            font=("Consolas", 8),
            bg="white",
            fg="#607D8B",
            wraplength=245,
            justify="center",
        )
        self.all_ips_label.pack(pady=(2, 8))

        tk.Button(
            right,
            text="Refresh IP / QR",
            command=lambda: self._update_qr_and_ip(force=True),
            bg="#ECEFF1",
            relief="flat",
            padx=10,
            pady=4,
        ).pack(pady=(2, 10))

    def append_log_threadsafe(self, msg: str):
        self.root.after(0, lambda: self._append_log(msg))

    def _append_log(self, msg: str):
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{ts}] {msg}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _save_printer_choices(self):
        with self.state.lock:
            self.config["bill_printer"] = self.bill_var.get()
            self.config["barcode_printer"] = self.bar_var.get()
            self.config["bill_mode"] = self.bill_mode_var.get()
            self.config["barcode_mode"] = self.bar_mode_var.get()
            save_config(self.config)
        self._append_log(
            f"Saved Printers -> Bill: '{self.config['bill_printer']}' | Barcode: '{self.config['barcode_printer']}'"
        )

    def _refresh_printers(self):
        self.printers = get_windows_printers()
        self.bill_combo["values"] = self.printers
        self.bar_combo["values"] = self.printers
        self._append_log(f"Found {len(self.printers)} Windows printers.")

    def _auto_refresh_ip(self):
        try:
            self._update_qr_and_ip(force=False)
        except Exception:
            pass
        try:
            self.root.after(3000, self._auto_refresh_ip)
        except Exception:
            pass

    def _update_qr_and_ip(self, force: bool = True):
        ips = get_all_local_ips()
        ip = ips[0] if ips else get_local_ip()
        port = int(self.config.get("port", DEFAULT_PORT))
        sig = f"{','.join(ips)}:{port}"
        if not force and sig == self._last_ip_sig:
            return
        changed = bool(self._last_ip_sig and sig != self._last_ip_sig)
        self._last_ip_sig = sig

        # Encode all active LAN/Hotspot IPs so mobile tries all of them automatically
        host_part = ",".join(ips[:4]) if ips else ip
        payload = f"KIRANA_PC:{host_part}:{port}"
        qr = qrcode.QRCode(border=2, box_size=6)
        qr.add_data(payload)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        img = img.resize((205, 205), Image.Resampling.NEAREST)
        self.qr_photo = ImageTk.PhotoImage(img)
        self.qr_label.configure(image=self.qr_photo)
        self.ip_label.configure(text=f"{ip}:{port}")
        all_ips = ", ".join(ips)
        self.all_ips_label.configure(text=f"IPs: {all_ips}")
        if changed:
            self._append_log(f"Network IP updated automatically -> {ip}:{port} (All: {all_ips})")

    def _start_udp_discovery_responder(self, http_port: int):
        def _worker():
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.bind(("0.0.0.0", DISCOVERY_PORT))
                while True:
                    try:
                        data, addr = sock.recvfrom(1024)
                        if b"KIRANA_DISCOVER" in (data or b""):
                            reply = json.dumps({
                                "ok": True,
                                "app": APP_NAME,
                                "ip": get_local_ip(),
                                "ips": get_all_local_ips(),
                                "port": http_port,
                            }).encode("utf-8")
                            sock.sendto(reply, addr)
                    except Exception:
                        pass
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _start_server(self):
        port = int(self.config.get("port", DEFAULT_PORT))
        self._start_udp_discovery_responder(port)
        try:
            handler_cls = make_handler(self.state)
            self.server = ThreadingHTTPServer(("0.0.0.0", port), handler_cls)
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
            self.status_badge.configure(text=f"ONLINE • PORT {port}", bg="#C8E6C9", fg="#1B5E20")
            self._append_log(f"Print Bridge started on port {port} (Auto-Discovery UDP {DISCOVERY_PORT}). Ready for Mobile POS!")
        except OSError as e:
            self.status_badge.configure(text="PORT BUSY / ERROR", bg="#FFCDD2", fg="#B71C1C")
            self._append_log(f"Could not start on port {port}: {e}")
            messagebox.showerror(
                APP_NAME,
                f"Port {port} busy hai (shayad Kirana Print Bridge pehle se chalu hai).\n\nError: {e}",
            )

    def _test_bill_print(self):
        self._save_printer_choices()
        p = self.bill_var.get()
        mode = self.bill_mode_var.get()
        if not p:
            messagebox.showwarning(APP_NAME, "Pehle Bill Printer select karein.")
            return
        # Sample ESC/POS test slip
        escpos = (
            b"\x1b\x40\x1b\x61\x01\x1b\x45\x01"
            b"KIRANA STORE POS\n"
            b"\x1b\x45\x00"
            b"PC PRINT BRIDGE TEST\n"
            b"--------------------------------\n"
            b"\x1b\x61\x00"
            + f"Printer: {p[:22]}\n".encode("ascii", "replace")
            + b"Status : CONNECTED OK\n"
            b"--------------------------------\n"
            b"\x1b\x61\x01Thank you!\n\x1b\x64\x04\x1d\x56\x42\x00"
        )
        fallback = (
            "KIRANA STORE POS\n"
            "PC PRINT BRIDGE TEST\n"
            "--------------------------------\n"
            f"Printer: {p}\n"
            "Status : CONNECTED OK\n"
            "--------------------------------\n"
        )
        try:
            used = dispatch_print_job(p, escpos, fallback, mode)
            self._append_log(f"Test Bill printed on '{p}' ({used}).")
            messagebox.showinfo(APP_NAME, f"Test Bill '{p}' par bhej diya gaya! ({used})")
        except Exception as e:
            self._append_log(f"Test Bill ERROR: {e}")
            messagebox.showerror(APP_NAME, f"Print nahi hua:\n{e}")

    def _test_barcode_print(self):
        self._save_printer_choices()
        p = self.bar_var.get()
        mode = self.bar_mode_var.get()
        if not p:
            messagebox.showwarning(APP_NAME, "Pehle Barcode Printer select karein.")
            return
        tspl = (
            "SIZE 50 mm,30 mm\r\n"
            "GAP 2 mm,0 mm\r\n"
            "SPEED 4\r\n"
            "DENSITY 8\r\n"
            "DIRECTION 1\r\n"
            "REFERENCE 0,0\r\n"
            "CLS\r\n"
            'TEXT 20,12,"2",0,1,1,"KIRANA STORE"\r\n'
            'TEXT 20,38,"2",0,1,1,"PC Bridge Test Label"\r\n'
            'BARCODE 24,68,"128",68,1,0,2,2,"8901234567890"\r\n'
            'TEXT 20,178,"2",0,1,1,"MRP:50  SKS:Rs.45.00"\r\n'
            "PRINT 1,1\r\n"
        ).encode("ascii", "replace")
        fallback = f"KIRANA STORE\nPC Bridge Test Label\n8901234567890\nMRP: 50  SKS: Rs.45.00\n"
        try:
            used = dispatch_print_job(p, tspl, fallback, mode)
            self._append_log(f"Test Barcode printed on '{p}' ({used}).")
            messagebox.showinfo(APP_NAME, f"Test Barcode '{p}' par bhej diya gaya! ({used})")
        except Exception as e:
            self._append_log(f"Test Barcode ERROR: {e}")
            messagebox.showerror(APP_NAME, f"Barcode print nahi hua:\n{e}")

    def _toggle_autostart(self):
        enabled = self.autostart_var.get()
        try:
            set_autostart(enabled)
            self._append_log(f"Windows Auto-Start {'ENABLED' if enabled else 'DISABLED'}.")
        except Exception as e:
            self.autostart_var.set(not enabled)
            messagebox.showerror(APP_NAME, f"Auto-start update failed:\n{e}")

    def _init_firewall_check(self):
        port = int(self.config.get("port", DEFAULT_PORT))
        ok, _ = add_firewall_rule(port)
        if not ok:
            ok = has_firewall_rule()
        self.root.after(0, lambda: self._set_firewall_btn_state(ok))

    def _set_firewall_btn_state(self, allowed: bool):
        port = int(self.config.get("port", DEFAULT_PORT))
        if allowed:
            self.fw_btn.configure(
                text=f"Firewall Allowed (Port {port})",
                bg="#E8F5E9",
                fg="#1B5E20",
            )
        else:
            self.fw_btn.configure(
                text=f"Allow Windows Firewall (Port {port})",
                bg="#FFE0B2",
                fg="#BF360C",
            )

    def _fix_firewall_clicked(self):
        port = int(self.config.get("port", DEFAULT_PORT))
        ok, msg = add_firewall_rule(port)
        if ok:
            self._set_firewall_btn_state(True)
            self._append_log(msg)
            messagebox.showinfo(APP_NAME, f"Firewall Ready!\n{msg}")
        else:
            # Prompt UAC elevation via PowerShell to add inbound rule for ALL profiles + EXE
            try:
                exe_rule = ""
                if getattr(sys, "frozen", False):
                    exe_escaped = sys.executable.replace('"', '`"')
                    exe_rule = (
                        f'; netsh advfirewall firewall delete rule name="KiranaPrintBridgeExe"; '
                        f'netsh advfirewall firewall add rule name="KiranaPrintBridgeExe" dir=in action=allow program="{exe_escaped}" profile=any'
                    )
                ps_cmd = (
                    f'netsh advfirewall firewall delete rule name="KiranaPrintBridge"; '
                    f'netsh advfirewall firewall add rule name="KiranaPrintBridge" dir=in action=allow protocol=TCP localport={port} profile=any{exe_rule}'
                )
                ctypes.windll.shell32.ShellExecuteW(
                    None,
                    "runas",
                    "powershell.exe",
                    f'-NoProfile -WindowStyle Hidden -Command "{ps_cmd}"',
                    None,
                    0,
                )
                self._append_log(f"Requested Windows Firewall rule for port {port} (Private + Public).")
                self.root.after(2200, lambda: self._set_firewall_btn_state(has_firewall_rule()))
            except Exception as ex:
                messagebox.showerror(APP_NAME, f"Firewall error: {msg}\n{ex}")

    def _create_tray_image(self):
        try:
            png_path = get_resource_path("kirana_bridge.png")
            if os.path.exists(png_path):
                return Image.open(png_path).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
        except Exception:
            pass
        img = Image.new("RGB", (64, 64), "#00796B")
        draw = ImageDraw.Draw(img)
        draw.rectangle([14, 22, 50, 44], fill="white")
        draw.rectangle([20, 12, 44, 22], fill="#B2DFDB")
        draw.rectangle([20, 36, 44, 52], fill="#E0F2F1")
        return img

    def _on_close(self):
        if HAS_TRAY:
            self.root.withdraw()
            if self.tray_icon is None:
                menu = pystray.Menu(
                    pystray.MenuItem("Open Kirana Print Bridge", lambda icon, item: self.root.after(0, self.root.deiconify), default=True),
                    pystray.MenuItem("Exit", lambda icon, item: self.root.after(0, self._quit_completely)),
                )
                self.tray_icon = pystray.Icon("KiranaPrintBridge", self._create_tray_image(), APP_NAME, menu)
                threading.Thread(target=self.tray_icon.run, daemon=True).start()
        else:
            self._quit_completely()

    def _quit_completely(self):
        try:
            if self.tray_icon:
                self.tray_icon.stop()
        except Exception:
            pass
        try:
            if self.server:
                self.server.shutdown()
        except Exception:
            pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = KiranaBridgeApp(root)
    root.mainloop()

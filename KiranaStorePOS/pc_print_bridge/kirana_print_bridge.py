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
import time
import tkinter as tk
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tkinter import messagebox, ttk

import qrcode
from PIL import Image, ImageDraw, ImageTk
import win32con
import win32gui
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
BRIDGE_VERSION = "1.4.20"
UPDATE_JSON_URL = "https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/KiranaStorePOS/version.json"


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
        "label_width_mm": 50.0,
        "label_height_mm": 25.0,
        "label_gap_mm": 3.0,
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


def stop_previous_bridge_instances() -> int:
    """Terminates older tray/autostart KiranaPrintBridge instances so only one owns ports 9191/9192."""
    killed = 0
    if getattr(sys, "frozen", False):
        try:
            my_pid = os.getpid()
            parent_pid = os.getppid()
            res = subprocess.run(
                [
                    "taskkill",
                    "/F",
                    "/FI",
                    f"PID ne {my_pid}",
                    "/FI",
                    f"PID ne {parent_pid}",
                    "/IM",
                    "KiranaPrintBridge.exe",
                ],
                capture_output=True,
                text=True,
                creationflags=0x08000000,
                timeout=4,
            )
            out = (res.stdout or "") + (res.stderr or "")
            if "SUCCESS" in out.upper():
                killed = 1
                time.sleep(0.4)
        except Exception:
            pass
    return killed


class ExclusiveThreadingHTTPServer(ThreadingHTTPServer):
    """Prevents two bridge processes from silently double-binding port 9191 on Windows."""

    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        exclusive_opt = getattr(socket, "SO_EXCLUSIVEADDRUSE", -5)
        try:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
        except Exception:
            pass
        try:
            self.socket.setsockopt(socket.SOL_SOCKET, exclusive_opt, 1)
        except Exception:
            pass
        super().server_bind()


_VIRTUAL_PRINTER_KW = (
    "microsoft print to pdf",
    "microsoft xps",
    "onenote",
    "fax",
    "anydesk",
    "adobe pdf",
    "foxit",
    "nitro",
    "cute",
)
_BARCODE_PRINTER_KW = (
    "tsc",
    "te244",
    "te210",
    "ttp-",
    "barcode",
    "label",
    "sticker",
    "zebra",
    "godex",
    "sato",
    "tvs lp",
    "xprinter",
    "sn-bc",
    "snbc",
    "rongta rp",
    "bp-",
)


def smart_pick_barcode_printer(printers: list[str], bill_printer: str = "") -> str:
    if not printers:
        return ""
    for p in printers:
        pl = p.lower()
        if any(k in pl for k in _BARCODE_PRINTER_KW):
            return p
    non_virtual = [p for p in printers if not any(v in p.lower() for v in _VIRTUAL_PRINTER_KW)]
    for p in non_virtual:
        if p != bill_printer:
            return p
    return non_virtual[0] if non_virtual else printers[0]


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


_CODE128B_PATTERNS = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
    "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
    "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
    "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
    "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
    "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
    "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
    "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
    "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
    "114311", "411113", "411311", "113141", "114131", "311141", "411131", "211412",
    "211214", "211232", "2331112",
]


def _encode_code128b_modules(data: str) -> list[int]:
    """Encodes ASCII text into optimal Code 128 (Auto B/C switching) module widths."""
    clean = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in (data or "000000"))
    if not clean:
        clean = "000000"

    def _digit_run(pos: int) -> int:
        cnt = 0
        while pos + cnt < len(clean) and clean[pos + cnt].isdigit():
            cnt += 1
        return cnt

    codes = []
    i = 0
    in_c = False
    if _digit_run(0) >= 4 or (len(clean) >= 2 and len(clean) == _digit_run(0) and len(clean) % 2 == 0):
        codes.append(105)  # Start Code C
        in_c = True
    else:
        codes.append(104)  # Start Code B

    while i < len(clean):
        if in_c:
            if _digit_run(i) >= 2:
                codes.append(int(clean[i : i + 2]))
                i += 2
            else:
                codes.append(100)  # Switch to Code B
                in_c = False
        else:
            run = _digit_run(i)
            # Switch to Code C if >= 4 consecutive digits (or >= 4 digits reach end cleanly in pairs)
            if run >= 4:
                if run % 2 == 1 and i + run == len(clean):
                    # Emit first single digit in B so remaining even digits use C cleanly
                    codes.append(ord(clean[i]) - 32)
                    i += 1
                codes.append(99)  # Switch to Code C
                in_c = True
            else:
                codes.append(ord(clean[i]) - 32)
                i += 1

    checksum = codes[0]
    for pos, val in enumerate(codes[1:], start=1):
        checksum += pos * val
    codes.append(checksum % 103)
    codes.append(106)  # Stop
    modules = []
    for c in codes:
        for d in _CODE128B_PATTERNS[c]:
            modules.append(int(d))
    return modules


def _load_gdi_font(size: int, bold: bool = False, style: str = "MODERN"):
    from PIL import ImageFont
    st = (style or "MODERN").upper()
    if st == "CLASSIC":
        candidates = (
            ["georgiab.ttf", "cambriab.ttf", "arialbd.ttf"]
            if bold
            else ["georgia.ttf", "cambria.ttc", "arial.ttf"]
        )
    elif st == "STYLISH":
        candidates = (
            ["trebucbd.ttf", "verdanab.ttf", "tahomabd.ttf", "segoeuib.ttf"]
            if bold
            else ["trebuc.ttf", "verdana.ttf", "tahoma.ttf", "segoeui.ttf"]
        )
    else:  # MODERN (Default crisp geometric Segoe UI / Calibri)
        candidates = (
            ["segoeuib.ttf", "calibrib.ttf", "arialbd.ttf"]
            if bold
            else ["segoeui.ttf", "calibri.ttf", "arial.ttf"]
        )
    win_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in candidates:
        p = os.path.join(win_fonts, name)
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _safe_float(val, default: float, lo: float, hi: float) -> float:
    try:
        v = float(val)
        return max(lo, min(hi, v))
    except Exception:
        return default


def _fmt_mm(v: float) -> str:
    return str(int(round(v))) if abs(v - round(v)) < 0.05 else f"{v:.1f}"


def build_tspl_for_label(label_info: dict) -> bytes:
    """Builds tight 203-DPI responsive TSPL commands with larger text, compact barcode & hardware SHIFT."""
    w_mm = _safe_float(label_info.get("width_mm"), 50.0, 20.0, 120.0)
    h_mm = _safe_float(label_info.get("height_mm"), 25.0, 12.0, 120.0)
    g_mm = _safe_float(label_info.get("gap_mm"), 3.0, 0.0, 10.0)
    ox_mm = _safe_float(label_info.get("offset_x_mm"), 0.0, -10.0, 10.0)
    oy_mm = _safe_float(label_info.get("offset_y_mm"), 0.0, -10.0, 10.0)
    copies = max(1, min(200, int(label_info.get("copies") or 1)))

    store = (label_info.get("store") or "KIRANA STORE").strip().upper().replace('"', "'")
    name = (label_info.get("name") or "Product").strip().replace('"', "'")
    barcode_val = (label_info.get("barcode") or "000000").strip().replace('"', "'") or "000000"
    mrp_text = (label_info.get("mrp_text") or "").strip().replace('"', "'")
    sks_text = (label_info.get("sks_text") or "").strip().replace('"', "'")
    full_price = f"{mrp_text}  {sks_text}".strip()

    dots_w = int(round(w_mm * 8.0))
    dots_h = int(round(h_mm * 8.0))
    shift_x = max(-80, min(80, int(round(ox_mm * 8.0))))
    shift_y_dots = max(-80, min(80, int(round(oy_mm * 8.0))))
    pad_x = max(10, min(24, int(round(dots_w * 0.035))))
    avail_w = max(80, dots_w - pad_x * 2)
    pad_top = max(10, min(20, int(round(dots_h * 0.06))))

    def clamp_x(v: int) -> int:
        return max(2, min(dots_w - 12, v + shift_x))

    def fit_line(txt: str, prefer_large: bool):
        font, cw, ch = "1", 8, 12
        if dots_h >= 280 and dots_w >= 480 and prefer_large:
            if len(txt) * 16 <= avail_w:
                font, cw, ch = "3", 16, 24
            elif len(txt) * 12 <= avail_w:
                font, cw, ch = "2", 12, 20
        elif prefer_large and dots_h >= 150:
            if len(txt) * 12 <= avail_w:
                font, cw, ch = "2", 12, 20
        max_c = max(8, min(64, avail_w // cw))
        if len(txt) > max_c:
            txt = txt[: max_c - 2] + ".."
        x = clamp_x(max(pad_x, min(dots_w - pad_x, (dots_w - len(txt) * cw) // 2)))
        return font, cw, ch, txt, x

    s_font, _, s_ch, s_txt, s_x = fit_line(store, True)
    store_y = pad_top

    n_font, _, n_ch, n_txt, n_x = fit_line(name, True)
    name_y = store_y + s_ch + 4

    bar_y = name_y + n_ch + 8
    bar_h = max(22, min(58, int(round(dots_h * 0.17))))
    hri_h = 18 if dots_h >= 170 else 14

    p_font, _, p_ch, p_txt, p_x = fit_line(full_price, True)
    price_y = min(dots_h - p_ch - 3, bar_y + bar_h + hri_h + 8)

    if barcode_val.isdigit():
        est_mods = 11 * ((len(barcode_val) + 1) // 2) + 46
    else:
        est_mods = 11 * len(barcode_val) + 35
    narrow = 1
    if est_mods * 3 <= avail_w * 0.80 and dots_w >= 580:
        narrow = 3
    elif est_mods * 2 <= avail_w * 0.88:
        narrow = 2
    bar_x = clamp_x(max(pad_x, min(max(pad_x, dots_w - pad_x - 40), (dots_w - est_mods * narrow) // 2)))
    safe_h_mm = round(max(16.0, h_mm - 1.0), 1) if h_mm >= 22.0 else h_mm

    tspl = (
        f"SIZE {_fmt_mm(w_mm)} mm,{_fmt_mm(safe_h_mm)} mm\r\n"
        f"GAP {_fmt_mm(g_mm)} mm,0 mm\r\n"
        "SPEED 3\r\n"
        "DENSITY 12\r\n"
        "DIRECTION 1\r\n"
        "REFERENCE 0,0\r\n"
        "SET CUTTER OFF\r\n"
        "SET PEEL OFF\r\n"
        "SET TEAR ON\r\n"
        "OFFSET 0 mm\r\n"
        f"SHIFT {shift_y_dots}\r\n"
        "CLS\r\n"
        f'TEXT {s_x},{store_y},"{s_font}",0,1,1,"{s_txt}"\r\n'
        f'TEXT {n_x},{name_y},"{n_font}",0,1,1,"{n_txt}"\r\n'
        f'BARCODE {bar_x},{bar_y},"128",{bar_h},1,0,{narrow},{narrow},"{barcode_val}"\r\n'
        f'TEXT {p_x},{price_y},"{p_font}",0,1,1,"{p_txt}"\r\n'
        f"PRINT {copies},1\r\n"
    )
    return tspl.encode("ascii", "replace")


def render_barcode_label_image(
    label_info: dict,
    width_px: int = 400,
    height_px: int = 200,
    crop_to_content: bool = False,
) -> Image.Image:
    """Renders tight, crisp ~14mm-safe monochrome barcode sticker with bold fonts so even uncalibrated sensors never cross gaps."""
    w = max(160, int(width_px))
    h = max(96, int(height_px))
    w_mm = _safe_float(label_info.get("width_mm"), 50.0, 20.0, 120.0)
    h_mm = _safe_float(label_info.get("height_mm"), 25.0, 12.0, 120.0)
    ox_mm = _safe_float(label_info.get("offset_x_mm"), 0.0, -10.0, 10.0)
    font_style = (label_info.get("font_style") or "MODERN").strip().upper()
    shift_x = int(round((ox_mm / w_mm) * w))

    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    try:
        draw.fontmode = "1"
    except Exception:
        pass

    store = (label_info.get("store") or "KIRANA STORE").strip().upper()
    name = (label_info.get("name") or "Product").strip()
    barcode_val = (label_info.get("barcode") or "").strip()
    mrp_text = (label_info.get("mrp_text") or "").strip()
    sks_text = (label_info.get("sks_text") or "").strip()

    mm1 = max(6, int(round(h / max(12.0, h_mm))))  # 8 px per 1mm at 203 DPI (50x25 -> 8)
    pad_x = max(8, int(w * 0.03))
    avail_w = max(60, w - pad_x * 2)
    # In TSPL BITMAP (cropped + SET TEAR ON), ~1.5mm tear margin + 1.5mm pad = ~3mm top start; GDI gets full 3mm pad
    pad_top = max(10, int(round((1.5 if crop_to_content else 3.0) * mm1)))
    cx = (w // 2) + shift_x

    def _fit_font_and_text(txt: str, start_sz: int, min_sz: int, bold: bool = True):
        for sz in range(start_sz, min_sz - 1, -1):
            f = _load_gdi_font(sz, bold=bold, style=font_style)
            bbox = draw.textbbox((0, 0), txt, font=f)
            if (bbox[2] - bbox[0]) <= avail_w:
                return f, txt, bbox
        f = _load_gdi_font(min_sz, bold=bold, style=font_style)
        cur = txt
        while len(cur) > 6:
            bbox = draw.textbbox((0, 0), cur + "..", font=f)
            if (bbox[2] - bbox[0]) <= avail_w:
                cur = cur + ".."
                break
            cur = cur[:-1]
        bbox = draw.textbbox((0, 0), cur, font=f)
        return f, cur, bbox

    def _draw_tight_line(cx_pos: int, top_y: int, txt: str, font, bbox) -> int:
        w_txt = bbox[2] - bbox[0]
        h_txt = max(8, bbox[3] - bbox[1])
        tx = cx_pos - (w_txt // 2) - bbox[0]
        ty = top_y - bbox[1]
        draw.text((tx, ty), txt, fill="black", font=font)
        return top_y + h_txt

    f_store, s_txt, s_bb = _fit_font_and_text(store, max(16, int(h * 0.10)), 12, bold=True)
    f_name, n_txt, n_bb = _fit_font_and_text(name, max(16, int(h * 0.10)), 12, bold=True)
    f_code, c_txt, c_bb = _fit_font_and_text(barcode_val or " ", max(12, int(h * 0.07)), 10, bold=True)
    price_line = f"{mrp_text}   {sks_text}".strip()
    f_price, p_txt, p_bb = _fit_font_and_text(price_line or " ", max(16, int(h * 0.104)), 12, bold=True)

    y = pad_top
    y = _draw_tight_line(cx, y, s_txt, f_store, s_bb)
    y += max(3, int(round(0.6 * mm1)))  # Clean gap between Store Name & Product Name
    y = _draw_tight_line(cx, y, n_txt, f_name, n_bb)

    if barcode_val:
        y += mm1  # 1mm gap before Barcode
        modules = _encode_code128b_modules(barcode_val)
        total_modules = sum(modules)
        c_h = max(8, c_bb[3] - c_bb[1])
        p_h = max(10, p_bb[3] - p_bb[1]) if price_line else 0
        code_gap = mm1  # 1mm gap between Barcode & Barcode Number
        price_gap = mm1 if price_line else 0  # 1mm gap between Barcode Number & Price
        remaining_for_bar = (h - 4) - y - code_gap - c_h - price_gap - p_h
        bar_h = max(22, min(max(34, int(h * 0.17)), remaining_for_bar))
        quiet_w = max(8, int(avail_w * 0.04))
        bars_max_w = max(72, avail_w - quiet_w * 2)
        mod_w = max(1, bars_max_w // max(1, total_modules))
        actual_bars_w = total_modules * mod_w
        x = ((w - actual_bars_w) // 2) + shift_x
        is_bar = True
        for m in modules:
            seg_w = m * mod_w
            if is_bar and seg_w > 0:
                draw.rectangle([x, y, x + seg_w - 1, y + bar_h], fill="black")
            x += seg_w
            is_bar = not is_bar
        y += bar_h + code_gap
        y = _draw_tight_line(cx, y, c_txt, f_code, c_bb)

    if price_line:
        y += mm1  # 1mm gap between Number & Price
        y = _draw_tight_line(cx, y, p_txt, f_price, p_bb)

    content_bottom = min(h, y + max(3, int(round(0.5 * mm1))))
    if crop_to_content and content_bottom < h:
        return img.crop((0, 0, w, max(48, content_bottom)))
    return img


def build_tspl_bitmap_for_label(label_info: dict) -> bytes:
    """Renders tight large-font label as cropped 1-bit TSPL BITMAP with SPEED 3 / DENSITY 12 / SHIFT alignment."""
    w_mm = _safe_float(label_info.get("width_mm"), 50.0, 20.0, 120.0)
    h_mm = _safe_float(label_info.get("height_mm"), 25.0, 12.0, 120.0)
    g_mm = _safe_float(label_info.get("gap_mm"), 3.0, 0.0, 10.0)
    oy_mm = _safe_float(label_info.get("offset_y_mm"), 0.0, -10.0, 10.0)
    copies = max(1, min(200, int(label_info.get("copies") or 1)))

    dots_w = max(160, int(round(w_mm * 8.0)))
    dots_h = max(96, int(round(h_mm * 8.0)))
    shift_y_dots = max(-80, min(80, int(round(oy_mm * 8.0))))
    width_bytes = (dots_w + 7) // 8
    padded_w = width_bytes * 8

    img = render_barcode_label_image(label_info, width_px=padded_w, height_px=dots_h, crop_to_content=True)
    bmp_h = img.height
    bw = img.convert("1", dither=Image.Dither.NONE)
    raw_bitmap = bw.tobytes()

    # Keep SIZE 1mm below nominal height (24mm for 25mm) so Gap #1 hits cleanly without RED timeout OR early 21mm wrap
    safe_h_mm = round(max(16.0, h_mm - 1.0), 1) if h_mm >= 22.0 else h_mm

    header = (
        f"SIZE {_fmt_mm(w_mm)} mm,{_fmt_mm(safe_h_mm)} mm\r\n"
        f"GAP {_fmt_mm(g_mm)} mm,0 mm\r\n"
        "SPEED 3\r\n"
        "DENSITY 12\r\n"
        "DIRECTION 1\r\n"
        "REFERENCE 0,0\r\n"
        "SET CUTTER OFF\r\n"
        "SET PEEL OFF\r\n"
        "SET TEAR ON\r\n"
        "OFFSET 0 mm\r\n"
        f"SHIFT {shift_y_dots}\r\n"
        "CLS\r\n"
        f"BITMAP 0,0,{width_bytes},{bmp_h},0,"
    ).encode("ascii")
    footer = f"\r\nPRINT {copies},1\r\n".encode("ascii")
    return header + raw_bitmap + footer


def build_tspl_calibrate_command(w_mm: float = 50.0, h_mm: float = 25.0, g_mm: float = 3.0) -> bytes:
    """Calibrates optical gap sensor on TSC/TSPL printers so printing starts flush at top of sticker #1 with zero skipped labels."""
    dots_h = max(96, int(round(_safe_float(h_mm, 25.0, 12.0, 120.0) * 8.0)))
    dots_g = max(0, int(round(_safe_float(g_mm, 3.0, 0.0, 10.0) * 8.0)))
    cmd = (
        f"SIZE {_fmt_mm(w_mm)} mm,{_fmt_mm(h_mm)} mm\r\n"
        f"GAP {_fmt_mm(g_mm)} mm,0 mm\r\n"
        "SET CUTTER OFF\r\n"
        "SET PEEL OFF\r\n"
        "SET TEAR ON\r\n"
        "OFFSET 0 mm\r\n"
        "SHIFT 0\r\n"
        f"GAPDETECT {dots_h},{dots_g}\r\n"
        "HOME\r\n"
    )
    return cmd.encode("ascii")


def _parse_label_info(label_info: dict | None, fallback_text: str) -> dict | None:
    if isinstance(label_info, dict) and (label_info.get("barcode") or label_info.get("name")):
        return label_info
    lines = [ln.strip() for ln in (fallback_text or "").splitlines() if ln.strip()]
    if not lines:
        return None
    barcode_val = ""
    mrp_text = ""
    sks_text = ""
    for ln in lines:
        if ln.lower().startswith("barcode:"):
            barcode_val = ln.split(":", 1)[1].strip()
        elif "mrp:" in ln.lower() or "sks:" in ln.lower() or "sp's:" in ln.lower():
            parts = [p.strip() for p in ln.split("|")]
            for p in parts:
                if p.lower().startswith("mrp:"):
                    mrp_text = p
                elif p.lower().startswith("sks:") or p.lower().startswith("sp's:"):
                    sks_text = p
    if not barcode_val and len(lines) >= 3:
        candidate = lines[2].strip()
        if candidate and " " not in candidate:
            barcode_val = candidate
    if not barcode_val:
        return None
    return {
        "store": lines[0] if len(lines) >= 1 else "KIRANA STORE",
        "name": lines[1] if len(lines) >= 2 else "Product",
        "barcode": barcode_val,
        "mrp_text": mrp_text,
        "sks_text": sks_text,
        "copies": 1,
    }


def resolve_online_printer(printer_name: str) -> tuple[str, str]:
    """Validates printer state and recovers if Windows renamed USB queue to '(Copy N)'."""
    if not printer_name:
        raise RuntimeError("Windows me koi printer select nahi hai.")

    def _inspect(name: str):
        h = win32print.OpenPrinter(name)
        try:
            info = win32print.GetPrinter(h, 2)
            attrs = int(info.get("Attributes", 0))
            status = int(info.get("Status", 0))
            is_offline = bool(attrs & 0x00000400) or bool(status & 0x00000080)
            is_paused = bool(status & 0x00000001)
            is_error = bool(status & 0x00000002)
            return is_offline, is_paused, is_error
        finally:
            win32print.ClosePrinter(h)

    try:
        offline, paused, err = _inspect(printer_name)
    except Exception:
        offline, paused, err = True, False, False

    if not offline and not paused and not err:
        return printer_name, ""

    # Check if Windows created an online '(Copy N)' queue for the same physical printer
    base = re.sub(r"\s*\(Copy\s*\d+\)\s*$", "", printer_name, flags=re.IGNORECASE).strip().lower()
    for candidate in get_windows_printers():
        cand_base = re.sub(r"\s*\(Copy\s*\d+\)\s*$", "", candidate, flags=re.IGNORECASE).strip().lower()
        if cand_base == base and candidate != printer_name:
            try:
                c_off, c_paused, c_err = _inspect(candidate)
                if not c_off and not c_paused and not c_err:
                    return candidate, f"auto-switched from offline '{printer_name}' -> '{candidate}'"
            except Exception:
                pass

    if paused:
        raise RuntimeError(f"Printer '{printer_name}' Windows me PAUSED hai. Printer queue me jaakar Resume karein.")
    if offline:
        raise RuntimeError(f"Printer '{printer_name}' OFFLINE dikha raha hai. USB/Power ON karke 'Refresh Printers' dabayein.")
    return printer_name, ""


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


def print_barcode_label_gdi(printer_name: str, label_info: dict) -> None:
    """Prints crisp graphical Code 128 barcode sticker via Windows GDI with custom DEVMODE sizing."""
    from PIL import ImageWin
    copies = max(1, min(200, int(label_info.get("copies") or 1)))
    w_mm = _safe_float(label_info.get("width_mm"), 50.0, 20.0, 120.0)
    h_mm = _safe_float(label_info.get("height_mm"), 25.0, 12.0, 120.0)
    oy_mm = _safe_float(label_info.get("offset_y_mm"), 0.0, -10.0, 10.0)

    dc = None
    try:
        h_prn = win32print.OpenPrinter(printer_name)
        try:
            dm = win32print.GetPrinter(h_prn, 2)["pDevMode"]
            if dm is not None:
                dm.Fields |= win32con.DM_PAPERSIZE | win32con.DM_PAPERWIDTH | win32con.DM_PAPERLENGTH
                dm.PaperSize = 256
                dm.PaperWidth = int(round(w_mm * 10.0))
                dm.PaperLength = int(round(h_mm * 10.0))
                hdc = win32gui.CreateDC("WINSPOOL", printer_name, dm)
                dc = win32ui.CreateDCFromHandle(hdc)
        finally:
            win32print.ClosePrinter(h_prn)
    except Exception:
        dc = None

    if dc is None:
        dc = win32ui.CreateDC()
        dc.CreatePrinterDC(printer_name)

    try:
        horz_res = dc.GetDeviceCaps(win32con.HORZRES) or int(round(w_mm * 8))
        vert_res = dc.GetDeviceCaps(win32con.VERTRES) or int(round(h_mm * 8))
        log_x = dc.GetDeviceCaps(win32con.LOGPIXELSX) or 203
        log_y = dc.GetDeviceCaps(win32con.LOGPIXELSY) or 203

        phys_w = int(round(log_x * (w_mm / 25.4)))
        phys_h = int(round(log_y * (h_mm / 25.4)))
        dst_w = min(horz_res, phys_w)
        dst_h = min(vert_res, phys_h)
        y_off = int(round(log_y * (oy_mm / 25.4)))

        render_w = max(320, min(1000, dst_w))
        render_h = max(160, int(round(render_w * (h_mm / w_mm))))
        img = render_barcode_label_image(label_info, width_px=render_w, height_px=render_h, crop_to_content=False)

        dib = ImageWin.Dib(img)
        dc.StartDoc("KiranaPOS Barcode Label")
        try:
            for _ in range(copies):
                dc.StartPage()
                dib.draw(dc.GetHandleOutput(), (0, y_off, dst_w, dst_h + y_off))
                dc.EndPage()
        finally:
            dc.EndDoc()
    finally:
        dc.DeleteDC()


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


def dispatch_print_job(
    printer_name: str,
    raw_bytes: bytes,
    fallback_text: str,
    mode: str,
    role: str = "bill",
    label_info: dict | None = None,
) -> tuple[str, str, str]:
    resolved_printer, switch_note = resolve_online_printer(printer_name)
    parsed_label = _parse_label_info(label_info, fallback_text) if role == "barcode" else None

    def _run_gdi() -> None:
        if role == "barcode" and parsed_label is not None:
            print_barcode_label_gdi(resolved_printer, parsed_label)
        else:
            print_text_gdi_fallback(resolved_printer, fallback_text)

    if mode == "GDI":
        _run_gdi()
        return ("GDI-Barcode" if (role == "barcode" and parsed_label) else "GDI"), resolved_printer, switch_note

    if mode == "RAW":
        print_raw_to_windows_printer(resolved_printer, raw_bytes)
        return "RAW", resolved_printer, switch_note

    # AUTO mode: Try RAW first (best for thermal & barcode printers), fallback to GDI graphic/text if driver rejects RAW
    try:
        print_raw_to_windows_printer(resolved_printer, raw_bytes)
        return "RAW", resolved_printer, switch_note
    except Exception as raw_err:
        if (role == "barcode" and parsed_label is not None) or fallback_text.strip():
            _run_gdi()
            return ("GDI-Barcode (fallback)" if (role == "barcode" and parsed_label) else "GDI (fallback)"), resolved_printer, switch_note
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
    def __init__(self, config: dict, log_callback, sync_ui_callback=None):
        self.config = config
        self.log_callback = log_callback
        self.sync_ui_callback = sync_ui_callback
        self.lock = threading.Lock()


def make_handler(state: BridgeState):
    class PrintBridgeHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return  # Suppress stdout HTTP spam in noconsole mode

        def _status_payload(self, refresh_printers: bool = False) -> dict:
            with state.lock:
                bill_p = state.config.get("bill_printer", "")
                bar_p = state.config.get("barcode_printer", "")
                bill_mode = state.config.get("bill_mode", "AUTO")
                bar_mode = state.config.get("barcode_mode", "AUTO")
                port = int(state.config.get("port", DEFAULT_PORT))
            printers = get_windows_printers()
            if refresh_printers and state.sync_ui_callback:
                state.sync_ui_callback(printers=printers)
            return {
                "ok": True,
                "app": APP_NAME,
                "bridgeVersion": BRIDGE_VERSION,
                "ip": get_local_ip(),
                "ips": get_all_local_ips(),
                "hostname": socket.gethostname(),
                "port": port,
                "billPrinter": bill_p,
                "barcodePrinter": bar_p,
                "billMode": bill_mode,
                "barcodeMode": bar_mode,
                "printers": printers,
            }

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
                self._send_json(200, self._status_payload())
            elif self.path == "/refresh-printers":
                self._send_json(200, self._status_payload(refresh_printers=True))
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
            if self.path == "/refresh-printers":
                self._send_json(200, self._status_payload(refresh_printers=True))
                return

            if self.path == "/set-printers":
                try:
                    raw_body = self._read_body_bytes()
                    data = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                    with state.lock:
                        if isinstance(data.get("billPrinter"), str) and data["billPrinter"].strip():
                            state.config["bill_printer"] = data["billPrinter"].strip()
                        if isinstance(data.get("barcodePrinter"), str) and data["barcodePrinter"].strip():
                            state.config["barcode_printer"] = data["barcodePrinter"].strip()
                        if data.get("billMode") in ("AUTO", "RAW", "GDI"):
                            state.config["bill_mode"] = data["billMode"]
                        if data.get("barcodeMode") in ("AUTO", "RAW", "GDI"):
                            state.config["barcode_mode"] = data["barcodeMode"]
                        save_config(state.config)
                        bill_p = state.config.get("bill_printer", "")
                        bar_p = state.config.get("barcode_printer", "")
                    if state.sync_ui_callback:
                        state.sync_ui_callback()
                    state.log_callback(f"Mobile synced Printers -> Bill: '{bill_p}' | Barcode: '{bar_p}'")
                    self._send_json(200, self._status_payload())
                except Exception as e:
                    self._send_json(400, {"ok": False, "error": str(e)})
                return

            if self.path == "/calibrate-barcode":
                try:
                    raw_body = self._read_body_bytes()
                    data = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                    with state.lock:
                        printer_name = state.config.get("barcode_printer", "")
                        w_mm = _safe_float(data.get("width_mm") or state.config.get("label_width_mm"), 50.0, 20.0, 120.0)
                        h_mm = _safe_float(data.get("height_mm") or state.config.get("label_height_mm"), 25.0, 12.0, 120.0)
                        g_mm = _safe_float(data.get("gap_mm") if data.get("gap_mm") is not None else state.config.get("label_gap_mm"), 3.0, 0.0, 10.0)
                        state.config["label_width_mm"] = w_mm
                        state.config["label_height_mm"] = h_mm
                        state.config["label_gap_mm"] = g_mm
                        save_config(state.config)
                    if not printer_name:
                        printers = get_windows_printers()
                        if printers:
                            printer_name = smart_pick_barcode_printer(printers)
                    resolved_printer, switch_note = resolve_online_printer(printer_name)
                    cal_cmd = build_tspl_calibrate_command(w_mm, h_mm, g_mm)
                    print_raw_to_windows_printer(resolved_printer, cal_cmd)
                    note_txt = f" [{switch_note}]" if switch_note else ""
                    state.log_callback(f"CALIBRATE [{_fmt_mm(w_mm)}x{_fmt_mm(h_mm)}mm gap {_fmt_mm(g_mm)}mm] -> {resolved_printer}{note_txt}")
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "bridgeVersion": BRIDGE_VERSION,
                            "printer": resolved_printer,
                            "message": f"Printer '{resolved_printer}' calibrated for {_fmt_mm(w_mm)}x{_fmt_mm(h_mm)}mm (Gap {_fmt_mm(g_mm)}mm)!",
                        },
                    )
                except Exception as e:
                    err_msg = str(e)
                    state.log_callback(f"CALIBRATE ERROR: {err_msg}")
                    self._send_json(500, {"ok": False, "error": err_msg, "bridgeVersion": BRIDGE_VERSION})
                return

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
                label_info = data.get("label") if isinstance(data.get("label"), dict) else None
                raw_bytes = base64.b64decode(b64) if b64 else b""

                with state.lock:
                    if role == "barcode":
                        printer_name = state.config.get("barcode_printer", "")
                        mode = state.config.get("barcode_mode", "AUTO")
                        if label_info and label_info.get("width_mm") and label_info.get("height_mm"):
                            state.config["label_width_mm"] = _safe_float(label_info.get("width_mm"), 50.0, 20.0, 120.0)
                            state.config["label_height_mm"] = _safe_float(label_info.get("height_mm"), 25.0, 12.0, 120.0)
                            state.config["label_gap_mm"] = _safe_float(label_info.get("gap_mm"), 3.0, 0.0, 10.0)
                            save_config(state.config)
                    else:
                        printer_name = state.config.get("bill_printer", "")
                        mode = state.config.get("bill_mode", "AUTO")

                # Upgrade TSPL barcode labels to crisp TrueType BITMAP (modern/stylish/classic font) unless ESC/POS or PRINTER font requested
                if (
                    role == "barcode"
                    and label_info is not None
                    and label_info.get("mode") != "ESCPOS_58"
                    and (label_info.get("font_style") or "MODERN").upper() != "PRINTER"
                ):
                    raw_bytes = build_tspl_bitmap_for_label(label_info)

                if not printer_name:
                    # Fallback to Windows default printer if none explicitly picked
                    printers = get_windows_printers()
                    if printers:
                        printer_name = smart_pick_barcode_printer(printers) if role == "barcode" else printers[0]

                used_mode, actual_printer, switch_note = dispatch_print_job(
                    printer_name,
                    raw_bytes,
                    fallback_text,
                    mode,
                    role=role,
                    label_info=label_info,
                )
                with state.lock:
                    bill_p = state.config.get("bill_printer", "")
                    bar_p = state.config.get("barcode_printer", "")
                label = "Barcode" if role == "barcode" else "Bill"
                note_txt = f" [{switch_note}]" if switch_note else ""
                state.log_callback(f"OK [{label}] -> {actual_printer} ({used_mode}, {len(raw_bytes)} bytes){note_txt}")
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "bridgeVersion": BRIDGE_VERSION,
                        "printer": actual_printer,
                        "billPrinter": bill_p,
                        "barcodePrinter": bar_p,
                        "mode": used_mode,
                        "message": f"{label} printed on PC printer: {actual_printer} ({used_mode})",
                    },
                )
            except Exception as e:
                err_msg = str(e)
                state.log_callback(f"ERROR: {err_msg}")
                with state.lock:
                    bill_p = state.config.get("bill_printer", "")
                    bar_p = state.config.get("barcode_printer", "")
                self._send_json(
                    500,
                    {
                        "ok": False,
                        "error": err_msg,
                        "billPrinter": bill_p,
                        "barcodePrinter": bar_p,
                    },
                )

    return PrintBridgeHandler


class KiranaBridgeApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"Kirana POS - Computer Print Bridge v{BRIDGE_VERSION}")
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
        self.state = BridgeState(self.config, self.append_log_threadsafe, self.sync_ui_threadsafe)
        self.server: ThreadingHTTPServer | None = None
        self.tray_icon = None
        self.qr_photo = None
        self._last_ip_sig = ""

        self.printers = get_windows_printers()
        if (not self.config.get("bill_printer") or self.config.get("bill_printer") not in self.printers) and self.printers:
            non_virt = [p for p in self.printers if not any(v in p.lower() for v in _VIRTUAL_PRINTER_KW)]
            self.config["bill_printer"] = non_virt[0] if non_virt else self.printers[0]
        if (not self.config.get("barcode_printer") or self.config.get("barcode_printer") not in self.printers) and self.printers:
            self.config["barcode_printer"] = smart_pick_barcode_printer(self.printers, self.config.get("bill_printer", ""))
        save_config(self.config)

        self._build_ui()
        self._start_server()
        self._update_qr_and_ip(force=True)
        self.root.after(3000, self._auto_refresh_ip)

        # Silently try adding firewall rule (succeeds if elevated, harmless otherwise) and check Bridge update
        threading.Thread(target=self._init_firewall_check, daemon=True).start()
        self.root.after(4000, lambda: threading.Thread(target=self._check_bridge_update, kwargs={"silent": True}, daemon=True).start())

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        # Header Bar
        hdr = tk.Frame(self.root, bg="#00796B", height=64)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        tk.Label(
            hdr,
            text=f"Kirana POS — PC Print Bridge v{BRIDGE_VERSION}",
            font=("Segoe UI", 15, "bold"),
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
        bill_mode_combo = ttk.Combobox(
            card1,
            textvariable=self.bill_mode_var,
            values=["AUTO", "RAW", "GDI"],
            state="readonly",
            width=8,
        )
        bill_mode_combo.grid(row=1, column=1, padx=(6, 6), pady=(2, 6))
        bill_mode_combo.bind("<<ComboboxSelected>>", lambda e: self._save_printer_choices())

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
        bar_mode_combo = ttk.Combobox(
            card1,
            textvariable=self.bar_mode_var,
            values=["AUTO", "RAW", "GDI"],
            state="readonly",
            width=8,
        )
        bar_mode_combo.grid(row=3, column=1, padx=(6, 6), pady=(2, 6))
        bar_mode_combo.bind("<<ComboboxSelected>>", lambda e: self._save_printer_choices())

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
            padx=8,
            pady=4,
        ).pack(side="left")

        tk.Button(
            btn_row,
            text="Calibrate Roll",
            command=self._calibrate_barcode_clicked,
            bg="#E8EAF6",
            fg="#283593",
            relief="flat",
            padx=8,
            pady=4,
        ).pack(side="left", padx=(6, 0))

        tk.Button(
            btn_row,
            text="Update EXE",
            command=lambda: threading.Thread(target=self._check_bridge_update, kwargs={"silent": False}, daemon=True).start(),
            bg="#ECEFF1",
            fg="#37474F",
            relief="flat",
            padx=8,
            pady=4,
        ).pack(side="left", padx=(6, 0))

        self.fw_btn = tk.Button(
            btn_row,
            text="Allow Windows Firewall (Port 9191)",
            command=self._fix_firewall_clicked,
            bg="#FFF8E1",
            fg="#E65100",
            relief="flat",
            padx=8,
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

    def sync_ui_threadsafe(self, printers=None):
        self.root.after(0, lambda: self._apply_synced_state(printers))

    def _apply_synced_state(self, printers=None):
        if printers is not None:
            self.printers = printers
            self.bill_combo["values"] = self.printers
            self.bar_combo["values"] = self.printers
        with self.state.lock:
            self.bill_var.set(self.config.get("bill_printer", ""))
            self.bar_var.set(self.config.get("barcode_printer", ""))
            self.bill_mode_var.set(self.config.get("bill_mode", "AUTO"))
            self.bar_mode_var.set(self.config.get("barcode_mode", "AUTO"))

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
                try:
                    sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", -5), 1)
                except Exception:
                    pass
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.bind(("0.0.0.0", DISCOVERY_PORT))
                while True:
                    try:
                        data, addr = sock.recvfrom(1024)
                        if b"KIRANA_DISCOVER" in (data or b""):
                            with self.state.lock:
                                bill_p = self.config.get("bill_printer", "")
                                bar_p = self.config.get("barcode_printer", "")
                            reply = json.dumps({
                                "ok": True,
                                "app": APP_NAME,
                                "bridgeVersion": BRIDGE_VERSION,
                                "ip": get_local_ip(),
                                "ips": get_all_local_ips(),
                                "port": http_port,
                                "billPrinter": bill_p,
                                "barcodePrinter": bar_p,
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
            self.server = ExclusiveThreadingHTTPServer(("0.0.0.0", port), handler_cls)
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
            used, actual_p, switch_note = dispatch_print_job(p, escpos, fallback, mode, role="bill")
            self._append_log(f"Test Bill printed on '{actual_p}' ({used}).")
            messagebox.showinfo(APP_NAME, f"Test Bill '{actual_p}' par bhej diya gaya! ({used})")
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
        w_mm = _safe_float(self.config.get("label_width_mm"), 50.0, 20.0, 120.0)
        h_mm = _safe_float(self.config.get("label_height_mm"), 25.0, 12.0, 120.0)
        g_mm = _safe_float(self.config.get("label_gap_mm"), 3.0, 0.0, 10.0)
        label_info = {
            "store": "SP SUPPER SHOPPY",
            "name": "JEERA 50G (Pcs)",
            "barcode": "8901234567890",
            "mrp_text": "MRP:20",
            "sks_text": "SP'S:Rs.20.00",
            "copies": 1,
            "width_mm": w_mm,
            "height_mm": h_mm,
            "gap_mm": g_mm,
            "font_style": "MODERN",
        }
        tspl = build_tspl_bitmap_for_label(label_info)
        fallback = "SP SUPPER SHOPPY\nJEERA 50G (Pcs)\n8901234567890\nMRP:20  SP'S:Rs.20.00\n"
        try:
            used, actual_p, switch_note = dispatch_print_job(
                p, tspl, fallback, mode, role="barcode", label_info=label_info
            )
            self._append_log(f"Test Barcode ({_fmt_mm(w_mm)}x{_fmt_mm(h_mm)}mm) printed on '{actual_p}' ({used}).")
            messagebox.showinfo(APP_NAME, f"Test Barcode ({_fmt_mm(w_mm)}x{_fmt_mm(h_mm)}mm) '{actual_p}' par bhej diya gaya! ({used})")
        except Exception as e:
            self._append_log(f"Test Barcode ERROR: {e}")
            messagebox.showerror(APP_NAME, f"Barcode print nahi hua:\n{e}")

    def _calibrate_barcode_clicked(self):
        self._save_printer_choices()
        p = self.bar_var.get()
        if not p:
            messagebox.showwarning(APP_NAME, "Pehle Barcode Printer select karein.")
            return
        w_mm = _safe_float(self.config.get("label_width_mm"), 50.0, 20.0, 120.0)
        h_mm = _safe_float(self.config.get("label_height_mm"), 25.0, 12.0, 120.0)
        g_mm = _safe_float(self.config.get("label_gap_mm"), 3.0, 0.0, 10.0)
        try:
            resolved_p, _ = resolve_online_printer(p)
            cal_cmd = build_tspl_calibrate_command(w_mm, h_mm, g_mm)
            print_raw_to_windows_printer(resolved_p, cal_cmd)
            self._append_log(f"Calibrated '{resolved_p}' for {_fmt_mm(w_mm)}x{_fmt_mm(h_mm)}mm (Gap {_fmt_mm(g_mm)}mm).")
            messagebox.showinfo(
                APP_NAME,
                f"Roll Calibration bhej diya gaya '{resolved_p}' ko ({_fmt_mm(w_mm)}x{_fmt_mm(h_mm)}mm, Gap {_fmt_mm(g_mm)}mm)!\nPrinter 2-3 sticker feed karke gap set kar lega.",
            )
        except Exception as e:
            self._append_log(f"Calibrate ERROR: {e}")
            messagebox.showerror(APP_NAME, f"Calibration failed:\n{e}")

    def _check_bridge_update(self, silent: bool = True):
        def _ver_tuple(v: str) -> tuple[int, ...]:
            parts = re.findall(r"\d+", str(v or ""))
            return tuple(int(x) for x in parts) if parts else (0,)

        try:
            req = urllib.request.Request(UPDATE_JSON_URL, headers={"User-Agent": f"KiranaBridge/{BRIDGE_VERSION}"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            remote_ver = (data.get("bridge_version") or "").strip()
            dl_url = (data.get("bridge_url") or "").strip()
            if not remote_ver or not dl_url:
                if not silent:
                    self.root.after(0, lambda: messagebox.showinfo(APP_NAME, f"Current Bridge v{BRIDGE_VERSION} up to date hai."))
                return
            if _ver_tuple(remote_ver) <= _ver_tuple(BRIDGE_VERSION):
                if not silent:
                    self.root.after(0, lambda: messagebox.showinfo(APP_NAME, f"Kirana Print Bridge v{BRIDGE_VERSION} latest hai!"))
                return

            if not getattr(sys, "frozen", False):
                self._append_log(f"New Bridge v{remote_ver} available (dev .py mode me auto-replace skipped).")
                return

            self._append_log(f"Downloading Bridge update v{remote_ver}...")
            cur_exe = sys.executable
            temp_dir = os.environ.get("TEMP") or os.path.dirname(cur_exe)
            new_exe = os.path.join(temp_dir, "KiranaPrintBridge_new.exe")
            bat_path = os.path.join(temp_dir, "kirana_bridge_update.bat")

            dl_req = urllib.request.Request(dl_url, headers={"User-Agent": f"KiranaBridge/{BRIDGE_VERSION}"})
            with urllib.request.urlopen(dl_req, timeout=60) as r, open(new_exe, "wb") as out_f:
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)

            if os.path.getsize(new_exe) < 5 * 1024 * 1024:
                raise RuntimeError("Downloaded EXE incomplete.")
            with open(new_exe, "rb") as chk:
                if chk.read(2) != b"MZ":
                    raise RuntimeError("Downloaded file is not a valid Windows EXE.")

            bat_script = (
                "@echo off\r\n"
                "timeout /t 2 /nobreak >nul\r\n"
                f'move /Y "{new_exe}" "{cur_exe}" >nul\r\n'
                f'start "" "{cur_exe}"\r\n'
                'del "%~f0"\r\n'
            )
            with open(bat_path, "w", encoding="ascii", errors="ignore") as bf:
                bf.write(bat_script)

            self._append_log(f"Updating Bridge v{BRIDGE_VERSION} -> v{remote_ver} & restarting...")
            subprocess.Popen(
                ["cmd", "/c", bat_path],
                creationflags=0x08000000 | getattr(subprocess, "DETACHED_PROCESS", 0x00000008),
                close_fds=True,
            )
            self.root.after(200, self._quit_completely)
        except Exception as e:
            if not silent:
                self.root.after(0, lambda err=str(e): messagebox.showwarning(APP_NAME, f"Bridge update check failed:\n{err}"))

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
    stop_previous_bridge_instances()
    root = tk.Tk()
    app = KiranaBridgeApp(root)
    root.mainloop()

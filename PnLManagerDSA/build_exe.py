import os
import struct
import sqlite3
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))


def create_clean_seed_snapshot():
    src_path = os.path.join(BASE, "instance", "dsa_pnl.db")
    dst_path = os.path.join(BASE, "data", "seed_demo.db")
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    if os.path.exists(dst_path):
        os.remove(dst_path)

    # Atomic SQLite backup so WAL changes are cleanly flushed into a single file
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(dst_path)
    src.backup(dst)
    dst.execute("PRAGMA journal_mode = DELETE")
    dst.commit()
    dst.close()
    src.close()
    print(f"Created clean seed snapshot: {dst_path} ({os.path.getsize(dst_path):,} bytes)")


def create_ico(ico_path):
    """Generates a clean 48x48 Royal Blue + White Bar Chart .ico file in pure Python."""
    w, h = 48, 48
    pixels = []
    # BGRA bottom-up for BMP inside ICO
    for y_inv in range(h):
        y = h - 1 - y_inv
        for x in range(w):
            # Rounded square mask (radius 10)
            dx = max(0, 10 - x, x - (w - 11))
            dy = max(0, 10 - y, y - (h - 11))
            if dx * dx + dy * dy > 100:
                pixels.append((0, 0, 0, 0))
                continue
            # Royal blue background (#1D4ED8 -> B=216, G=78, R=29)
            color = (216, 78, 29, 255)
            # Crisp white rising bars
            if (10 <= x <= 15 and 24 <= y <= 37) or \
               (19 <= x <= 24 and 18 <= y <= 37) or \
               (28 <= x <= 33 and 22 <= y <= 37) or \
               (36 <= x <= 41 and 12 <= y <= 37):
                color = (255, 255, 255, 255)
            # Emerald dot on top bar (#34D399 -> B=153, G=211, R=52)
            if (x - 38.5) ** 2 + (y - 9.5) ** 2 <= 9.0:
                color = (153, 211, 52, 255)
            pixels.append(color)

    pixel_bytes = b"".join(struct.pack("<BBBB", *p) for p in pixels)
    # 1-bit AND mask (48 bits = 6 bytes padded to 8 bytes per row)
    mask_row = b"\x00" * 8
    mask_bytes = mask_row * h

    bmp_header = struct.pack(
        "<IIIHHIIIIII",
        40,            # biSize
        w,             # biWidth
        h * 2,         # biHeight (XOR + AND)
        1,             # biPlanes
        32,            # biBitCount
        0,             # biCompression (BI_RGB)
        len(pixel_bytes) + len(mask_bytes),
        0, 0, 0, 0,
    )
    img_data = bmp_header + pixel_bytes + mask_bytes
    ico_header = struct.pack("<HHH", 0, 1, 1)
    ico_entry = struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(img_data), 6 + 16)

    os.makedirs(os.path.dirname(ico_path), exist_ok=True)
    with open(ico_path, "wb") as f:
        f.write(ico_header + ico_entry + img_data)
    print(f"Created icon: {ico_path}")


def build_exe():
    create_clean_seed_snapshot()
    ico_path = os.path.join(BASE, "static", "icons", "app.ico")
    create_ico(ico_path)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--clean",
        "--noconfirm",
        "--name", "PnL_Manager_Demo",
        "--icon", ico_path,
        "--add-data", f"{os.path.join(BASE, 'templates')};templates",
        "--add-data", f"{os.path.join(BASE, 'static')};static",
        "--add-data", f"{os.path.join(BASE, 'data', 'seed_demo.db')};data",
        "--add-data", f"{os.path.join(BASE, 'data', 'Oct26_PL.xlsm')};data",
        "--hidden-import", "werkzeug.security",
        "--hidden-import", "openpyxl.cell._writer",
        "--hidden-import", "sqlite3",
        "--hidden-import", "jinja2.ext",
        os.path.join(BASE, "launcher.py"),
    ]
    print("Running PyInstaller...")
    subprocess.check_call(cmd, cwd=BASE)
    exe_out = os.path.join(BASE, "dist", "PnL_Manager_Demo.exe")
    print(f"\nBUILD SUCCESS: {exe_out} ({os.path.getsize(exe_out) / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    build_exe()

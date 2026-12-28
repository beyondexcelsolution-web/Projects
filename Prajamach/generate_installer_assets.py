"""Generate Official PRAJAMACH 3D Logo .ico and NSIS Modern UI 2 wizard bitmaps."""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT_DIR / "installer_assets"
OUT_DIR.mkdir(exist_ok=True)
OFFICIAL_LOGO_PNG = ROOT_DIR / "static" / "icons" / "prajamach_logo.png"


def load_font(size: int, bold: bool = True):
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def load_brand_logo(size: int = 256) -> Image.Image:
    """Load the official transparent PRAJAMACH 3D emblem PNG."""
    if OFFICIAL_LOGO_PNG.exists():
        im = Image.open(OFFICIAL_LOGO_PNG).convert("RGBA")
        return im.resize((size, size), Image.LANCZOS)
    # Fallback blue circle if logo PNG missing
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([4, 4, size - 4, size - 4], fill=(20, 100, 215, 255))
    return img


def make_ico():
    base = load_brand_logo(256)
    ico_path = OUT_DIR / "prajamach.ico"
    base.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Created {ico_path}")


def make_welcome_bmp():
    """NSIS MUI_WELCOMEFINISHPAGE_BITMAP: 164x314 24-bit BMP."""
    w, h = 164, 314
    img = Image.new("RGB", (w, h), (37, 99, 235))
    draw = ImageDraw.Draw(img)

    for y in range(h):
        t = y / (h - 1)
        r = int(20 + (37 - 20) * t)
        g = int(68 + (99 - 68) * t)
        b = int(196 + (235 - 196) * (1 - abs(t - 0.5) * 2))
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.ellipse([-45, 210, 120, 375], fill=(255, 255, 255, 18))
    odraw.ellipse([85, -35, 210, 90], fill=(255, 255, 255, 22))
    img = Image.alpha_composite(img.convert("RGBA"), overlay)

    # White circular halo + official PRAJAMACH 3D logo
    logo = load_brand_logo(92)
    lx = (w - logo.width) // 2
    ly = 24
    img.alpha_composite(logo, (lx, ly))
    img = img.convert("RGB")
    draw = ImageDraw.Draw(img)

    f_title = load_font(16, bold=True)
    f_sub = load_font(11, bold=False)
    f_pill = load_font(10, bold=True)

    for text, y_pos, fnt, col in [
        ("PRAJAMACH", 128, f_title, (255, 255, 255)),
        ("GLOBAL SOLUTION", 148, f_sub, (219, 234, 254)),
        ("Multi-Branch ERP", 184, f_sub, (255, 255, 255)),
        ("Quotations & Invoices", 200, f_sub, (219, 234, 254)),
        ("Inventory & Billing", 216, f_sub, (219, 234, 254)),
        ("Field Sales & GPS", 232, f_sub, (219, 234, 254)),
    ]:
        tb = draw.textbbox((0, 0), text, font=fnt)
        tw = tb[2] - tb[0]
        draw.text(((w - tw) / 2 - tb[0], y_pos), text, font=fnt, fill=col)

    draw.rounded_rectangle([24, 272, 140, 294], radius=11, fill=(255, 255, 255))
    pill_txt = "Offline Ready ERP"
    tb = draw.textbbox((0, 0), pill_txt, font=f_pill)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    draw.text(((w - tw) / 2 - tb[0], 272 + (22 - th) / 2 - tb[1]), pill_txt, font=f_pill, fill=(29, 78, 216))

    bmp_path = OUT_DIR / "wizard_welcome.bmp"
    img.save(bmp_path, format="BMP")
    print(f"Created {bmp_path}")


def make_header_bmp():
    """NSIS MUI_HEADERIMAGE_BITMAP: 150x57 24-bit BMP."""
    w, h = 150, 57
    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, h - 3, w, h], fill=(37, 99, 235))

    badge = load_brand_logo(44)
    img.paste(badge, (w - 50, 5), badge)

    f1 = load_font(12, bold=True)
    f2 = load_font(9, bold=False)
    draw.text((10, 12), "PRAJAMACH", font=f1, fill=(29, 78, 216))
    draw.text((10, 29), "Global Solution", font=f2, fill=(100, 116, 139))

    bmp_path = OUT_DIR / "wizard_header.bmp"
    img.save(bmp_path, format="BMP")
    print(f"Created {bmp_path}")


if __name__ == "__main__":
    make_ico()
    make_welcome_bmp()
    make_header_bmp()

"""Generate Royal Blue 'P' Logo .ico and NSIS Modern UI 2 wizard bitmaps."""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).resolve().parent / "installer_assets"
OUT_DIR.mkdir(exist_ok=True)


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


def draw_p_badge(size: int = 256) -> Image.Image:
    """Draw crisp Royal Blue rounded square with bold white 'P' (no Diya)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Vertical Royal Blue gradient (#2563eb -> #1d4ed8)
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    r1, g1, b1 = (37, 99, 235)   # #2563eb
    r2, g2, b2 = (29, 78, 216)   # #1d4ed8
    for y in range(size):
        t = y / max(1, size - 1)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        gdraw.line([(0, y), (size, y)], fill=(r, g, b, 255))

    pad = int(size * 0.05)
    radius = int(size * 0.22)
    mask = Image.new("L", (size, size), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([pad, pad, size - pad, size - pad], radius=radius, fill=255)
    img.paste(grad, (0, 0), mask)

    # Subtle inner top highlight border
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [pad + 2, pad + 2, size - pad - 2, size - pad - 2],
        radius=max(2, radius - 2),
        outline=(96, 165, 250, 140),
        width=max(1, size // 64),
    )

    # Crisp centered white 'P'
    font = load_font(int(size * 0.66), bold=True)
    bbox = draw.textbbox((0, 0), "P", font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (size - tw) / 2 - bbox[0]
    ty = (size - th) / 2 - bbox[1] - int(size * 0.02)
    draw.text((tx, ty), "P", font=font, fill=(255, 255, 255, 255))
    return img


def make_ico():
    base = draw_p_badge(256)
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

    # Smooth vertical Royal Blue gradient (#1e3a8a -> #2563eb -> #1d4ed8)
    for y in range(h):
        t = y / (h - 1)
        r = int(29 + (37 - 29) * t)
        g = int(78 + (99 - 78) * t)
        b = int(216 + (235 - 216) * (1 - abs(t - 0.5) * 2))
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    # Subtle decorative light blue circles
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.ellipse([-45, 210, 120, 375], fill=(255, 255, 255, 18))
    odraw.ellipse([85, -35, 210, 90], fill=(255, 255, 255, 22))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(img)

    # White rounded card with Royal Blue 'P'
    bx, by, bs = 44, 36, 76
    draw.rounded_rectangle([bx, by, bx + bs, by + bs], radius=16, fill=(255, 255, 255))
    p_font = load_font(52, bold=True)
    pb = draw.textbbox((0, 0), "P", font=p_font)
    pw, ph = pb[2] - pb[0], pb[3] - pb[1]
    draw.text(
        (bx + (bs - pw) / 2 - pb[0], by + (bs - ph) / 2 - pb[1] - 2),
        "P",
        font=p_font,
        fill=(37, 99, 235),
    )

    # Brand text
    f_title = load_font(16, bold=True)
    f_sub = load_font(11, bold=False)
    f_pill = load_font(10, bold=True)

    for text, y_pos, fnt, col in [
        ("PRAJAMACH", 128, f_title, (255, 255, 255)),
        ("GLOBAL SOLUTION", 148, f_sub, (219, 234, 254)),
        ("Multi-Branch ERP", 184, f_sub, (255, 255, 255)),
        ("Inventory & Billing", 200, f_sub, (219, 234, 254)),
        ("Field Sales & GPS", 216, f_sub, (219, 234, 254)),
        ("SQLite + Firebase", 232, f_sub, (219, 234, 254)),
    ]:
        tb = draw.textbbox((0, 0), text, font=fnt)
        tw = tb[2] - tb[0]
        draw.text(((w - tw) / 2 - tb[0], y_pos), text, font=fnt, fill=col)

    # Bottom badge pill
    draw.rounded_rectangle([24, 272, 140, 294], radius=11, fill=(255, 255, 255))
    pill_txt = "v1.0 • Offline Ready"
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

    # Bottom royal blue accent line
    draw.rectangle([0, h - 3, w, h], fill=(37, 99, 235))

    # Small Royal Blue P badge on right side
    badge = draw_p_badge(40)
    img.paste(badge, (w - 48, 7), badge)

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

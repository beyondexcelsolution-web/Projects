import os
from PIL import Image, ImageDraw, ImageFont


def _get_bold_font(size):
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def make_vd_logo():
    # Render at 512x512 supersampled for ultra-crisp anti-aliased edges at every icon size
    W = 512
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 1. Deep Royal Blue -> Indigo Gradient Background
    for y in range(W):
        t = y / float(W - 1)
        r = int(30 + (67 - 30) * t)
        g = int(58 + (56 - 58) * t)
        b = int(138 + (202 - 138) * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # Subtle diagonal magenta-indigo glow at bottom-right
    glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([(220, 220), (560, 560)], fill=(219, 39, 119, 95))
    img = Image.alpha_composite(img, glow)

    # Rounded square mask
    mask = Image.new("L", (W, W), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([(16, 16), (W - 16, W - 16)], radius=108, fill=255)
    img.putalpha(mask)

    draw = ImageDraw.Draw(img)

    # Outer crisp metallic/white inner border
    draw.rounded_rectangle(
        [(28, 28), (W - 28, W - 28)],
        radius=96,
        outline=(255, 255, 255, 190),
        width=10
    )

    # 2. Top CMYK Accent Strip (4 bold print industry color pills)
    bar_y1, bar_y2 = 66, 92
    seg_w = 78
    gap = 12
    start_x = (W - (4 * seg_w + 3 * gap)) // 2
    cmyk_colors = [
        (6, 182, 212, 255),    # Cyan
        (236, 72, 153, 255),   # Magenta
        (250, 204, 21, 255),   # Yellow
        (248, 250, 252, 255),  # Crisp White (Key highlight)
    ]
    for i, col in enumerate(cmyk_colors):
        x1 = start_x + i * (seg_w + gap)
        draw.rounded_rectangle([(x1, bar_y1), (x1 + seg_w, bar_y2)], radius=12, fill=col)

    # 3. Bold Crisp "VD" Monogram centered
    font_vd = _get_bold_font(220)
    bbox = draw.textbbox((0, 0), "VD", font=font_vd)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (W - tw) // 2 - bbox[0]
    ty = 118 - bbox[1]

    # Subtle drop shadow
    draw.text((tx + 5, ty + 7), "VD", font=font_vd, fill=(15, 23, 42, 140))
    draw.text((tx, ty), "VD", font=font_vd, fill=(255, 255, 255, 255))

    # 4. Bottom Pill Badge: "DIGITAL ERP"
    pill_x1, pill_y1, pill_x2, pill_y2 = 76, 376, W - 76, 444
    draw.rounded_rectangle([(pill_x1, pill_y1), (pill_x2, pill_y2)], radius=34, fill=(255, 255, 255, 245))

    font_sub = _get_bold_font(44)
    sub_txt = "DIGITAL ERP"
    sb = draw.textbbox((0, 0), sub_txt, font=font_sub)
    sw, sh = sb[2] - sb[0], sb[3] - sb[1]
    sx = (W - sw) // 2 - sb[0]
    sy = pill_y1 + ((pill_y2 - pill_y1) - sh) // 2 - sb[1]
    draw.text((sx, sy), sub_txt, font=font_sub, fill=(30, 58, 138, 255))

    # Save PNG for web UI & preview
    os.makedirs("static/img", exist_ok=True)
    png_256 = img.resize((256, 256), Image.Resampling.LANCZOS)
    png_256.save("static/img/vd_logo.png", format="PNG")

    # Save crisp multi-resolution Windows ICO (embeds each size cleanly!)
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    img.save("app_icon.ico", format="ICO", sizes=sizes)
    img.save("static/img/favicon.ico", format="ICO", sizes=[(64, 64), (32, 32), (16, 16)])
    print("Generated crisp VD (Vrishali Digital) logo & multi-size app_icon.ico successfully!")


if __name__ == "__main__":
    make_vd_logo()

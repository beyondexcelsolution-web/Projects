import os
from PIL import Image, ImageDraw, ImageFont


def _get_bold_font(size: int):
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


def make_smartorder_icon():
    W = 512
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Royal Sapphire -> Deep Indigo Gradient
    for y in range(W):
        t = y / float(W - 1)
        r = int(27 + (37 - 27) * t)
        g = int(42 + (70 - 42) * t)
        b = int(120 + (199 - 120) * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # Subtle emerald glow at bottom right
    glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([(220, 220), (560, 560)], fill=(16, 185, 129, 95))
    img = Image.alpha_composite(img, glow)

    # Rounded square alpha mask
    mask = Image.new("L", (W, W), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([(14, 14), (W - 14, W - 14)], radius=108, fill=255)
    img.putalpha(mask)

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([(26, 26), (W - 26, W - 26)], radius=96, outline=(255, 255, 255, 200), width=10)

    # Top accent pills (Sapphire, Emerald, Amber, White)
    bar_y1, bar_y2 = 66, 90
    seg_w = 78
    gap = 12
    start_x = (W - (4 * seg_w + 3 * gap)) // 2
    pills = [
        (59, 130, 246, 255),
        (16, 185, 129, 255),
        (245, 158, 11, 255),
        (248, 250, 252, 255),
    ]
    for i, col in enumerate(pills):
        x1 = start_x + i * (seg_w + gap)
        draw.rounded_rectangle([(x1, bar_y1), (x1 + seg_w, bar_y2)], radius=12, fill=col)

    # Bold "SO" Monogram
    font_so = _get_bold_font(222)
    bbox = draw.textbbox((0, 0), "SO", font=font_so)
    tw = bbox[2] - bbox[0]
    tx = (W - tw) // 2 - bbox[0]
    ty = 114 - bbox[1]
    draw.text((tx + 5, ty + 7), "SO", font=font_so, fill=(15, 23, 42, 145))
    draw.text((tx, ty), "SO", font=font_so, fill=(255, 255, 255, 255))

    # Bottom white badge "ORDER ERP"
    pill_x1, pill_y1, pill_x2, pill_y2 = 72, 376, W - 72, 444
    draw.rounded_rectangle([(pill_x1, pill_y1), (pill_x2, pill_y2)], radius=34, fill=(255, 255, 255, 246))

    font_sub = _get_bold_font(44)
    sub_txt = "ORDER ERP"
    sb = draw.textbbox((0, 0), sub_txt, font=font_sub)
    sw, sh = sb[2] - sb[0], sb[3] - sb[1]
    sx = (W - sw) // 2 - sb[0]
    sy = pill_y1 + ((pill_y2 - pill_y1) - sh) // 2 - sb[1]
    draw.text((sx, sy), sub_txt, font=font_sub, fill=(27, 47, 136, 255))

    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    img.save("app_icon.ico", format="ICO", sizes=sizes)
    os.makedirs("app/static", exist_ok=True)
    img.save("app/static/favicon.ico", format="ICO", sizes=[(64, 64), (32, 32), (16, 16)])
    img.resize((256, 256), Image.Resampling.LANCZOS).save("app/static/logo.png", format="PNG")
    print("Generated SmartOrderPro app_icon.ico, favicon.ico, and logo.png!")


if __name__ == "__main__":
    make_smartorder_icon()

import os
from PIL import Image, ImageDraw


def _draw_logo(size):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = int(size * 0.045)
    rad = int(size * 0.19)
    d.rounded_rectangle([pad, pad, size - pad, size - pad], radius=rad, fill=(194, 65, 12, 255))

    brick_color = (253, 251, 247, 255)
    shadow_color = (154, 52, 18, 255)
    s = size / 256.0
    bw = max(1, int(3 * s))

    # Top row
    d.rounded_rectangle([42 * s, 66 * s, 122 * s, 108 * s], radius=10 * s, fill=brick_color, outline=shadow_color, width=bw)
    d.rounded_rectangle([134 * s, 66 * s, 214 * s, 108 * s], radius=10 * s, fill=brick_color, outline=shadow_color, width=bw)
    # Middle row
    d.rounded_rectangle([84 * s, 118 * s, 172 * s, 160 * s], radius=10 * s, fill=brick_color, outline=shadow_color, width=bw)
    d.rounded_rectangle([42 * s, 118 * s, 74 * s, 160 * s], radius=8 * s, fill=brick_color, outline=shadow_color, width=bw)
    d.rounded_rectangle([182 * s, 118 * s, 214 * s, 160 * s], radius=8 * s, fill=brick_color, outline=shadow_color, width=bw)
    # Bottom row
    d.rounded_rectangle([42 * s, 170 * s, 122 * s, 212 * s], radius=10 * s, fill=brick_color, outline=shadow_color, width=bw)
    d.rounded_rectangle([134 * s, 170 * s, 214 * s, 212 * s], radius=10 * s, fill=brick_color, outline=shadow_color, width=bw)
    return img


def build_all_icons():
    ico_img = _draw_logo(256)
    ico_img.save(
        "app_icon.ico",
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    os.makedirs(os.path.join("static", "icons"), exist_ok=True)
    _draw_logo(192).save(os.path.join("static", "icons", "icon-192.png"), format="PNG")
    _draw_logo(512).save(os.path.join("static", "icons", "icon-512.png"), format="PNG")
    print("Generated app_icon.ico, static/icons/icon-192.png, static/icons/icon-512.png")


if __name__ == "__main__":
    build_all_icons()

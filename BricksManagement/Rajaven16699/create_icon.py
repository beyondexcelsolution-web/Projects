from PIL import Image, ImageDraw

def build_icon(out_path="app_icon.ico"):
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Rounded warm terracotta background
    d.rounded_rectangle([12, 12, size - 12, size - 12], radius=48, fill=(194, 65, 12, 255))

    # Draw 3 staggered cream/white bricks inside
    brick_color = (253, 251, 247, 255)
    shadow_color = (154, 52, 18, 255)

    # Top row (2 bricks)
    d.rounded_rectangle([42, 66, 122, 108], radius=10, fill=brick_color, outline=shadow_color, width=3)
    d.rounded_rectangle([134, 66, 214, 108], radius=10, fill=brick_color, outline=shadow_color, width=3)
    # Middle row (shifted brick + halves)
    d.rounded_rectangle([84, 118, 172, 160], radius=10, fill=brick_color, outline=shadow_color, width=3)
    d.rounded_rectangle([42, 118, 74, 160], radius=8, fill=brick_color, outline=shadow_color, width=3)
    d.rounded_rectangle([182, 118, 214, 160], radius=8, fill=brick_color, outline=shadow_color, width=3)
    # Bottom row (2 bricks)
    d.rounded_rectangle([42, 170, 122, 212], radius=10, fill=brick_color, outline=shadow_color, width=3)
    d.rounded_rectangle([134, 170, 214, 212], radius=10, fill=brick_color, outline=shadow_color, width=3)

    img.save(out_path, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print("Icon generated:", out_path)

if __name__ == "__main__":
    build_icon()

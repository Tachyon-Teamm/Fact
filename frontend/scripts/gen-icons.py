"""Writes the PWA icons into public/. Run: python scripts/gen-icons.py (needs Pillow)."""
from PIL import Image, ImageDraw

ACCENT = (31, 78, 121)
WHITE = (255, 255, 255)


def icon(size: int, maskable: bool) -> Image.Image:
    s = size * 4  # supersample
    img = Image.new("RGB", (s, s), ACCENT if maskable else WHITE)
    d = ImageDraw.Draw(img)
    if not maskable:
        r = int(s * 0.18)
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=r, fill=ACCENT)
    # letter F, kept inside the 80% maskable safe zone
    k = 0.30 * s if maskable else 0.34 * s
    cx, cy = s / 2, s / 2
    w, h, t = k * 1.3, k * 1.7, k * 0.38
    x0, y0 = cx - w / 2, cy - h / 2
    d.rectangle([x0, y0, x0 + t, y0 + h], fill=WHITE)
    d.rectangle([x0, y0, x0 + w, y0 + t], fill=WHITE)
    d.rectangle([x0, y0 + h * 0.42, x0 + w * 0.78, y0 + h * 0.42 + t], fill=WHITE)
    return img.resize((size, size), Image.LANCZOS)


icon(192, False).save("public/pwa-192.png")
icon(512, False).save("public/pwa-512.png")
icon(512, True).save("public/pwa-maskable-512.png")
icon(64, False).save("public/favicon.png")

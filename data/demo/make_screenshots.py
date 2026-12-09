"""Render two demo forwards as WhatsApp-style chat screenshots (demo asset generation only).

Run: .venv/bin/python data/demo/make_screenshots.py   (needs pillow; macOS Arial Unicode font)
"""
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
W, PAD = 720, 36
BG, BUBBLE, TXT, META = (229, 221, 213), (255, 255, 255), (17, 27, 33), (102, 119, 129)

# (forward file, output png, generic sender label)
JOBS = [
    ("fake_pepper_soup.txt", "pepper_soup.png", "Family Group"),
    ("fake_epilepsy_contagious.txt", "epilepsy_contagious.png", "Society Group"),
]


def clean(raw: str) -> list[str]:
    # drop emoji / pictographs so the image is OCR-friendly; keep Devanagari and the rupee sign
    raw = re.sub(r"[\U0001F000-\U0001FAFF☀-➿️]", "", raw)
    paras = [re.sub(r"[ \t]+", " ", p).strip() for p in raw.splitlines()]
    return [p for p in paras if not re.match(r"^\*?Forwarded", p)]  # shown as the bubble header instead


def wrap(draw, text, font, width):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def render(src: Path, dst: Path, sender: str) -> None:
    body = ImageFont.truetype(FONT, 30)
    small = ImageFont.truetype(FONT, 22)
    probe = ImageDraw.Draw(Image.new("RGB", (W, 10)))
    inner = W - 2 * PAD - 48
    lines: list[str] = []
    for para in clean(src.read_text(encoding="utf-8")):
        if not para and (not lines or not lines[-1]):
            continue
        lines += wrap(probe, para, body, inner) if para else [""]
    lh = 44
    bh = len(lines) * lh + 130
    H = bh + 2 * PAD + 110
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 90], fill=(7, 94, 84))
    d.text((PAD, 30), sender, font=ImageFont.truetype(FONT, 30), fill="white")
    top = 90 + PAD
    d.rounded_rectangle([PAD, top, W - PAD, top + bh], radius=22, fill=BUBBLE)
    d.text((PAD + 24, top + 18), "Forwarded many times", font=small, fill=META)
    y = top + 62
    for ln in lines:
        d.text((PAD + 24, y), ln, font=body, fill=TXT)
        y += lh
    d.text((W - PAD - 110, top + bh - 40), "10:42 pm", font=small, fill=META)
    img.save(dst)


if __name__ == "__main__":
    out = HERE / "screenshots"
    out.mkdir(exist_ok=True)
    for f, png, sender in JOBS:
        render(HERE / "forwards" / f, out / png, sender)
        print("wrote", out / png)

"""Draw the demo persona's portrait: a stylised pixel-art figure, clearly nobody real.

    uv run tools/make_demo_portrait.py      ->  demo/portrait.png (128x128, like real portraits)
"""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "demo" / "portrait.png"


def main() -> None:
    rng = random.Random(7)
    big = Image.new("RGB", (512, 512))
    d = ImageDraw.Draw(big)
    for y in range(512):  # a dim window-light backdrop
        t = y / 511
        d.line([(0, y), (511, y)], fill=(int(70 + 40 * (1 - t)), int(64 + 30 * (1 - t)), int(96 + 50 * (1 - t))))
    shade = (22, 18, 30)
    d.ellipse((176, 92, 336, 268), fill=shade)  # head
    d.rectangle((226, 250, 286, 316), fill=shade)  # neck
    d.chord((86, 300, 426, 640), 180, 360, fill=shade)  # shoulders
    d.polygon([(168, 150), (256, 70), (348, 150), (330, 120), (256, 88), (186, 120)], fill=(30, 24, 40))  # hood
    rim = (150, 130, 190)
    d.arc((176, 92, 336, 268), 200, 320, fill=rim, width=6)  # light catching one side
    d.arc((86, 300, 426, 640), 200, 250, fill=rim, width=6)
    for _ in range(900):  # grain, so it reads like a photo turned to pixels
        x, y = rng.randrange(512), rng.randrange(512)
        r, g, b = big.getpixel((x, y))
        n = rng.randint(-14, 14)
        big.putpixel((x, y), (max(0, r + n), max(0, g + n), max(0, b + n)))
    small = big.filter(ImageFilter.GaussianBlur(2)).resize((32, 32), Image.BILINEAR)
    small = small.quantize(colors=12).convert("RGB")
    small.resize((128, 128), Image.NEAREST).save(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()

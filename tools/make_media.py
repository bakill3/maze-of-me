"""Turn a showcase recording into the README's media.

    # 1. record (demo mode only: the persona is fictional, so everything is safe to publish)
    $env:MAZE_DEMO=1; $env:MAZE_SHOWCASE="C:/tmp/showcase"; godot --path godot
    # 2. build
    uv run tools/make_media.py C:/tmp/showcase

Outputs in docs/media/: an animated WebP trailer (and an MP4 copy), one animated WebP per scene,
framed stills, the press card, the banner and GitHub's social preview. Animated WebP keeps text
sharp at a fraction of a GIF's size, and GitHub shows it like any image.

Needs ffmpeg on PATH (with libwebp) and Pillow.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "media"
FONTS = ROOT / "godot" / "assets" / "fonts"
FPS = 12
INK = (9, 8, 15)
AMBER = (240, 200, 130)

# (clip, first frame, last frame): the strongest second or two of each moment.
TRAILER = [("title", 40, 62), ("dossier", 50, 80), ("room", 15, 42), ("desktop", 50, 84), ("search_bar", 25, 52),
           ("names", 40, 72), ("playlist", 15, 40), ("clock", 30, 60), ("chase", 10, 36), ("arcade", 60, 100),
           ("mirror", 50, 84)]
SCENES = ["dossier", "room", "desktop", "search_bar", "names", "playlist", "arcade", "clock", "chase", "mirror"]
STILLS = {"dossier": 0.95, "room": 0.6, "desktop": 0.8, "search_bar": 0.9, "names": 0.9, "playlist": 0.5,
          "arcade": 0.82, "clock": 0.55, "chase": 0.3, "mirror": 0.95}


def frames(src: Path, clip: str) -> list[Path]:
    return sorted((src / clip).glob("*.png"))


def _sequence(paths: list[Path], tmp: str) -> str:
    for i, p in enumerate(paths):
        shutil.copy(p, Path(tmp) / f"{i:05d}.png")
    return str(Path(tmp) / "%05d.png")


def webp(paths: list[Path], target: Path, width: int = 960, quality: int = 62) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", _sequence(paths, tmp),
                        "-vf", f"scale={width}:-1:flags=lanczos,hqdn3d=3:2:5:4", "-c:v", "libwebp_anim",
                        "-quality", str(quality), "-compression_level", "6", "-loop", "0", str(target)], check=True)
    print(f"  {target.relative_to(ROOT)}  {target.stat().st_size / 1e6:.2f} MB")


def video(paths: list[Path], target: Path) -> None:
    """The trailer as a sharp MP4 (drag it into GitHub's README editor for an inline video)."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", _sequence(paths, tmp),
                        "-vf", "scale=1280:-2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", "-movflags",
                        "+faststart", str(target)], check=True)
    print(f"  {target.relative_to(ROOT)}  {target.stat().st_size / 1e6:.2f} MB")


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    found = sorted(FONTS.glob(f"{name}*.ttf"))
    return ImageFont.truetype(str(found[0]), size) if found else ImageFont.load_default()


def still(src: Path, clip: str, at: float) -> Image.Image:
    fs = frames(src, clip)
    return Image.open(fs[min(len(fs) - 1, int(len(fs) * at))]).convert("RGB")


def rounded(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def framed(img: Image.Image, width: int = 1100, glow: tuple = AMBER, pad: int = 36) -> Image.Image:
    """An image as a lit window: rounded corners, a thin warm border and a soft glow behind it."""
    img = img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)
    card = rounded(img, 16)
    canvas = Image.new("RGBA", (card.width + pad * 2, card.height + pad * 2), (0, 0, 0, 0))
    halo = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(halo).rounded_rectangle((pad - 6, pad - 6, pad + card.width + 6, pad + card.height + 6), 22,
                                           fill=(*glow, 110))
    canvas.alpha_composite(halo.filter(ImageFilter.GaussianBlur(18)))
    canvas.alpha_composite(card, (pad, pad))
    ImageDraw.Draw(canvas).rounded_rectangle((pad, pad, pad + card.width - 1, pad + card.height - 1), 16,
                                             outline=(*glow, 150), width=2)
    return canvas


def press_card(title_frame: Image.Image) -> Image.Image:
    """The Meta for Developers comment, framed on the game's own maze."""
    w, h = 1280, 640
    fw, fh = title_frame.size  # the lower part of the title screen: just the maze, no name
    bg = title_frame.crop((fw // 6, fh * 2 // 5, fw * 5 // 6, fh * 2 // 5 + fw * 2 // 6)).resize((w, h), Image.LANCZOS)
    bg = Image.blend(bg.filter(ImageFilter.GaussianBlur(2)), Image.new("RGB", (w, h), INK), 0.72).convert("RGBA")
    d = ImageDraw.Draw(bg)
    d.text((w // 2, 58), "PRAISED BY META FOR DEVELOPERS", font=font("Nunito", 26), fill=AMBER, anchor="mm")
    d.line((w // 2 - 220, 88, w // 2 + 220, 88), fill=(*AMBER, 140), width=1)
    shot = Image.open(ROOT / "docs" / "meta_1.jpeg").convert("RGB")
    card = framed(shot, width=860, glow=(120, 160, 255))
    bg.alpha_composite(card, ((w - card.width) // 2, 104))
    y = 104 + card.height + 6
    d.text((w // 2, y), "The official Meta for Developers account, replying on Reddit", font=font("Cormorant", 30),
           fill=(225, 220, 240), anchor="mm")
    d.text((w // 2, y + 42), "50,000+ views in 7 days  ·  r/Python  ·  r/MachineLearning  ·  r/gamedev",
           font=font("Nunito", 22), fill=(170, 165, 195), anchor="mm")
    return bg


def social_preview(title: Image.Image) -> Image.Image:
    """1280x640: the title screen, a tagline, and what makes it different."""
    w = title.width
    img = Image.blend(title.crop((0, 0, w, w // 2)).resize((1280, 640), Image.LANCZOS),
                      Image.new("RGB", (1280, 640), INK), 0.25)
    band = Image.new("RGBA", (1280, 120), (*INK, 215))
    img.paste(band, (0, 520), band)
    d = ImageDraw.Draw(img)
    d.text((640, 560), "A psychological horror game built from your own data", font=font("Cormorant", 38),
           fill=AMBER, anchor="mm")
    d.text((640, 603), "Godot  ·  local AI (Ollama)  ·  local voices  ·  nothing leaves your computer",
           font=font("Nunito", 22), fill=(190, 185, 210), anchor="mm")
    return img


def banner(title: Image.Image) -> Image.Image:
    w, h = title.size
    return title.crop((0, int(h * 0.02), w, int(h * 0.02) + int(w * 0.25))).resize((1280, 320), Image.LANCZOS)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    src = Path(sys.argv[1])
    if not shutil.which("ffmpeg"):
        print("ffmpeg isn't on PATH.")
        return 1
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    print(f"Writing media to {OUT.relative_to(ROOT)}")
    trailer = [f for clip, a, b in TRAILER if (src / clip).exists() for f in frames(src, clip)[a:b]]
    webp(trailer, OUT / "trailer.webp", width=960, quality=60)
    video(trailer, OUT / "trailer.mp4")
    for clip in SCENES:
        if (src / clip).exists():
            webp(frames(src, clip), OUT / f"scene_{clip}.webp", width=960, quality=58)
    for clip, at in STILLS.items():
        if (src / clip).exists():
            framed(still(src, clip, at)).save(OUT / f"{clip}.webp", quality=88)
    title = still(src, "title_clean" if (src / "title_clean").exists() else "title", 0.5)
    press_card(title).convert("RGB").save(OUT / "press.jpg", quality=92)
    social_preview(title).save(OUT / "social_preview.png", optimize=True)
    banner(title).save(OUT / "banner.jpg", quality=92)
    for card in src.glob("memory-card-*details.png"):
        framed(Image.open(card).convert("RGB"), width=800).save(OUT / "memory_card.webp", quality=90)
    total = sum(p.stat().st_size for p in OUT.iterdir()) / 1e6
    print(f"Done: {len(list(OUT.iterdir()))} files, {total:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

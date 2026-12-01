"""Turn a showcase recording into the README's media: a trailer GIF, scene GIFs, stills, a banner
and GitHub's social preview image.

    # 1. record (demo mode only: the persona is fictional, so everything is safe to publish)
    $env:MAZE_DEMO=1; $env:MAZE_SHOWCASE="C:/tmp/showcase"; godot --path godot
    # 2. build
    uv run tools/make_media.py C:/tmp/showcase

Needs ffmpeg on PATH (for GIFs) and Pillow (for stills, banner and preview).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "media"
FONTS = ROOT / "godot" / "assets" / "fonts"
FPS = 12
GIF_FPS = 10

# (clip, first frame, last frame) for the trailer: the strongest second or two of each moment.
TRAILER = [("title", 40, 62), ("dossier", 50, 80), ("room", 15, 40), ("desktop", 55, 84), ("search_bar", 25, 50),
           ("playlist", 15, 38), ("clock", 30, 58), ("chase", 10, 34), ("arcade", 60, 100), ("mirror", 55, 84)]
SCENE_GIFS = ["desktop", "clock", "search_bar", "playlist"]
STILLS = {"title": 0.85, "dossier": 0.95, "room": 0.6, "desktop": 0.8, "search_bar": 0.9, "names": 0.9,
          "playlist": 0.5, "arcade": 0.82, "clock": 0.55, "chase": 0.3, "mirror": 0.95}


def frames(src: Path, clip: str) -> list[Path]:
    return sorted((src / clip).glob("*.png"))


def gif(paths: list[Path], target: Path, width: int = 640, colors: int = 96) -> None:
    """A GIF with one shared palette (small, and no colour flicker between frames)."""
    with tempfile.TemporaryDirectory() as tmp:
        for i, p in enumerate(paths):
            shutil.copy(p, Path(tmp) / f"{i:05d}.png")
        pattern = str(Path(tmp) / "%05d.png")
        # denoise first: film grain and rain are random noise, and noise is what makes GIFs huge
        scale = f"fps={GIF_FPS},scale={width}:-1:flags=lanczos,hqdn3d=6:4:9:6"
        palette = str(Path(tmp) / "palette.png")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", pattern, "-vf",
                        f"{scale},palettegen=max_colors={colors}:stats_mode=full", palette], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", pattern, "-i", palette,
                        "-lavfi", f"{scale}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=5", str(target)],
                       check=True)
    print(f"  {target.relative_to(ROOT)}  {target.stat().st_size / 1e6:.1f} MB")


def video(paths: list[Path], target: Path) -> None:
    """The same trailer as a sharp MP4 (drag it into GitHub's README editor for an inline video)."""
    with tempfile.TemporaryDirectory() as tmp:
        for i, p in enumerate(paths):
            shutil.copy(p, Path(tmp) / f"{i:05d}.png")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i",
                        str(Path(tmp) / "%05d.png"), "-vf", "scale=1280:-2", "-c:v", "libx264", "-pix_fmt",
                        "yuv420p", "-crf", "23", "-movflags", "+faststart", str(target)], check=True)
    print(f"  {target.relative_to(ROOT)}  {target.stat().st_size / 1e6:.1f} MB")


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    found = sorted(FONTS.glob(f"{name}*.ttf"))
    return ImageFont.truetype(str(found[0]), size) if found else ImageFont.load_default()


def still(src: Path, clip: str, at: float) -> Image.Image:
    fs = frames(src, clip)
    return Image.open(fs[min(len(fs) - 1, int(len(fs) * at))]).convert("RGB")


def social_preview(title: Image.Image) -> Image.Image:
    """1280x640: the title screen, a tagline, and what makes it different."""
    w, h = title.size
    crop = title.crop((0, 0, w, w // 2)).resize((1280, 640), Image.LANCZOS)
    shade = Image.new("RGB", crop.size, (5, 4, 10))
    img = Image.blend(crop, shade, 0.25)
    draw = ImageDraw.Draw(img)
    band = Image.new("RGBA", (1280, 120), (5, 4, 10, 215))
    img.paste(band, (0, 520), band)
    draw.text((640, 560), "A psychological horror game built from your own data", font=font("Cormorant", 38),
              fill=(240, 215, 170), anchor="mm")
    draw.text((640, 603), "Godot  ·  local AI (Ollama)  ·  local voices  ·  nothing leaves your computer",
              font=font("Nunito", 22), fill=(190, 185, 210), anchor="mm")
    return img


def banner(title: Image.Image) -> Image.Image:
    w, h = title.size
    crop = title.crop((0, int(h * 0.02), w, int(h * 0.02) + int(w * 0.25)))
    return crop.resize((1280, 320), Image.LANCZOS)


def grid(src: Path, clips: list[str], cols: int = 3, cell: int = 420) -> Image.Image:
    rows = (len(clips) + cols - 1) // cols
    ch = cell * 9 // 16
    pad = 8
    sheet = Image.new("RGB", (cols * cell + (cols + 1) * pad, rows * ch + (rows + 1) * pad), (10, 9, 16))
    for i, clip in enumerate(clips):
        im = still(src, clip, STILLS[clip]).resize((cell, ch), Image.LANCZOS)
        sheet.paste(im, (pad + (i % cols) * (cell + pad), pad + (i // cols) * (ch + pad)))
    return sheet


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    src = Path(sys.argv[1])
    if not shutil.which("ffmpeg"):
        print("ffmpeg isn't on PATH.")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"Writing media to {OUT.relative_to(ROOT)}")
    trailer = [f for clip, a, b in TRAILER if (src / clip).exists() for f in frames(src, clip)[a:b]]
    gif(trailer, OUT / "trailer.gif", width=640)
    video(trailer, OUT / "trailer.mp4")
    for clip in SCENE_GIFS:
        if (src / clip).exists():
            gif(frames(src, clip)[::2], OUT / f"scene_{clip}.gif", width=480, colors=64)
    for clip, at in STILLS.items():
        if (src / clip).exists():
            still(src, clip, at).resize((1280, 720), Image.LANCZOS).save(OUT / f"{clip}.jpg", quality=88)
    title = still(src, "title_clean" if (src / "title_clean").exists() else "title", 0.5)
    social_preview(title).save(OUT / "social_preview.png", optimize=True)
    banner(title).save(OUT / "banner.jpg", quality=90)
    grid(src, [c for c in ("desktop", "search_bar", "names", "playlist", "arcade", "clock", "chase", "mirror",
                           "room") if (src / c).exists()]).save(OUT / "scenes_grid.jpg", quality=86)
    for card in src.glob("memory-card-*details.png"):
        shutil.copy(card, OUT / "memory_card.png")
    total = sum(p.stat().st_size for p in OUT.iterdir()) / 1e6
    print(f"Done: {len(list(OUT.iterdir()))} files, {total:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

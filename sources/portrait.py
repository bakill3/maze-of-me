"""A moody pixel-art portrait made from the player's Google profile picture.

The picture is shrunk to 32x32, desaturated and darkened a little, cut down to
about six colours, then blown back up 4x with hard edges. The result goes to
portrait.png (gitignored). The source URL's hash is stored inside the PNG, so we
only download again when the picture changes.
"""

from __future__ import annotations

import hashlib
import io
import logging
import re
from pathlib import Path

import requests
from PIL import Image, ImageEnhance, ImageOps
from PIL.PngImagePlugin import PngInfo

from config import Config
from utils.logs import describe

log = logging.getLogger(__name__)

PORTRAIT_PATH = Config.ROOT / "portrait.png"
SIZE = 32
SCALE = 4
COLOURS = 6


def _hash(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def _stored_hash(path: Path) -> str:
    try:
        with Image.open(path) as img:
            return img.text.get("source", "")  # type: ignore[attr-defined]
    except (OSError, AttributeError):
        return ""


def pixelate(img: Image.Image) -> Image.Image:
    """Turn any picture into the 128x128, six-colour pixel portrait."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    img = ImageOps.fit(img, (SIZE, SIZE), method=Image.Resampling.LANCZOS)
    img = ImageEnhance.Color(img).enhance(0.55)  # muted colours
    img = ImageEnhance.Contrast(img).enhance(1.25)
    img = ImageEnhance.Brightness(img).enhance(0.85)  # a little darker: it's a maze, not a selfie
    img = img.quantize(colors=COLOURS, method=Image.Quantize.MEDIANCUT).convert("RGB")
    return img.resize((SIZE * SCALE, SIZE * SCALE), Image.Resampling.NEAREST)


def update_portrait(url: str, path: Path | None = None, get=requests.get) -> Path | None:
    """Make (or keep) the portrait for this picture URL. Returns its path, or None if there isn't one."""
    path = path or PORTRAIT_PATH
    if not url:
        return None
    digest = _hash(url)
    if path.exists() and _stored_hash(path) == digest:
        return path
    # Google picture URLs end in "=s96-c" (96px); ask for a bigger one so the crop has detail.
    big = re.sub(r"=s\d+(-c)?$", "=s256-c", url)
    try:
        resp = get(big, timeout=15)
        resp.raise_for_status()
        with Image.open(io.BytesIO(resp.content)) as img:
            art = pixelate(img)
        meta = PngInfo()
        meta.add_text("source", digest)
        art.save(path, format="PNG", pnginfo=meta)
    except Exception as exc:  # noqa: BLE001 - a missing portrait is fine, a crash isn't
        log.warning("Couldn't make the pixel portrait: %s", describe(exc))
        return path if path.exists() else None
    return path

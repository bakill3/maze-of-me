"""Install the 0x72 Dungeon Tileset II art into the Godot project.

1. Download 0x72_DungeonTilesetII_v1.7.zip from https://0x72.itch.io/dungeontileset-ii (free, CC0).
2. Run:  uv run tools/install_art.py            (looks in your Downloads folder)
   or:   uv run tools/install_art.py path/to/the.zip

The game picks the new art up automatically the next time Godot opens the project.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "godot" / "assets" / "dungeon"
FRAMES = DEST / "frames"


def find_zip() -> Path | None:
    downloads = Path.home() / "Downloads"
    candidates = sorted(downloads.glob("*DungeonTileset*II*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


def install(zip_path: Path, dest: Path = DEST) -> int:
    frames = dest / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            if info.is_dir() or "__MACOSX" in name:
                continue
            base = name.rsplit("/", 1)[-1]
            if not base or ".." in base:
                continue  # never write outside the destination folder
            if "/frames/" in f"/{name}" and base.lower().endswith(".png"):
                (frames / base).write_bytes(z.read(info))
                count += 1
            elif base.lower().endswith(".txt") or base.lower() in {"license", "readme"}:
                (dest / f"0x72_{base}").write_bytes(z.read(info))
    (dest / "CREDITS.txt").write_text(
        "Art: 16x16 DungeonTileset II by 0x72 (https://0x72.itch.io/dungeontileset-ii), CC0.\n",
        encoding="utf-8",
    )
    return count


def main() -> None:
    zip_path = Path(sys.argv[1]) if len(sys.argv) > 1 else find_zip()
    if not zip_path or not zip_path.exists():
        print("Couldn't find the zip. Download it from https://0x72.itch.io/dungeontileset-ii, then run:\n"
              "  uv run tools/install_art.py path/to/0x72_DungeonTilesetII_v1.7.zip")
        sys.exit(1)
    count = install(zip_path)
    if count == 0:
        print(f"No frames found in {zip_path.name}. Is it the right file?")
        sys.exit(1)
    print(f"Installed {count} sprites into {FRAMES}. Open the project in Godot to see them.")


if __name__ == "__main__":
    main()

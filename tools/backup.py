"""Copy the project to ../maze-of-me-backups/<name>, skipping large or regenerable folders.

Usage: uv run python backup.py <project_dir> <name>
"""
import shutil
import sys
from pathlib import Path

project = Path(sys.argv[1]).resolve()
name = sys.argv[2]
dest = project.parent / "maze-of-me-backups" / name
if dest.exists():
    sys.exit(f"Backup already exists: {dest}")

SKIP_DIRS = {".godot", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "audio_cache"}
SKIP_GLOBS = ("0x72_*.zip", "*DungeonTileset*.zip")
SKIP_PATHS = {project / "models" / "kokoro", project / "godot" / "assets" / "dungeon"}


def ignore(folder: str, names: list[str]) -> set[str]:
    here = Path(folder)
    return {n for n in names if n in SKIP_DIRS or (here / n) in SKIP_PATHS
            or any(Path(n).match(g) for g in SKIP_GLOBS)}


shutil.copytree(project, dest, ignore=ignore)
files = sum(1 for p in dest.rglob("*") if p.is_file())
size = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file())
print(f"{dest}\n{files} files, {size / 1e6:.1f} MB")

"""Build a playable Windows folder: build/MazeOfMe/

  MazeOfMe.exe        the game (Godot export)
  brain/brain.exe     the Python brain (PyInstaller), started by the game
  data/               your data, created on first run (profile, saves, logins, voices)

It needs two things this script won't download for you:
  1. Godot's export templates for your Godot version
     (Godot editor > Editor > Manage Export Templates > Download and Install).
  2. PyInstaller:  uv add --dev pyinstaller

Ollama and its model are not bundled (5+ GB): the game's first-run screen sets them up.

Run:  uv run tools/build_windows.py
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "MazeOfMe"
COPY_TO_DATA = ["main_music.mp3", ".env.example"]  # never your Google secret: copy it yourself
COPY_TO_ROOT = ["LICENSE", "CREDITS.md", "README.md"]


def find_godot() -> str | None:
    if os.getenv("GODOT_BIN"):
        return os.environ["GODOT_BIN"]
    for name in ("godot", "godot4"):
        if shutil.which(name):
            return shutil.which(name)
    for folder in (Path.home() / "Desktop", Path.home() / "Downloads"):
        found = sorted(p for p in folder.glob("Godot_v4*_win64.exe") if "console" not in p.name.lower())
        if found:
            return str(found[-1])
    return None


def godot_version(godot: str) -> str:
    out = subprocess.run([godot, "--version"], capture_output=True, text=True, timeout=60).stdout
    match = re.match(r"(\d+\.\d+(?:\.\d+)?)\.(\w+)", out.strip())
    return f"{match.group(1)}.{match.group(2)}" if match else ""


def templates_present(version: str) -> bool:
    folder = Path(os.environ.get("APPDATA", "")) / "Godot" / "export_templates" / version
    return (folder / "windows_release_x86_64.exe").is_file()


def main() -> int:
    godot = find_godot()
    if not godot:
        print("Godot not found. Set GODOT_BIN to your Godot 4 executable.")
        return 1
    version = godot_version(godot)
    missing = []
    if not templates_present(version):
        missing.append(f"Godot export templates for {version or 'your Godot version'} "
                       "(Godot editor > Editor > Manage Export Templates > Download and Install)")
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        missing.append("PyInstaller (run: uv add --dev pyinstaller)")
    if missing:
        print("Can't build yet. Missing:\n" + "\n".join(f"  - {m}" for m in missing))
        return 1

    OUT.mkdir(parents=True, exist_ok=True)
    print("Building the brain (PyInstaller)...")
    subprocess.run([
        sys.executable, "-m", "PyInstaller", str(ROOT / "server.py"), "--name", "brain", "--onedir", "--noconfirm",
        "--distpath", str(OUT), "--workpath", str(ROOT / "build" / "pyinstaller"), "--specpath",
        str(ROOT / "build"), "--collect-all", "kokoro_onnx", "--collect-all", "espeakng_loader",
        "--collect-all", "language_tags", "--collect-all", "yt_dlp", "--hidden-import", "onnxruntime",
    ], check=True, cwd=ROOT)

    print("Exporting the game (Godot)...")
    subprocess.run([godot, "--headless", "--path", str(ROOT / "godot"), "--export-release", "Windows Desktop",
                    str(OUT / "MazeOfMe.exe")], check=True)

    data = OUT / "data"
    data.mkdir(exist_ok=True)
    for name in COPY_TO_DATA:
        if (ROOT / name).is_file():
            shutil.copy2(ROOT / name, data / name)
    for name in COPY_TO_ROOT:
        if (ROOT / name).is_file():
            shutil.copy2(ROOT / name, OUT / name)
    print(f"Done: {OUT}\nBefore the first run, copy .env.example to data/.env and fill it in (and put "
          "google_client_secret.json in data/ if you use Google).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

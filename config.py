"""All settings in one place. Values come from the environment or a local .env file."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

CODE_ROOT = Path(__file__).resolve().parent
# Demo mode: play as Alex, a fictional person (demo/persona.json). No logins, no local sources,
# nothing about you is read; everything is kept in demo/home/. Every README screenshot uses it.
DEMO = os.environ.get("MAZE_DEMO", "").strip().lower() in {"1", "true", "yes", "on"}
DEMO_PERSONA = CODE_ROOT / "demo" / "persona.json"

# Where your data lives: next to the code when you run from source, or MAZE_HOME (set by the
# packaged Windows build, which keeps the program and your data in separate folders).
if os.environ.get("MAZE_HOME"):
    ROOT = Path(os.environ["MAZE_HOME"]).resolve()
elif DEMO:
    ROOT = CODE_ROOT / "demo" / "home"
else:
    ROOT = CODE_ROOT
if DEMO:
    os.environ["BROWSER_HISTORY"] = "false"  # never your real browser or game library in a demo
    os.environ["LOCAL_GAMES"] = "false"
else:
    load_dotenv(ROOT / ".env")


def seed_demo_home(home: Path = ROOT) -> None:
    """Give demo mode its fictional profile (once; later journeys keep their saves)."""
    import json

    home.mkdir(parents=True, exist_ok=True)
    profile = home / "user_profile.json"
    if not profile.exists():
        persona = json.loads(DEMO_PERSONA.read_text(encoding="utf-8"))
        profile.write_text(json.dumps({k: v for k, v in persona.items() if not k.startswith("_")},
                                      ensure_ascii=False, indent=2), encoding="utf-8")
    face = CODE_ROOT / "demo" / "portrait.png"
    if face.exists() and not (home / "portrait.png").exists():
        import shutil

        shutil.copy(face, home / "portrait.png")  # a drawn figure, not a photo of anyone


if DEMO:
    seed_demo_home()


def _flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    ROOT = ROOT
    CODE_ROOT = CODE_ROOT
    DEMO = DEMO
    PROFILE_PATH = ROOT / "user_profile.json"
    TOKENS_DIR = ROOT / ".tokens"
    LOG_PATH = ROOT / "mazeofme.log"
    AUDIO_CACHE = ROOT / "audio_cache"
    MAIN_MUSIC = CODE_ROOT / "main_music.mp3"
    LOCAL_FFMPEG_DIR = CODE_ROOT / "ffmpeg" / "bin"

    # OAuth: both providers redirect to a small local server on this address.
    OAUTH_HOST = os.getenv("OAUTH_HOST", "127.0.0.1")
    OAUTH_PORT = int(os.getenv("OAUTH_PORT", "8888"))

    GOOGLE_CLIENT_SECRETS_FILE = ROOT / os.getenv(
        "GOOGLE_CLIENT_SECRETS_FILE", "google_client_secret.json"
    )
    # Gmail is a "restricted" Google scope: only you and your test users can grant it
    # unless the app passes Google's security review. Off by default.
    GOOGLE_ENABLE_GMAIL = _flag("GOOGLE_ENABLE_GMAIL", False)

    SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "")
    SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "")

    # Re-fetch Google/Spotify data when it is older than this (uses saved tokens, no login).
    PROFILE_MAX_AGE_HOURS = float(os.getenv("PROFILE_MAX_AGE_HOURS", "24"))

    OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:8b")
    LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "120"))

    MUSIC_ENABLED = _flag("MUSIC_ENABLED", True)

import random
from datetime import date
from pathlib import Path

import pytest

from llm.client import LLMError
from player.data import PlayerData

TODAY = date(2026, 3, 10)

SAMPLE_PROFILE = {
    "google": {
        "profile": {"name": "Ada Lovelace", "given_name": "Ada"},
        "calendar_events": [
            {"summary": "Dentist", "start": "2026-03-12T10:00:00Z"},
            {"summary": "Old event", "start": "2026-01-01"},
        ],
        "liked_videos": [{"title": "How engines think", "channel": "Babbage TV"}],
        "youtube_channels": ["Poetry Hour"],
        "contacts": [
            {"name": "Charles", "birthday": {"month": 3, "day": 15}},
            {"name": "Mary", "birthday": None},
        ],
        "tasks": ["Finish the notes"],
        "gmail_subjects": ["Your analytical engine order"],
    },
    "spotify": {
        "top_tracks": [
            {"id": "t1", "name": "Happy Song", "artists": ["Joy Band"]},
            {"id": "t2", "name": "Sad Song", "artists": ["Blue Band"]},
        ],
        "top_artists": ["Joy Band"],
        "genres": ["synthpop"],
        "playlists": ["Night drive"],
        "liked_tracks": ["Sad Song"],
        "track_moods": {"t1": "happy", "t2": "sad"},
    },
}


class FakeLLM:
    """Stands in for Ollama. Give it canned replies, or make it fail."""

    def __init__(self, replies=None, fail=False):
        self.replies = list(replies or [])
        self.fail = fail
        self.calls = []

    def stream_text(self, system, user, temperature=0.85, max_tokens=200, should_abort=None):
        """Streams a reply word by word: the next canned {"reply": ...} or {"text": ...}, else a default."""
        self.calls.append({"system": system, "user": user, "schema": None})
        if self.fail:
            raise LLMError("server down")
        nxt = self.replies.pop(0) if self.replies else {}
        text = nxt.get("text") or nxt.get("reply") or "I remember you. You used to sing in the car."
        for word in text.split(" "):
            if should_abort and should_abort():
                from llm.client import Aborted
                raise Aborted("stepped aside")
            yield word + " "

    def chat_json(self, system, user, schema, temperature=0.9, max_tokens=600):
        self.calls.append({"system": system, "user": user, "schema": schema})
        if self.fail:
            raise LLMError("server down")
        if self.replies:
            return self.replies.pop(0)
        props = schema.get("properties", {})
        if "moods" in props:
            return {"moods": ["neutral"] * props["moods"]["minItems"]}
        if "reply" in props:
            return {"reply": "I remember you."}
        if "ending" in props:
            return {"title": "Fake End", "ending": "word " * 60}
        return {
            "title": "The Fake Room",
            "description": "You step into a room that smells of rain and old paper, "
                           "and somewhere a song you know is playing softly.",
            "npc_name": "The Tester",
            "npc_greeting": "Hello there.",
            "item": "a brass key",
            "item_memory": "It is warm.",
        }


@pytest.fixture(autouse=True)
def no_local_sources(monkeypatch):
    """Tests must never read the real browser history or Steam library on this machine."""
    monkeypatch.setenv("BROWSER_HISTORY", "false")
    monkeypatch.setenv("LOCAL_GAMES", "false")
    monkeypatch.delenv("MAZE_DEBUG_LOGS", raising=False)


@pytest.fixture(autouse=True)
def isolate_real_files(tmp_path, monkeypatch):
    """Every path that holds the player's real data points into a temp folder during tests.

    A test once called code that saves the profile and overwrote the real user_profile.json.
    This makes that impossible, whatever a test calls.
    """
    from config import Config

    sandbox = tmp_path / "player_files"
    sandbox.mkdir()
    monkeypatch.setattr(Config, "PROFILE_PATH", sandbox / "user_profile.json")
    monkeypatch.setattr(Config, "TOKENS_DIR", sandbox / ".tokens")
    monkeypatch.setattr(Config, "LOG_PATH", sandbox / "mazeofme.log")
    monkeypatch.setattr(Config, "AUDIO_CACHE", sandbox / "audio_cache")
    import server
    import sources.portrait

    monkeypatch.setattr(server, "RUN_PATH", sandbox / "run_save.json")
    monkeypatch.setattr(server, "JOURNAL_PATH", sandbox / "journal.json")
    monkeypatch.setattr(server, "SETTINGS_PATH", sandbox / "settings.json")
    monkeypatch.setattr(sources.portrait, "PORTRAIT_PATH", sandbox / "portrait.png")


REAL_FILES = ["user_profile.json", "run_save.json", "portrait.png", "journal.json", "settings.json",
              ".tokens/google.json", ".tokens/spotify.json"]


@pytest.fixture(autouse=True, scope="session")
def real_files_untouched():
    """Belt and braces: fail the run if any real data file changed while tests ran."""
    import hashlib

    root = Path(__file__).resolve().parent.parent

    def snapshot():
        out = {}
        for name in REAL_FILES:
            p = root / name
            out[name] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
        return out

    before = snapshot()
    yield
    changed = [name for name, digest in snapshot().items() if digest != before[name]]
    assert not changed, f"Tests modified real player files: {changed}"


@pytest.fixture
def data():
    return PlayerData.from_profile(SAMPLE_PROFILE)


@pytest.fixture
def rng():
    return random.Random(1234)

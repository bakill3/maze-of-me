"""Music selection, OAuth callback and profile sync, all without network access."""

import random
import threading
import time
import urllib.request
from datetime import UTC, datetime, timedelta

import pytest

from audio.player import pick_track
from oauth.callback import OAuthError, wait_for_code
from oauth.sync import is_stale, sync_profile
from player.data import Track

TRACKS = [Track("a", "Up", ("X",)), Track("b", "Down", ("Y",)), Track("c", "Mid", ("Z",))]
MOODS = {"a": "happy", "b": "sad", "c": "neutral"}


def test_pick_track_matches_mood():
    rng = random.Random(0)
    assert all(pick_track("sad", TRACKS, MOODS, rng).id == "b" for _ in range(10))


def test_pick_track_avoids_recent_when_possible():
    rng = random.Random(0)
    picks = {pick_track("angry", TRACKS, MOODS, rng, avoid={"a", "b"}).id for _ in range(10)}
    assert picks == {"c"}


def test_pick_track_with_nothing():
    assert pick_track("happy", [], {}, random.Random(0)) is None


def _hit_later(url):
    def go():
        time.sleep(0.3)
        try:
            urllib.request.urlopen(url, timeout=5).read()
        except Exception:
            pass
    threading.Thread(target=go, daemon=True).start()


@pytest.fixture
def no_browser(monkeypatch):
    monkeypatch.setattr("webbrowser.open", lambda *a, **k: True)


def test_callback_receives_code(no_browser):
    _hit_later("http://127.0.0.1:8791/cb?code=abc&state=s1")
    code = wait_for_code("http://auth", host="127.0.0.1", port=8791, path="/cb", state="s1",
                         timeout=5)
    assert code == "abc"


def test_callback_rejects_wrong_state(no_browser):
    _hit_later("http://127.0.0.1:8792/cb?code=abc&state=evil")
    with pytest.raises(OAuthError):
        wait_for_code("http://auth", host="127.0.0.1", port=8792, path="/cb", state="s1",
                      timeout=5)


def test_callback_falls_back_to_pasted_url(no_browser):
    code = wait_for_code(
        "http://auth", host="127.0.0.1", port=8793, path="/cb", state="s1", timeout=0.1,
        ask_for_url=lambda _: "http://127.0.0.1:8793/cb?code=pasted&state=s1",
    )
    assert code == "pasted"


def test_is_stale():
    now = datetime(2026, 3, 10, 12, tzinfo=UTC)
    fresh = {"fetched_at": (now - timedelta(hours=1)).isoformat()}
    old = {"fetched_at": (now - timedelta(hours=30)).isoformat()}
    assert not is_stale(fresh, 24, now)
    assert is_stale(old, 24, now)
    assert is_stale({}, 24, now) and is_stale(None, 24, now)


class FakeCollector:
    def __init__(self, configured=True, saved=False, data=None):
        self.configured, self.saved, self.data = configured, saved, data or {}
        self.logged_in = False

    def is_configured(self):
        return self.configured

    def load_saved(self):
        return self.saved

    def login(self):
        self.logged_in = True

    def fetch(self):
        return dict(self.data, fetched_at=datetime.now(UTC).isoformat())


def test_sync_logs_in_when_confirmed(tmp_path):
    google = FakeCollector(data={"profile": {"given_name": "Ada"}})
    profile = sync_profile(say=lambda m: None, confirm=lambda q: True,
                           path=tmp_path / "p.json", providers=[("google", "Google", google)])
    assert google.logged_in
    assert profile["google"]["profile"]["given_name"] == "Ada"
    assert (tmp_path / "p.json").exists()


def test_sync_skips_unconfigured_and_declined(tmp_path):
    messages = []
    profile = sync_profile(
        say=messages.append, confirm=lambda q: False, path=tmp_path / "p.json",
        providers=[("google", "Google", FakeCollector(configured=False)),
                   ("spotify", "Spotify", FakeCollector())],
    )
    assert profile == {}
    assert any("isn't set up" in m for m in messages)


def test_sync_refreshes_quietly_and_keeps_song_moods(tmp_path):
    import json

    path = tmp_path / "p.json"
    path.write_text(json.dumps({"spotify": {
        "fetched_at": "2020-01-01T00:00:00+00:00",
        "track_moods": {"keep": "sad", "gone": "happy"},
    }}), encoding="utf-8")
    spotify = FakeCollector(saved=True, data={"top_tracks": [{"id": "keep"}]})
    profile = sync_profile(say=lambda m: None, confirm=lambda q: pytest.fail("asked to log in"),
                           path=path, providers=[("spotify", "Spotify", spotify)])
    assert profile["spotify"]["track_moods"] == {"keep": "sad"}

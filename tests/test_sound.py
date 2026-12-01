"""Phase 6: songs are fetched by the brain and played by the game; synthesized layers and loops exist."""

import threading
import wave
from pathlib import Path

import numpy as np
from conftest import FakeLLM

from audio.player import MusicPlayer
from player.data import Track

SFX = Path(__file__).resolve().parent.parent / "godot" / "assets" / "sfx"
TRACKS = [Track("a", "Song A", ("X",)), Track("b", "Song B", ("Y",))]


def wait_idle(player: MusicPlayer) -> None:
    player._executor.submit(lambda: None).result(timeout=5)


def test_the_brain_fetches_and_the_game_is_told_where_the_file_is(tmp_path):
    def fetch(track: Track) -> Path:
        f = tmp_path / f"{track.id}.mp3"
        f.write_bytes(b"ID3")
        return f

    player = MusicPlayer(tmp_path, download=fetch)
    assert player.now() == {"id": 0, "path": None}
    player.play_mood("happy", TRACKS, {"a": "happy"})
    wait_idle(player)
    now = player.now()
    assert now["id"] == 1 and now["path"].endswith("a.mp3")


def test_a_slow_download_never_replaces_a_newer_song(tmp_path):
    release = threading.Event()

    def fetch(track: Track) -> Path:
        if track.id == "a":
            release.wait(5)  # the first room's song is slow...
        return tmp_path / f"{track.id}.mp3"

    player = MusicPlayer(tmp_path, download=fetch)
    player.rng.seed(1)
    player.play_mood("happy", TRACKS, {"a": "happy", "b": "sad"})
    player.play_mood("sad", TRACKS, {"a": "happy", "b": "sad"})  # ...and the player has moved on
    release.set()
    wait_idle(player)
    assert player.now()["path"].endswith("b.mp3")


def test_failed_downloads_leave_the_room_to_its_ambience(tmp_path):
    def fetch(track: Track) -> Path:
        raise OSError("offline")

    player = MusicPlayer(tmp_path, download=fetch)
    player.play_mood("happy", TRACKS, {})
    wait_idle(player)
    assert player.now()["path"] is None


def test_music_off(tmp_path):
    player = MusicPlayer(tmp_path, enabled=False)
    assert player.status == "Music off." and not player.can_stream
    player.play_mood("happy", TRACKS, {})
    assert player.now()["path"] is None


def test_brain_reports_the_current_song(tmp_path, monkeypatch):
    import server

    monkeypatch.setattr(server, "RUN_PATH", tmp_path / "run.json")
    brain = server.Brain(sync=False, music=False, client=FakeLLM(), voices=False)
    assert brain.music_now({}) == {"id": 0, "path": None}
    assert ("GET", "/music") in server.ROUTES


def test_synthesized_layers_and_loops_exist():
    names = ["stem_pulse", "stem_tension", "crackle", "hum_child", "hum_archivist", "hum_shadow",
             "shadow_breath", "ui_move", "ui_select", "ui_back"] + [f"step_{k}_{i}" for k in ("soft", "wood")
                                                                    for i in range(4)]
    for name in names:
        with wave.open(str(SFX / f"{name}.wav"), "rb") as w:
            frames = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        assert frames.size > 0 and np.abs(frames).max() > 1000, name


def test_loops_wrap_without_a_click():
    for name in ["stem_pulse", "stem_tension", "crackle", "hum_child", "shadow_breath"]:
        with wave.open(str(SFX / f"{name}.wav"), "rb") as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32767
        jump = abs(x[0] - x[-1])
        typical = np.median(np.abs(np.diff(x))) * 20 + 0.02
        assert jump < typical, f"{name}: {jump:.3f}"

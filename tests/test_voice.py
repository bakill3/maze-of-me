"""Voice module tests. They never load the real Kokoro model: a fake stands in for it."""

import threading
import wave

import numpy as np
import pytest

from voice import tts
from voice.tts import (
    SAMPLE_RATE,
    VoiceBox,
    add_echo,
    normalize_loudness,
    pitch_shift,
    prepare_text,
    speaker_config,
    write_wav,
)


class FakeKokoro:
    """Returns a 220 Hz tone whose length depends on text length and speed."""

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail
        self.lock = threading.Lock()

    def create(self, text, voice, speed=1.0, lang="en-us"):
        with self.lock:
            self.calls.append({"text": text, "voice": voice, "speed": speed, "lang": lang})
        if self.fail:
            raise RuntimeError("onnxruntime exploded")
        seconds = 0.05 * len(text) / speed
        t = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
        return (0.5 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), SAMPLE_RATE


@pytest.fixture
def model_dir(tmp_path):
    d = tmp_path / "models"
    d.mkdir()
    (d / tts.MODEL_FILE).write_bytes(b"x")
    (d / tts.VOICES_FILE).write_bytes(b"x")
    return d


@pytest.fixture
def fake():
    return FakeKokoro()


@pytest.fixture
def box(tmp_path, model_dir, fake):
    return VoiceBox(enabled=True, model_dir=model_dir, cache_dir=tmp_path / "cache", kokoro_factory=lambda m, v: fake)


def dominant_freq(audio):
    spectrum = np.abs(np.fft.rfft(audio))
    return np.argmax(spectrum) * SAMPLE_RATE / len(audio)


# --- text ---


def test_prepare_text_strips_markdown_and_whitespace():
    assert prepare_text("  **Hello**   _there_\n\n# friend `x`  ") == "Hello there friend x"
    assert prepare_text("See [the door](http://x.y) now.") == "See the door now."


def test_prepare_text_empty():
    assert prepare_text("") == ""
    assert prepare_text(None) == ""
    assert prepare_text(" *** \n ") == ""


def test_prepare_text_caps_at_sentence_end():
    text = "This is a sentence. " * 40
    out = prepare_text(text)
    assert len(out) <= tts.MAX_CHARS
    assert out.endswith(".")
    assert out.count("This is a sentence.") == len(out.split(". "))


def test_prepare_text_caps_without_punctuation():
    out = prepare_text("word " * 200)
    assert len(out) <= tts.MAX_CHARS + 1
    assert out.endswith("word.")


# --- speakers ---


def test_unknown_speaker_falls_back_to_narrator():
    assert speaker_config("ghost")[0] == "narrator"
    assert speaker_config("")[0] == "narrator"
    assert speaker_config("SHADOW")[0] == "shadow"


def test_env_override(monkeypatch):
    monkeypatch.setenv("VOICE_ARCHIVIST", "bf_isabella")
    assert speaker_config("archivist")[1]["voice"] == "bf_isabella"
    assert tts.SPEAKERS["archivist"]["voice"] != "bf_isabella"  # table itself untouched


def test_all_speakers_have_full_config():
    for name in ("narrator", "child", "archivist", "shadow"):
        cfg = tts.SPEAKERS[name]
        assert {"voice", "speed", "pitch", "echo"} <= cfg.keys()


# --- audio ---


def test_pitch_shift_down_three_semitones():
    t = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    tone = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    out = pitch_shift(tone, -3)
    assert out.dtype == np.float32
    assert np.all(np.isfinite(out)) and np.max(np.abs(out)) <= 0.51
    assert len(out) == pytest.approx(len(tone) * 2 ** (3 / 12), rel=0.01)
    assert dominant_freq(out) == pytest.approx(440 * 2 ** (-3 / 12), rel=0.02)


def test_pitch_shift_up_and_zero():
    t = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    tone = (0.5 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)
    assert pitch_shift(tone, 0) is not None and len(pitch_shift(tone, 0)) == len(tone)
    up = pitch_shift(tone, 2)
    assert np.all(np.isfinite(up))
    assert dominant_freq(up) == pytest.approx(300 * 2 ** (2 / 12), rel=0.02)


def test_echo_adds_tail_and_stays_finite():
    impulse = np.zeros(1000, dtype=np.float32)
    impulse[0] = 1.0
    out = add_echo(impulse, 0.3)
    assert len(out) > len(impulse)
    assert np.all(np.isfinite(out))
    assert np.abs(out[int(0.075 * SAMPLE_RATE) :]).max() > 0  # a reflection exists
    assert np.array_equal(add_echo(impulse, 0), impulse)


def test_write_wav_is_pcm16_mono(tmp_path):
    path = tmp_path / "x.wav"
    duration = write_wav(path, np.full(SAMPLE_RATE // 2, 3.0, dtype=np.float32))  # clipping input
    assert duration == pytest.approx(0.5)
    with wave.open(str(path), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype()) == (1, 2, SAMPLE_RATE, "NONE")
        frames = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    assert frames.max() <= 32767 and frames.max() > 30000
    assert path.read_bytes()[20:22] == b"\x01\x00"  # WAVE_FORMAT_PCM


# --- the box ---


def test_speak_writes_wav_and_caches(box, fake):
    assert box.status() == "Voices not loaded yet."
    first = box.speak("You wake in a hallway.", "narrator")
    assert first and first["path"].endswith(".wav") and first["duration"] > 0
    assert box.ready and box.status() == "Voices ready."
    second = box.speak("You wake in a hallway.", "narrator")
    assert second == first
    assert len(fake.calls) == 1  # second call came from the cache
    other = box.speak("You wake in a hallway.", "child")
    assert other["path"] != first["path"]
    assert len(fake.calls) == 2


def test_speak_cache_key_ignores_markdown_noise(box, fake):
    a = box.speak("Hello  there.", "archivist")
    b = box.speak("**Hello** there.", "archivist")
    assert a["path"] == b["path"] and len(fake.calls) == 1


def test_speaker_settings_reach_kokoro(box, fake):
    box.speak("Behind you.", "shadow")
    box.speak("Shelf four.", "archivist")
    box.speak("Hi!", "nobody")
    shadow, archivist, unknown = fake.calls
    assert shadow["voice"] == tts.SPEAKERS["shadow"]["voice"]
    # pitch -3 is compensated by synthesizing faster than the configured speed
    assert shadow["speed"] > tts.SPEAKERS["shadow"]["speed"]
    assert archivist["lang"] == "en-gb"
    assert unknown["voice"] == tts.SPEAKERS["narrator"]["voice"]


def test_shadow_duration_is_natural(box):
    # Pitch shifting stretches audio; speed compensation should keep length close to the configured tempo.
    text = "Finally. I have been standing behind you for years."
    res = box.speak(text, "shadow")
    expected = 0.05 * len(text) / tts.SPEAKERS["shadow"]["speed"] + 0.33  # + echo tail
    assert res["duration"] == pytest.approx(expected, rel=0.05)


def test_empty_text_returns_none(box, fake):
    assert box.speak("   ", "narrator") is None
    assert box.speak("***", "narrator") is None
    assert fake.calls == []


def test_disabled_mode(tmp_path, model_dir, fake):
    box = VoiceBox(enabled=False, model_dir=model_dir, cache_dir=tmp_path / "c", kokoro_factory=lambda m, v: fake)
    box.prepare()
    assert not box.ready
    assert box.speak("Hello.", "narrator") is None
    assert "Voices off" in box.status() and "VOICES" in box.status()
    assert fake.calls == []


def test_missing_model_without_download(tmp_path, fake):
    box = VoiceBox(enabled=True, model_dir=tmp_path / "none", cache_dir=tmp_path / "c",
                   kokoro_factory=lambda m, v: fake, download=False)
    box.prepare()
    assert not box.ready
    assert box.status().startswith("Voices off:")
    assert box.speak("Hello.", "narrator") is None


def test_load_failure_is_reported_not_raised(tmp_path, model_dir):
    def broken(m, v):
        raise RuntimeError("ONNXRuntimeError: bad model")

    box = VoiceBox(enabled=True, model_dir=model_dir, cache_dir=tmp_path / "c", kokoro_factory=broken)
    assert box.speak("Hello.", "narrator") is None
    assert "bad model" in box.status()


def test_synthesis_failure_returns_none(tmp_path, model_dir):
    fake = FakeKokoro(fail=True)
    box = VoiceBox(enabled=True, model_dir=model_dir, cache_dir=tmp_path / "c", kokoro_factory=lambda m, v: fake)
    assert box.speak("Hello.", "narrator") is None
    assert box.ready  # the model loaded; just this line failed


def test_prepare_is_idempotent(tmp_path, model_dir, fake):
    loads = []

    def factory(m, v):
        loads.append(m)
        return fake

    box = VoiceBox(enabled=True, model_dir=model_dir, cache_dir=tmp_path / "c", kokoro_factory=factory)
    box.prepare()
    box.prepare()
    assert len(loads) == 1 and box.ready


def test_download_streams_to_part_then_renames(tmp_path, fake, monkeypatch):
    import requests

    seen = []

    class Resp:
        def __init__(self, url):
            seen.append(url)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            pass

        def iter_content(self, chunk_size):
            yield b"a" * 4096

    monkeypatch.setattr(requests, "get", lambda url, **kw: Resp(url))
    d = tmp_path / "m"
    box = VoiceBox(enabled=True, model_dir=d, cache_dir=tmp_path / "c", kokoro_factory=lambda m, v: fake)
    box.prepare()
    assert box.ready
    assert sorted(p.name for p in d.iterdir()) == sorted([tts.MODEL_FILE, tts.VOICES_FILE])
    assert all(u.startswith(tts.RELEASE_URL) for u in seen) and len(seen) == 2


def test_download_failure_reported(tmp_path, fake, monkeypatch):
    import requests

    def boom(url, **kw):
        raise requests.ConnectionError("no internet")

    monkeypatch.setattr(requests, "get", boom)
    box = VoiceBox(enabled=True, model_dir=tmp_path / "m", cache_dir=tmp_path / "c", kokoro_factory=lambda m, v: fake)
    box.prepare()
    assert not box.ready and "no internet" in box.status()
    assert box.speak("Hello.", "narrator") is None


def test_cache_trim_keeps_newest(box, fake):
    for i in range(6):
        box.speak(f"Line number {i}.", "narrator")
    box._trim_cache(keep=3)
    assert len(list(box.cache_dir.glob("*.wav"))) == 3


def test_concurrent_speak_is_serialized(box, fake):
    active = {"now": 0, "max": 0}
    original = fake.create

    def tracking_create(*a, **kw):
        active["now"] += 1
        active["max"] = max(active["max"], active["now"])
        try:
            return original(*a, **kw)
        finally:
            active["now"] -= 1

    fake.create = tracking_create
    box.prepare()
    results = []
    threads = [threading.Thread(target=lambda i=i: results.append(box.speak(f"Line {i % 3}.", "child")))
               for i in range(9)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert all(results) and len(results) == 9
    assert active["max"] == 1
    assert len(fake.calls) == 3  # duplicates served from cache


def test_voices_are_levelled_to_the_same_loudness():
    quiet = np.sin(np.linspace(0, 400, SAMPLE_RATE)).astype(np.float32) * 0.08  # within the 4x boost
    loud = np.sin(np.linspace(0, 400, SAMPLE_RATE)).astype(np.float32) * 0.6
    rms = [float(np.sqrt(np.mean(normalize_loudness(x) ** 2))) for x in (quiet, loud)]
    assert rms[0] == pytest.approx(rms[1], rel=0.05)
    silent = np.zeros(100, dtype=np.float32)
    assert not normalize_loudness(silent).any()
    whisper = np.full(1000, 0.0005, dtype=np.float32)  # below the voiced threshold: left alone
    assert normalize_loudness(whisper).max() == pytest.approx(0.0005)

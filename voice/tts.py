"""Text to speech for the game's characters, using Kokoro (kokoro-onnx) running locally.

    box = VoiceBox()                  # cheap; nothing is loaded yet
    box.prepare()                     # downloads the model if missing, then loads it (call from a thread)
    box.speak("Hello.", "narrator")   # -> {"path": ".../audio_cache/voice/<hash>.wav", "duration": 0.8} or None

speak() never raises: if voices are disabled or broken it returns None and status() says why.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from config import Config
from utils.logs import describe

log = logging.getLogger("voice")

SAMPLE_RATE = 24000  # Kokoro v1.0 output rate

# --- Settings (env overrides; config already loaded .env) -------------------------------------------------------


def _flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


VOICES_ENABLED = _flag("VOICES", True)
MODEL_DIR = Path(os.getenv("VOICE_MODEL_DIR", str(Config.CODE_ROOT / "models" / "kokoro")))
CACHE_DIR = Config.AUDIO_CACHE / "voice"
CACHE_MAX_FILES = 200
MAX_CHARS = 400

RELEASE_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
MODEL_FILE = "kokoro-v1.0.onnx"  # full precision; int8 (92 MB) exists but sounds slightly rougher
VOICES_FILE = "voices-v1.0.bin"
# Expected sizes (bytes) from the GitHub release, used for progress when the server sends no Content-Length.
FILE_SIZES = {MODEL_FILE: 325_532_387, VOICES_FILE: 28_214_398}

# --- Who sounds like what --------------------------------------------------------------------------------------
# voice: Kokoro voice id (a*/b* = American/British, f/m = female/male)
# speed: perceived tempo (1.0 = Kokoro default); pitch is compensated so this stays true after shifting
# pitch: semitones (+ higher, - lower), done by resampling
# echo:  wet level of a short, quiet multi-tap echo (0 = dry)
SPEAKERS: dict[str, dict[str, Any]] = {
    # Kokoro's best-rated voice (grade A): warm, intimate, natural. Slowed a little so it feels unhurried.
    "narrator": {"voice": "af_heart", "speed": 0.92, "pitch": 0.0, "echo": 0.0},
    # Bright, expressive young-sounding voice (A-), nudged up and quicker so it reads as a child.
    "child": {"voice": "af_bella", "speed": 1.08, "pitch": 2.0, "echo": 0.0},
    # Crisp British female: measured and precise, clearly different from the American narrator.
    "archivist": {"voice": "bf_emma", "speed": 0.95, "pitch": 0.0, "echo": 0.0},
    # Low American male, slowed, pitched down 3 semitones and given a faint echo: you, but darker.
    "shadow": {"voice": "am_michael", "speed": 0.88, "pitch": -3.0, "echo": 0.22},
    # Whispers in the dark: your own facts, read slowly, low, from far away.
    "whisper": {"voice": "af_nicole", "speed": 0.8, "pitch": -2.0, "echo": 0.45},
}
DEFAULT_SPEAKER = "narrator"


def speaker_config(speaker: str) -> tuple[str, dict[str, Any]]:
    """Resolve a speaker name (unknown -> narrator) and apply any VOICE_<SPEAKER>=voicename override."""
    name = (speaker or "").strip().lower()
    if name not in SPEAKERS:
        name = DEFAULT_SPEAKER
    cfg = dict(SPEAKERS[name])
    override = os.getenv(f"VOICE_{name.upper()}", "").strip()
    if override:
        cfg["voice"] = override
    return name, cfg


# --- Text ------------------------------------------------------------------------------------------------------

_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_MARKUP = re.compile(r"[*_`#~|<>\[\]{}\\]+")


def prepare_text(text: str | None, max_chars: int = MAX_CHARS) -> str:
    """Strip markdown, collapse whitespace and cap the length at a sentence end. May return ''."""
    if not text:
        return ""
    text = _LINK.sub(r"\1", str(text))
    text = _MARKUP.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_chars:
        return text
    head = text[:max_chars]
    ends = [m.end() for m in re.finditer(r"[.!?…](?=\s|$)", head)]
    if ends and ends[-1] >= max_chars // 3:
        return head[: ends[-1]].strip()
    cut = head.rsplit(" ", 1)[0] if " " in head else head
    return cut.rstrip(",;:- ") + "."


# --- Audio -----------------------------------------------------------------------------------------------------


def pitch_shift(audio: np.ndarray, semitones: float) -> np.ndarray:
    """Shift pitch by resampling. Duration scales by 2**(-semitones/12) (the caller compensates with speed)."""
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    if not semitones or audio.size < 2:
        return audio
    ratio = 2.0 ** (semitones / 12.0)
    if ratio > 1.0:
        # Going up squeezes the spectrum upward: low-pass first so nothing folds back above Nyquist.
        spectrum = np.fft.rfft(audio)
        spectrum[int(len(spectrum) / ratio) :] = 0
        audio = np.fft.irfft(spectrum, n=audio.size).astype(np.float32)
    new_len = max(2, int(round(audio.size / ratio)))
    positions = np.arange(new_len, dtype=np.float64) * ratio
    return np.interp(positions, np.arange(audio.size), audio).astype(np.float32)


def add_echo(audio: np.ndarray, wet: float, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """A few quiet, decaying reflections (a small dark room), with a softened tail."""
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    if wet <= 0 or audio.size == 0:
        return audio
    taps = [(0.075, 1.0), (0.150, 0.6), (0.240, 0.35), (0.330, 0.18)]
    tail = int(taps[-1][0] * sample_rate)
    out = np.concatenate([audio, np.zeros(tail, dtype=np.float32)])
    # Reflections lose their highs: low-pass the wet signal.
    wet_sig = _one_pole_lowpass(audio, 0.35)
    for delay, gain in taps:
        offset = int(delay * sample_rate)
        out[offset : offset + wet_sig.size] += wet * gain * wet_sig
    return out


def _one_pole_lowpass(audio: np.ndarray, alpha: float) -> np.ndarray:
    """Approximates y[n] = y[n-1] + alpha * (x[n] - y[n-1]) with a truncated FIR (fast, numpy only)."""
    kernel = alpha * (1 - alpha) ** np.arange(24, dtype=np.float32)
    return np.convolve(audio, kernel / kernel.sum(), mode="full")[: audio.size].astype(np.float32)


def normalize_loudness(audio: np.ndarray, target_rms: float = 0.1, max_gain: float = 4.0) -> np.ndarray:
    """Bring every voice to the same loudness (about -20 dBFS over the spoken parts), so a quiet
    character and a loud one sit together in the mix. Silence doesn't count towards the level."""
    audio = np.nan_to_num(np.asarray(audio, dtype=np.float32).reshape(-1))
    voiced = audio[np.abs(audio) > 0.01]
    if voiced.size == 0:
        return audio
    rms = float(np.sqrt(np.mean(voiced.astype(np.float64) ** 2)))
    return (audio * min(max_gain, target_rms / max(rms, 1e-6))).astype(np.float32)


def write_wav(path: Path, audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> float:
    """Write 16-bit PCM mono WAV atomically. Returns the duration in seconds."""
    audio = np.nan_to_num(np.asarray(audio, dtype=np.float32).reshape(-1))
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak > 0.98:
        audio = audio * (0.98 / peak)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
    with wave.open(str(tmp), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm.tobytes())
    os.replace(tmp, path)
    return pcm.size / sample_rate


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wav:
        return wav.getnframes() / float(wav.getframerate())


# --- The voice box ---------------------------------------------------------------------------------------------


def voice_threads() -> int:
    """CPU threads for speech. Kept low on purpose: the AI's sampling also runs on the CPU,
    and an unlimited voice engine once made replies take 27 s instead of 3."""
    try:
        return max(1, int(os.getenv("VOICE_THREADS", "")))
    except ValueError:
        return max(2, (os.cpu_count() or 4) // 4)


def _default_factory(model_path: str, voices_path: str) -> Any:
    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    options = ort.SessionOptions()
    options.intra_op_num_threads = voice_threads()
    options.inter_op_num_threads = 1
    providers = [os.getenv("ONNX_PROVIDER", "CPUExecutionProvider")]
    session = ort.InferenceSession(model_path, sess_options=options, providers=providers)
    return Kokoro.from_session(session, voices_path)


class VoiceBox:
    """Lazy, thread-safe Kokoro wrapper with a WAV cache."""

    def __init__(
        self,
        enabled: bool | None = None,
        model_dir: Path | str | None = None,
        cache_dir: Path | str | None = None,
        kokoro_factory: Callable[[str, str], Any] | None = None,
        download: bool = True,
    ):
        self.enabled = VOICES_ENABLED if enabled is None else enabled
        self.model_dir = Path(model_dir) if model_dir else MODEL_DIR
        self.cache_dir = Path(cache_dir) if cache_dir else CACHE_DIR
        self._factory = kokoro_factory or _default_factory
        self._download_allowed = download
        self._kokoro: Any = None
        self._state = "idle"  # idle | downloading | loading | ready | failed
        self._reason = ""
        self._progress = 0.0
        self._prepare_lock = threading.Lock()
        self._synth_lock = threading.Lock()
        self._bg_lock = threading.Lock()
        self._bg: threading.Thread | None = None

    # -- status

    @property
    def ready(self) -> bool:
        return self.enabled and self._state == "ready"

    def status(self) -> str:
        if not self.enabled:
            return "Voices off: disabled in settings (VOICES=false)."
        if self._state == "ready":
            return "Voices ready."
        if self._state == "downloading":
            return f"Voices downloading ({int(self._progress * 100)}%)..."
        if self._state == "loading":
            return "Voices loading..."
        if self._state == "failed":
            return f"Voices off: {self._reason}"
        return "Voices not loaded yet."

    # -- setup

    def _paths(self) -> tuple[Path, Path]:
        return self.model_dir / MODEL_FILE, self.model_dir / VOICES_FILE

    def files_present(self) -> bool:
        return all(p.is_file() and p.stat().st_size > 0 for p in self._paths())

    def prepare(self) -> None:
        """Download (if needed) and load the model. Idempotent, thread-safe, never raises."""
        if not self.enabled:
            return
        with self._prepare_lock:
            if self._state == "ready":
                return
            try:
                if not self.files_present():
                    if not self._download_allowed:
                        raise RuntimeError(f"model files missing in {self.model_dir}")
                    self._state = "downloading"
                    self._download_all()
                self._state = "loading"
                model, voices = self._paths()
                started = time.perf_counter()
                self._kokoro = self._factory(str(model), str(voices))
                log.info("Kokoro loaded in %.1fs", time.perf_counter() - started)
                self._state = "ready"
                self._reason = ""
            except Exception as exc:  # noqa: BLE001 - voices are optional, never take the game down
                self._kokoro = None
                self._state = "failed"
                self._reason = _describe(exc)
                log.warning("Voices unavailable: %s", describe(exc))

    def prepare_in_background(self) -> None:
        """Start prepare() on a daemon thread (no-op if already running or ready)."""
        with self._bg_lock:
            if not self.enabled or self._state == "ready" or (self._bg and self._bg.is_alive()):
                return
            self._bg = threading.Thread(target=self.prepare, name="voice-prepare", daemon=True)
            self._bg.start()

    def _download_all(self) -> None:
        import requests

        self.model_dir.mkdir(parents=True, exist_ok=True)
        missing = [name for name, p in zip((MODEL_FILE, VOICES_FILE), self._paths(), strict=True) if not p.is_file()]
        total = sum(FILE_SIZES[n] for n in missing) or 1
        done = 0
        self._progress = 0.0
        for name in missing:
            target = self.model_dir / name
            part = target.with_suffix(target.suffix + ".part")
            log.info("Downloading %s ...", name)
            with requests.get(f"{RELEASE_URL}/{name}", stream=True, timeout=(10, 60)) as resp:
                resp.raise_for_status()
                with open(part, "wb") as fh:
                    for chunk in resp.iter_content(chunk_size=1 << 20):
                        fh.write(chunk)
                        done += len(chunk)
                        self._progress = min(done / total, 0.99)
            if part.stat().st_size < 1000:
                raise RuntimeError(f"download of {name} looks broken")
            os.replace(part, target)
        self._progress = 1.0

    # -- speaking

    def speak(self, text: str, speaker: str = DEFAULT_SPEAKER) -> dict | None:
        """Synthesize (or fetch from cache) a line. Returns {"path", "duration"} or None. Never raises."""
        try:
            return self._speak(text, speaker)
        except Exception as exc:  # noqa: BLE001
            log.warning("Voice synthesis failed: %s", describe(exc))
            return None

    def cache_path(self, text: str, speaker: str) -> Path:
        name, cfg = speaker_config(speaker)
        key = json.dumps({"s": name, "t": text, "c": cfg, "m": MODEL_FILE, "v": 1}, sort_keys=True)
        return self.cache_dir / f"{hashlib.sha1(key.encode('utf-8')).hexdigest()[:20]}.wav"

    def _speak(self, text: str, speaker: str) -> dict | None:
        if not self.enabled:
            return None
        clean = prepare_text(text)
        if not clean:
            return None
        name, cfg = speaker_config(speaker)
        path = self.cache_path(clean, name)
        if path.is_file():
            try:
                os.utime(path)  # keep recently used lines at the front of the cache
            except OSError:
                pass
            return {"path": str(path.resolve()), "duration": round(wav_duration(path), 3)}

        if not self.ready:
            # Only kick off setup from here once; after a failure, retrying is up to an explicit prepare().
            if self._state == "idle":
                if self.files_present():
                    self.prepare()  # files already on disk: loading only takes a second
                else:
                    self.prepare_in_background()  # never block an HTTP request on a 350 MB download
            if not self.ready:
                return None

        with self._synth_lock:
            if path.is_file():  # another thread made it while we waited
                return {"path": str(path.resolve()), "duration": round(wav_duration(path), 3)}
            started = time.perf_counter()
            audio = normalize_loudness(self._render(clean, cfg))
            duration = write_wav(path, audio)
            log.info("Voice %s (%s): %.2fs audio in %.2fs", name, cfg["voice"], duration, time.perf_counter() - started)
        self._trim_cache()
        return {"path": str(path.resolve()), "duration": round(duration, 3)}

    def _render(self, text: str, cfg: dict[str, Any]) -> np.ndarray:
        voice = str(cfg["voice"])
        pitch = float(cfg.get("pitch", 0.0))
        # Resampling changes duration by 1/ratio; synthesize faster/slower so the final tempo matches cfg["speed"].
        speed = min(max(float(cfg.get("speed", 1.0)) * 2.0 ** (-pitch / 12.0), 0.5), 2.0)
        lang = "en-gb" if voice.startswith("b") else "en-us"
        audio, rate = self._kokoro.create(text, voice=voice, speed=speed, lang=lang)
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        if rate != SAMPLE_RATE:
            raise RuntimeError(f"unexpected sample rate {rate}")
        audio = pitch_shift(audio, pitch)
        audio = add_echo(audio, float(cfg.get("echo", 0.0)))
        return audio

    def _trim_cache(self, keep: int = CACHE_MAX_FILES) -> None:
        try:
            files = sorted(self.cache_dir.glob("*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in files[keep:]:
                old.unlink(missing_ok=True)
        except OSError as exc:
            log.debug("Cache trim skipped: %s", exc)


def _describe(exc: BaseException) -> str:
    """A short reason for the in-game status line (shown to the player, never logged)."""
    text = str(exc).strip().splitlines()[0] if str(exc).strip() else ""
    return f"{type(exc).__name__}: {text}"[:200] if text else type(exc).__name__

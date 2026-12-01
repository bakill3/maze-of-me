"""The game's brain: a small local HTTP server the Godot game talks to.

Run it by hand with `uv run server.py` (the Godot game also starts it for you).
It only listens on 127.0.0.1, so nothing outside this computer can reach it.

Speed rules (the player should almost never wait):
- Anything the player is waiting on runs in PRIORITY.foreground(). Background work
  (pre-rendering voices, drafting the ending) waits for idle moments and steps aside.
- Conversations stream: each sentence is sent (with its voice) as soon as it's ready.
- The ending is drafted while the player walks to the heart.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import random
import re
import subprocess
import threading
import uuid
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import requests

from audio.player import MusicPlayer
from config import Config
from llm.client import PRIORITY, Aborted, OllamaClient, pick_model
from llm.narrator import Narrator
from oauth.google import GoogleCollector
from oauth.spotify import SpotifyCollector
from oauth.sync import sync_profile
from player.data import PlayerData
from story.plan import CHARACTER_IDS
from story.run import ENDINGS, INTERVIEW_QUESTIONS, REMARKS, Run
from utils.json_io import load_json, save_json
from utils.logs import debug_enabled, describe
from utils.logs import setup as setup_logging

log = logging.getLogger("server")

# Demo mode listens on its own port, so a demo game can never talk to your real brain (or vice versa).
PORT = int(os.getenv("MAZE_PORT", "8766" if Config.DEMO else "8765"))
# If another program already uses the port, the brain moves to the next one (the game looks there too).
PORTS = [PORT] if os.getenv("MAZE_PORT") else [PORT, PORT + 10, PORT + 20]
APP = "maze-of-me"  # every answer says so, so the game never mistakes another server for the brain
RUN_PATH = Config.ROOT / "run_save.json"
JOURNAL_PATH = Config.ROOT / "journal.json"
SETTINGS_PATH = Config.ROOT / "settings.json"
PREFERRED_MODELS = [Config.OLLAMA_MODEL, "qwen3:8b", "gemma3:4b"]
MODEL_SIZES_GB = {"qwen3:8b": 5.2, "gemma3:4b": 3.3}
BIG_MODEL_VRAM_GB = 8  # below this, the smaller model runs better


def gpu_memory_gb() -> float | None:
    """Total memory of the first NVIDIA GPU, or None if unknown (no NVIDIA card, no driver tool)."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=4, check=True).stdout
        return round(int(out.strip().splitlines()[0]) / 1024, 1)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def recommended_model(vram_gb: float | None) -> str:
    return "qwen3:8b" if vram_gb is not None and vram_gb >= BIG_MODEL_VRAM_GB else "gemma3:4b"
INTERVIEW_MAX_AGE = timedelta(days=3)  # ask the door questions again after this long
SENTENCE_END = re.compile(r"[.!?…][\"”’')]*(?=\s)")
SOURCES = ("google", "spotify", "browser", "games", "interview")
DEFAULT_SETTINGS = {
    "model": "",
    "story_mode": False,
    "consent_seen": False,  # the data screen is shown before the first journey
    "sources": {},  # source -> bool; missing means "use the default" (env flags for local sources)
}
# What "Forget everything" removes. Paths are resolved at call time so tests can sandbox them.
FORGET_REVOKE_LINKS = {
    "google": "https://myaccount.google.com/connections",
    "spotify": "https://www.spotify.com/account/apps/",
}
MAX_TALK_JOBS = 12


def _voice_box():
    """The voice module is optional: the game works silently without it."""
    try:
        from voice.tts import VoiceBox
    except Exception as exc:  # noqa: BLE001 - missing package, broken install...
        log.info("Voices unavailable: %s", describe(exc))
        return None
    try:
        return VoiceBox()
    except Exception as exc:  # noqa: BLE001
        log.warning("Voices failed to start: %s", describe(exc))
        return None


class TalkJob:
    """One streamed reply. A reader thread turns AI text into clean sentences; a voice thread
    speaks them in order. The game polls for sentences as they become ready."""

    def __init__(self, brain: Brain, cid: str, text: str, voice: bool = True):
        self.id = uuid.uuid4().hex[:12]
        self.voice = voice  # the player can switch spoken lines off; then don't render them
        self.brain, self.cid, self.text = brain, cid, text
        self.sentences: list[dict] = []
        self.result: dict | None = None
        self.error: str | None = None
        self._spoken = queue.Queue()
        self._voiced_all = threading.Event()
        self._lock = threading.Lock()

    def start(self) -> None:
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._voice, daemon=True).start()

    @property
    def done(self) -> bool:
        return (self.result is not None or self.error is not None) and self._voiced_all.is_set()

    def poll(self, since: int) -> dict:
        with self._lock:
            out = {"sentences": self.sentences[since:], "done": self.done}
        if out["done"]:
            out["result"] = self.result
            if self.error:
                out["error"] = self.error
        return out

    def _read(self) -> None:
        brain = self.brain
        try:
            with PRIORITY.foreground(), brain.lock:
                run = brain._need_run()
                ctx = run.talk_prepare(self.cid, self.text, plain=True)
                if ctx["help"] and run.accept_sentence(ctx, ctx["help"]):
                    self._spoken.put(ctx["sentences"][-1])  # a plain answer first, instantly
                buffer = ""
                for piece in brain.narrator.stream(ctx["system"], ctx["user"], temperature=0.85, max_tokens=160):
                    buffer += piece
                    while (m := SENTENCE_END.search(buffer)) is not None:
                        sentence, buffer = buffer[: m.end()], buffer[m.end():]
                        if run.accept_sentence(ctx, sentence):
                            self._spoken.put(ctx["sentences"][-1])
                if buffer.strip() and run.accept_sentence(ctx, buffer):
                    self._spoken.put(ctx["sentences"][-1])
                result = run.talk_finish(ctx, brain.narrator)
                if ctx.get("fallback"):
                    self._spoken.put(result["reply"])
                brain.save()
                self.result = result
        except Exception as exc:  # noqa: BLE001 - report to the game, never crash the thread
            log.warning("Talk failed: %s", describe(exc))
            self.error = str(exc)
        finally:
            self._spoken.put(None)

    def _voice(self) -> None:
        voices = self.brain.voices if self.voice else None
        while (text := self._spoken.get()) is not None:
            voice = None
            if voices and getattr(voices, "ready", False):
                with PRIORITY.foreground():
                    try:
                        voice = voices.speak(text, self.cid)
                    except Exception as exc:  # noqa: BLE001
                        log.warning("Voice failed: %s", describe(exc))
            with self._lock:
                self.sentences.append({"text": text, "voice": voice})
        self._voiced_all.set()


class Brain:
    """Everything the server knows. One instance, shared by all requests."""

    def __init__(self, sync: bool = True, music: bool = True, client=None, voices: bool = True):
        self.lock = threading.RLock()
        self.profile: dict = {}
        self.settings = {**DEFAULT_SETTINGS, **(load_json(SETTINGS_PATH, default={}) or {})}
        self._apply_source_flags()
        if sync:
            providers = [(k, label, cls()) for k, label, cls in
                         (("google", "Google", GoogleCollector), ("spotify", "Spotify", SpotifyCollector))
                         if self.source_enabled(k)]
            self.profile = sync_profile(say=log.info, confirm=lambda _q: True, providers=providers)
        else:  # no syncing (demo mode, tests): use the profile already on disk, as it is
            self.profile = load_json(Config.PROFILE_PATH, default={}) or {}
        self.data = PlayerData.from_profile(self.visible_profile())
        if client is None:
            preferred = [self.settings["model"]] if self.settings.get("model") else []
            model = pick_model(Config.OLLAMA_HOST, preferred + PREFERRED_MODELS) or Config.OLLAMA_MODEL
            self.client = OllamaClient(Config.OLLAMA_HOST, model, Config.LLM_TIMEOUT)
            ready, self.ai_message = self.client.status()
        else:
            self.client, ready, self.ai_message = client, True, "test client"
        self.narrator = Narrator(self.client if ready else None)
        self.music = MusicPlayer(Config.AUDIO_CACHE, enabled=music and Config.MUSIC_ENABLED,
                                 ffmpeg_dir=Config.LOCAL_FFMPEG_DIR)
        self.voices = _voice_box() if voices else None
        Run.archived = None
        self.run: Run | None = Run.load(RUN_PATH)
        self.archived_save = Run.archived.name if Run.archived else ""
        self.talks: dict[str, TalkJob] = {}
        self._guidance_voiced: tuple[str, str] | None = None
        self._pull: dict = {"state": "idle"}  # first-run model download through Ollama
        self._vram: float | None | str = "unknown"
        self._run_generation = 0  # bumps with every new journey; stale background work stops
        self._drafting: threading.Thread | None = None
        if ready and client is None:
            threading.Thread(target=self._prepare_ai, daemon=True).start()
        if self.voices:
            threading.Thread(target=self._prepare_voices, daemon=True).start()
        self._maybe_draft_ending()

    # ------------------------------------------------------------------ data sources
    def source_enabled(self, key: str) -> bool:
        chosen = (self.settings.get("sources") or {}).get(key)
        if chosen is not None:
            return bool(chosen)
        if Config.DEMO:
            return True  # the persona's browser and games are as fictional as the rest of it
        if key == "browser":
            return os.getenv("BROWSER_HISTORY", "").strip().lower() in {"1", "true", "yes", "on"}
        if key == "games":
            return os.getenv("LOCAL_GAMES", "true").strip().lower() in {"1", "true", "yes", "on"}
        return True

    def _apply_source_flags(self) -> None:
        """Local sources read env flags; the player's choice on the data screen wins."""
        if Config.DEMO:
            return  # demo mode keeps both switched off: nothing on this computer is ever read
        os.environ["BROWSER_HISTORY"] = "true" if self.source_enabled("browser") else "false"
        os.environ["LOCAL_GAMES"] = "true" if self.source_enabled("games") else "false"

    def visible_profile(self) -> dict:
        """The profile minus any source the player switched off."""
        return {k: v for k, v in self.profile.items() if k not in SOURCES or self.source_enabled(k)}

    # ------------------------------------------------------------------ background work
    def _prepare_ai(self) -> None:
        self.client.warm_up()
        missing = [t for t in self.data.tracks if t.id not in self.data.track_moods]
        if missing:
            PRIORITY.wait_until_idle()
            moods = self.narrator.classify_tracks([t.label for t in missing])
            if moods:
                self.data.track_moods.update({t.id: m for t, m in zip(missing, moods, strict=True)})
                self.profile.setdefault("spotify", {})["track_moods"] = self.data.track_moods
                save_json(Config.PROFILE_PATH, self.profile)

    def _prepare_voices(self) -> None:
        try:
            self.voices.prepare()
        except Exception as exc:  # noqa: BLE001
            log.warning("Voice preparation failed: %s", describe(exc))
            return
        if self.run:
            self._pre_voice(self.run)

    def _pre_voice(self, run: Run) -> None:
        """Speak the lines we already know (room descriptions, greetings) in idle moments.
        The player's requests always go first: before each line we wait until nothing is waiting."""
        if not (self.voices and getattr(self.voices, "ready", False)):
            return
        generation = self._run_generation

        def work() -> None:
            lines = [(run.character_info(c)["opening_line"], c) for c in CHARACTER_IDS]
            lines += [(run.plan["premise"], "narrator")]
            lines += [(r["description"], "narrator") for r in run.plan["rooms"]]
            lines += [(text, "narrator") for text in REMARKS.values()]
            for text, speaker in lines:
                PRIORITY.wait_until_idle()
                if generation != self._run_generation:
                    return  # a new journey started: these lines are no longer needed
                try:
                    self.voices.speak(text, speaker)
                except Exception as exc:  # noqa: BLE001
                    log.warning("Pre-voicing failed: %s", describe(exc))
                    return

        threading.Thread(target=work, daemon=True).start()

    def _pre_voice_guidance(self) -> None:
        """Voice the plain "how to move on" line ahead of time, so when the player asks, the first
        sentence of the answer is spoken at once instead of after ~3 s of voice rendering."""
        run = self.run
        if not (run and self.voices and getattr(self.voices, "ready", False)) or run.ending:
            return
        speaker = CHARACTER_IDS[min(run.stage, 3) - 1]
        key = (run.guidance(), speaker)
        if key == self._guidance_voiced:
            return
        self._guidance_voiced = key
        generation = self._run_generation

        def work() -> None:
            PRIORITY.wait_until_idle()
            if generation != self._run_generation:
                return
            try:
                self.voices.speak(*key)
            except Exception as exc:  # noqa: BLE001
                log.warning("Pre-voicing failed: %s", describe(exc))

        threading.Thread(target=work, daemon=True).start()

    def _maybe_draft_ending(self) -> None:
        """Once every lock is open, write the ending in the background so it's ready at the heart."""
        run = self.run
        if (run is None or run.ending or run.ending_draft or run.stage < 4 or not self.narrator.online
                or (self._drafting and self._drafting.is_alive())):
            return
        generation = self._run_generation

        def work() -> None:
            for _attempt in range(6):
                PRIORITY.wait_until_idle()
                if generation != self._run_generation:
                    return
                try:
                    draft = run.draft_ending(self.narrator, should_abort=PRIORITY.busy)
                except Aborted:
                    continue  # the player needed the AI; try again when they're done
                with self.lock:
                    if draft and generation == self._run_generation:
                        self.save()
                return

        self._drafting = threading.Thread(target=work, daemon=True)
        self._drafting.start()

    def save(self) -> None:
        if self.run:
            self.run.save(RUN_PATH)

    # ------------------------------------------------------------------ endpoints
    def health(self, _body: dict) -> dict:
        return {
            "ok": True,
            "app": APP,
            "ai": self.narrator.online,
            "ai_message": self.ai_message,
            "ai_status": self._ai_status(),
            "player": self.data.name,
            "sources": {key: bool(self.profile.get(key)) for key in ("google", "spotify", "browser", "games")},
            "music": self.music.status,
            "voices": self.voices.status() if self.voices else "Voices off.",
            "voices_ready": bool(self.voices and getattr(self.voices, "ready", False)),
            "has_save": bool(self.run and not self.run.ending),
            "archived_save": self.archived_save,
            "consent_seen": bool(self.settings.get("consent_seen")),
            "story_mode": bool(self.settings.get("story_mode")),
            "data_sources": self.data_sources({}),
            "demo": Config.DEMO,
        }

    def data_sources(self, _body: dict) -> dict:
        """Each source: is it on, does it have data, and what it reads (in plain words)."""
        reads = {
            "google": "Your first name and photo, your calendar (last and next 30 days), liked YouTube "
                      "videos and subscriptions, contact names and birthdays, open tasks.",
            "spotify": "Your top songs and artists (recent and all-time), genres, playlist names, liked and "
                       "recently played songs, and the hours you listen.",
            "browser": "Your most-visited sites, YouTube watch history, recent searches (sensitive topics "
                       "removed) and when you browse. Never full addresses. Read on this computer only.",
            "games": "How long you've played each Steam game, and which Epic games are installed. Read on "
                     "this computer only.",
            "interview": "Your answers to the door's three questions.",
        }
        connected = {"google": bool(self.profile.get("google")), "spotify": bool(self.profile.get("spotify")),
                     "browser": bool(self.profile.get("browser")), "games": bool(self.profile.get("games")),
                     "interview": bool(self.profile.get("interview"))}
        return {k: {"enabled": self.source_enabled(k), "has_data": connected[k], "reads": reads[k]}
                for k in SOURCES}

    def available_models(self) -> list[str]:
        host = getattr(self.client, "host", Config.OLLAMA_HOST)
        try:
            resp = requests.get(f"{host}/api/tags", timeout=2)
            resp.raise_for_status()
            return [m.get("name", "") for m in resp.json().get("models", [])]
        except requests.RequestException:
            return []

    def _ai_status(self) -> dict:
        """What's wrong with the AI, if anything, in a form the game can explain."""
        if self.narrator.online:
            return {"state": "ready", "model": getattr(self.client, "model", "")}
        host = getattr(self.client, "host", Config.OLLAMA_HOST)
        try:
            resp = requests.get(f"{host}/api/tags", timeout=2)
            resp.raise_for_status()
            models = [m.get("name", "") for m in resp.json().get("models", [])]
        except requests.RequestException:
            return {"state": "not_running", "fix": "Install or start Ollama (https://ollama.com)."}
        return {"state": "no_model", "installed": models,
                "fix": "Run:  ollama pull qwen3:8b   (or on smaller GPUs:  ollama pull gemma3:4b)"}

    # ------------------------------------------------------------------ first-run setup
    def setup_status(self, _query: dict) -> dict:
        """Everything the first-run screen needs: is the AI ready, which model fits this PC, and how
        the model and voice downloads are going."""
        if self._vram == "unknown":
            self._vram = gpu_memory_gb()
        model = recommended_model(self._vram if isinstance(self._vram, float) else None)
        voices = {"state": "off", "progress": 0.0, "status": "Voices off."}
        if self.voices:
            voices = {"state": getattr(self.voices, "_state", "idle"), "status": self.voices.status(),
                      "progress": round(float(getattr(self.voices, "_progress", 0.0)), 3)}
        return {"ai": self._ai_status(), "recommended": model, "size_gb": MODEL_SIZES_GB.get(model, 0),
                "vram_gb": self._vram if isinstance(self._vram, float) else None, "pull": dict(self._pull),
                "voices": voices}

    def setup_pull(self, body: dict) -> dict:
        """Download a story model through the local Ollama (it fetches from its own library)."""
        model = str(body.get("model") or "")
        if model not in MODEL_SIZES_GB:
            raise ValueError("unknown model")
        if self._pull.get("state") == "pulling":
            return dict(self._pull)
        self._pull = {"state": "pulling", "model": model, "progress": 0.0, "status": "starting"}
        threading.Thread(target=self._pull_model, args=(model,), daemon=True).start()
        return dict(self._pull)

    def _pull_model(self, model: str) -> None:
        host = getattr(self.client, "host", Config.OLLAMA_HOST)
        try:
            with requests.post(f"{host}/api/pull", json={"name": model, "stream": True}, stream=True,
                               timeout=(5, 120)) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    msg = json.loads(line)
                    if msg.get("error"):
                        raise RuntimeError(msg["error"])
                    total, done = msg.get("total") or 0, msg.get("completed") or 0
                    self._pull.update(status=str(msg.get("status", ""))[:60],
                                      progress=round(done / total, 3) if total else self._pull.get("progress", 0))
            self._use_model(model)
            self._pull = {"state": "done", "model": model, "progress": 1.0, "status": "ready"}
        except Exception as exc:  # noqa: BLE001 - offline, Ollama stopped, disk full...
            log.warning("Model download failed: %s", describe(exc))
            self._pull = {"state": "failed", "model": model, "progress": 0.0, "status": describe(exc)}

    def _use_model(self, model: str) -> None:
        """Switch to a freshly downloaded model without restarting the brain."""
        with self.lock:
            self.client = OllamaClient(getattr(self.client, "host", Config.OLLAMA_HOST), model, Config.LLM_TIMEOUT)
            ready, self.ai_message = self.client.status()
            self.narrator = Narrator(self.client if ready else None)
            self.settings["model"] = model
            save_json(SETTINGS_PATH, self.settings)

    def setup_voices(self, _body: dict) -> dict:
        """Download and load the voice model (about 350 MB) in the background."""
        if self.voices:
            self.voices.prepare_in_background()
        return self.setup_status({})["voices"]

    def interview(self, _body: dict) -> dict:
        saved = self.profile.get("interview") or {}
        ask = True
        if saved.get("at"):
            try:
                ask = datetime.now(UTC) - datetime.fromisoformat(saved["at"]) > INTERVIEW_MAX_AGE
            except ValueError:
                ask = True
        return {"questions": INTERVIEW_QUESTIONS, "previous": saved.get("answers", {}), "ask": ask}

    def new_run(self, body: dict) -> dict:
        with PRIORITY.foreground(), self.lock:
            if body.get("resume") and self.run and not self.run.ending:
                self._maybe_draft_ending()
                return self.run.public()
            answers = body.get("interview")
            if isinstance(answers, dict) and any(str(v).strip() for v in answers.values()):
                answers = {k: str(v)[:200] for k, v in answers.items()}
                self.profile["interview"] = {"answers": answers, "at": datetime.now(UTC).isoformat()}
                save_json(Config.PROFILE_PATH, self.profile)
            else:
                answers = (self.profile.get("interview") or {}).get("answers", {})
            self._run_generation += 1
            self.run = Run.new(self.data, self.narrator, random.Random(), interview=answers,
                               previous=self._last_journey())
            self.save()
        self._pre_voice(self.run)
        return self.run.public()

    def _last_journey(self) -> dict | None:
        """Their most recent finished journey, so the maze can remember it."""
        runs = (load_json(JOURNAL_PATH, default={"runs": []}) or {}).get("runs") or []
        return runs[-1] if runs and isinstance(runs[-1], dict) else None

    def _need_run(self) -> Run:
        if not self.run:
            raise LookupError("no journey started")
        return self.run

    def enter(self, body: dict) -> dict:
        with self.lock:
            run = self._need_run()
            room = run.enter(body["room"], body.get("light"))
            self.save()
            state = run.state()
        self._pre_voice_guidance()
        self.music.play_mood(room["mood"], self.data.tracks, self.data.track_moods)
        return {"ok": True, "objective": state["objective"], "remark": room.get("remark", ""),
                "gentle": state["gentle"]}

    def talk(self, body: dict) -> dict:
        """The whole reply at once (kept for simple clients and tests)."""
        with PRIORITY.foreground(), self.lock:
            result = self._need_run().talk(self.narrator, body["character"], body.get("text", ""))
            self.save()
            return result

    def talk_start(self, body: dict) -> dict:
        """Start a streamed reply; poll /talk/poll for its sentences."""
        cid = body["character"]
        if cid not in CHARACTER_IDS:
            raise KeyError(f"unknown character {cid}")
        self._need_run()
        job = TalkJob(self, cid, str(body.get("text", "")), voice=bool(body.get("voice", True)))
        self.talks[job.id] = job
        for old in list(self.talks)[:-MAX_TALK_JOBS]:
            self.talks.pop(old, None)
        job.start()
        return {"id": job.id}

    def talk_poll(self, query: dict) -> dict:
        job = self.talks.get(query.get("id", ""))
        if job is None:
            raise LookupError("unknown conversation")
        return job.poll(int(query.get("since", 0)))

    def answer(self, body: dict) -> dict:
        with self.lock:
            order = body.get("order")
            order = [int(i) for i in order] if isinstance(order, list) else None
            choice = int(body["choice"]) if body.get("choice") is not None else None
            result = self._need_run().answer(body["puzzle"], choice, order)
            self.save()
        self._maybe_draft_ending()
        self._pre_voice_guidance()
        return result

    def pickup(self, body: dict) -> dict:
        with self.lock:
            result = self._need_run().pickup(body["memory"])
            self.save()
        self._pre_voice_guidance()
        return result

    def music_now(self, _query: dict) -> dict:
        """Which song file the game should be playing (it downloads in the background)."""
        return self.music.now()

    def scene(self, body: dict) -> dict:
        with self.lock:
            result = self._need_run().complete_scene(str(body["room"]), body.get("result") or {})
            self.save()
        self._pre_voice_guidance()
        return result

    def secret(self, body: dict) -> dict:
        with self.lock:
            result = self._need_run().find_secret(body["secret"])
            self.save()
            return result

    def finish(self, body: dict) -> dict:
        drafting = self._drafting
        if drafting and drafting.is_alive():
            drafting.join(timeout=45)  # almost done: waiting beats starting over
        with PRIORITY.foreground(), self.lock:
            run = self._need_run()
            already = run.ending is not None
            result = run.finish(self.narrator, body.get("leave_behind"))
            self.save()
            if not already:
                self._record_journal(run, body.get("leave_behind"))
            return result

    def _record_journal(self, run: Run, left: str | None) -> None:
        journal = load_json(JOURNAL_PATH, default={"runs": []}) or {"runs": []}
        memories = {f"m{i + 1}": m["name"] for i, m in enumerate(run.plan["memories"])}
        journal["runs"].append({
            "date": datetime.now(UTC).date().isoformat(),
            "title": run.plan["title"],
            "ending": run.ending["title"],
            "ending_kind": run.ending.get("kind", ""),
            "ending_name": run.ending.get("name", ""),
            "secrets": len(run.secrets_found),
            "tone": max(set(run.tones), key=run.tones.count) if run.tones else "",
            "warmth": run.warmth,
            "kept": [memories[m] for m in run.inventory if m != left],
            "left_behind": memories.get(left or "", ""),
            "characters": {run.character_info(c)["name"]: run.characters[c]["trust"] for c in CHARACTER_IDS},
            "truths_known": sum(run.solved.values()),
            "truths_total": len(run.puzzles),
        })
        save_json(JOURNAL_PATH, journal)

    def journal(self, _body: dict) -> dict:
        journal = load_json(JOURNAL_PATH, default={"runs": []}) or {"runs": []}
        found = {r.get("ending_kind") for r in journal.get("runs", []) if isinstance(r, dict)}
        journal["endings"] = [{"kind": k, "name": name, "hint": hint, "found": k in found}
                              for k, (name, hint) in ENDINGS.items()]
        return journal

    def get_settings(self, _body: dict) -> dict:
        return {**self.settings, "models": self.available_models(),
                "current_model": getattr(self.client, "model", "")}

    def set_settings(self, body: dict) -> dict:
        with self.lock:
            for key in ("story_mode", "consent_seen"):
                if key in body:
                    self.settings[key] = bool(body[key])
            if isinstance(body.get("sources"), dict):
                chosen = dict(self.settings.get("sources") or {})
                chosen.update({k: bool(v) for k, v in body["sources"].items() if k in SOURCES})
                self.settings["sources"] = chosen
                self._apply_source_flags()
                self.data = PlayerData.from_profile(self.visible_profile())
            if isinstance(body.get("model"), str) and body["model"] != self.settings.get("model"):
                self.settings["model"] = body["model"]
                if body["model"] and hasattr(self.client, "model"):
                    self.client.model = body["model"]
                    threading.Thread(target=self.client.warm_up, daemon=True).start()
            save_json(SETTINGS_PATH, self.settings)
        return self.get_settings({})

    def forget(self, body: dict) -> dict:
        """Delete every piece of the player's data this game keeps on this computer.
        Only runs with an explicit confirmation word, sent by the game's confirmation dialog."""
        if body.get("confirm") != "forget everything":
            raise ValueError("forgetting needs explicit confirmation")
        import shutil

        removed = []
        with self.lock:
            self._run_generation += 1
            targets = [Config.PROFILE_PATH, RUN_PATH, JOURNAL_PATH, SETTINGS_PATH, Config.TOKENS_DIR,
                       Config.AUDIO_CACHE, sources_portrait_path()]
            targets += list(RUN_PATH.parent.glob(f"{RUN_PATH.stem}.archived-*{RUN_PATH.suffix}"))
            for target in targets:
                if target.is_dir():
                    shutil.rmtree(target, ignore_errors=True)
                    removed.append(target.name)
                elif target.exists():
                    target.unlink()
                    removed.append(target.name)
            self.profile, self.run, self.talks = {}, None, {}
            self.settings = dict(DEFAULT_SETTINGS)
            self.data = PlayerData.from_profile({})
        log.info("Forgot everything (%d items).", len(removed))
        return {"removed": removed, "revoke": FORGET_REVOKE_LINKS}

    def voice(self, body: dict) -> dict:
        """Speak a line. Returns {"path", "duration"} or {"path": None} when voices are off."""
        if not self.voices:
            return {"path": None}
        speaker = body.get("speaker", "narrator")
        if speaker not in {"narrator", *CHARACTER_IDS}:
            speaker = "narrator"
        with PRIORITY.foreground():
            try:
                out = self.voices.speak(str(body.get("text", "")), speaker)
            except Exception as exc:  # noqa: BLE001
                log.warning("Voice synthesis failed: %s", describe(exc))
                out = None
        return out or {"path": None}


ROUTES = {
    ("GET", "/health"): "health",
    ("GET", "/interview"): "interview",
    ("GET", "/journal"): "journal",
    ("GET", "/music"): "music_now",
    ("GET", "/setup"): "setup_status",
    ("POST", "/setup/pull"): "setup_pull",
    ("POST", "/setup/voices"): "setup_voices",
    ("GET", "/settings"): "get_settings",
    ("POST", "/settings"): "set_settings",
    ("GET", "/sources"): "data_sources",
    ("POST", "/forget"): "forget",
    ("POST", "/run/new"): "new_run",
    ("POST", "/enter"): "enter",
    ("POST", "/talk"): "talk",
    ("POST", "/talk/start"): "talk_start",
    ("GET", "/talk/poll"): "talk_poll",
    ("POST", "/answer"): "answer",
    ("POST", "/pickup"): "pickup",
    ("POST", "/secret"): "secret",
    ("POST", "/scene"): "scene",
    ("POST", "/finish"): "finish",
    ("POST", "/voice"): "voice",
}


def sources_portrait_path():
    import sources.portrait

    return sources.portrait.PORTRAIT_PATH


def make_handler(brain: Brain, on_shutdown):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                log.debug("Client went away before the answer to %s", self.path)

        def _handle(self, method: str) -> None:
            url = urlparse(self.path)
            if method == "POST" and url.path == "/shutdown":
                self._send(HTTPStatus.OK, {"ok": True})
                threading.Thread(target=on_shutdown, daemon=True).start()
                return
            name = ROUTES.get((method, url.path))
            if not name:
                self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return
            try:
                if method == "GET":
                    body = {k: v[0] for k, v in parse_qs(url.query).items()}
                else:
                    length = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(length) or b"{}") if length else {}
                result = getattr(brain, name)(body)
            except (KeyError, ValueError, LookupError, TypeError) as exc:
                log.warning("Bad request to %s: %s", url.path, describe(exc))
                self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            except Exception as exc:  # noqa: BLE001 - never crash the server on one request
                log.error("Request to %s failed: %s", url.path, describe(exc), exc_info=debug_enabled())
                self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
                return
            self._send(HTTPStatus.OK, result)

        def do_GET(self):  # noqa: N802
            self._handle("GET")

        def do_POST(self):  # noqa: N802
            self._handle("POST")

        def log_message(self, fmt, *args):
            log.debug(fmt, *args)

    return Handler


def serve(brain: Brain, port: int = PORT) -> ThreadingHTTPServer:
    server: ThreadingHTTPServer | None = None

    def stop() -> None:
        brain.music.stop()
        if server:
            server.shutdown()

    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(brain, stop))
    return server


def port_taken(port: int = PORT) -> bool:
    """True if something (another brain, usually) already listens on the port."""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def is_brain(port: int) -> bool:
    """True if a Maze of Me brain (ready or still starting) answers on this port."""
    try:
        resp = requests.get(f"http://127.0.0.1:{port}/health", timeout=1.5)
        return resp.json().get("app") == APP
    except (requests.RequestException, ValueError, AttributeError):
        return False


def choose_port(ports: list[int] | None = None) -> int | None:
    """The port this brain should use: the first free one. None if a brain is already running
    (two brains would both refresh your data, load the voices and fight over the same save)."""
    for port in ports or PORTS:
        if not port_taken(port):
            return port
        if is_brain(port):
            log.info("A brain is already running on port %d; this one is not needed.", port)
            return None
        log.info("Port %d is used by another program; trying the next one.", port)
    log.warning("No free port for the brain (tried %s).", ", ".join(map(str, ports or PORTS)))
    return None


def main() -> None:
    setup_logging(Config.LOG_PATH)
    port = choose_port()
    if port is None:
        return
    log.info("Starting the Maze of Me brain on http://127.0.0.1:%d", port)
    # Hold the port from the first second, answering "still waking up" while your data refreshes
    # and the voices load, so the game waits instead of starting another brain.
    server = ThreadingHTTPServer(("127.0.0.1", port), StartingHandler)
    loop = threading.Thread(target=server.serve_forever, name="http", daemon=True)
    loop.start()
    brain = Brain(sync=not Config.DEMO)  # demo mode never logs in anywhere
    log.info("AI: %s", brain.ai_message)

    def stop() -> None:
        brain.music.stop()
        server.shutdown()

    server.RequestHandlerClass = make_handler(brain, stop)  # from now on, real answers
    try:
        while loop.is_alive():
            loop.join(timeout=0.5)
    except KeyboardInterrupt:
        server.shutdown()
    finally:
        brain.music.stop()
        server.server_close()
        log.info("Brain stopped.")


class StartingHandler(BaseHTTPRequestHandler):
    """Answers every request with "still waking up" until the brain is ready."""

    def _starting(self) -> None:
        body = json.dumps({"error": "The brain is still waking up.", "starting": True, "app": APP}).encode("utf-8")
        self.send_response(HTTPStatus.SERVICE_UNAVAILABLE)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _starting

    def log_message(self, fmt: str, *args) -> None:
        pass


if __name__ == "__main__":
    main()

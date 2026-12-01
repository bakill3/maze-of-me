"""Background music: one of the player's own songs, matched to each room's mood.

The brain only *fetches* songs (from YouTube, with yt-dlp, in a background thread) and says where
the file is. The game plays it, so songs join the game's own mix: the volume sliders, ducking
under voices, and the muffled "remembered" filter. If anything fails, rooms keep their ambience.
"""

from __future__ import annotations

import logging
import random
import shutil
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from player.data import Track
from utils.logs import describe

log = logging.getLogger(__name__)

KEEP_FILES = 6  # how many downloaded songs to keep on disk


def pick_track(mood: str, tracks: list[Track], track_moods: dict[str, str],
               rng: random.Random, avoid: set[str] | None = None) -> Track | None:
    """A song whose mood matches, preferring ones not played recently."""
    if not tracks:
        return None
    avoid = avoid or set()
    matching = [t for t in tracks if track_moods.get(t.id) == mood]
    for pool in (
        [t for t in matching if t.id not in avoid],
        matching,
        [t for t in tracks if t.id not in avoid],
        tracks,
    ):
        if pool:
            return rng.choice(pool)
    return None


class MusicPlayer:
    """Fetches the song for the current room. `now()` says which file the game should be playing."""

    def __init__(self, cache_dir: Path, enabled: bool = True, ffmpeg_dir: Path | None = None,
                 download: Callable[[Track], Path] | None = None):
        self.cache_dir = cache_dir
        self.ffmpeg_dir = ffmpeg_dir if ffmpeg_dir and ffmpeg_dir.exists() else None
        self.enabled = enabled
        self._download_fn = download or self._download
        self._request = 0  # bumps on every request, so a slow download never replaces a newer song
        self._current: dict = {"id": 0, "path": None}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="music")
        self._recent: list[str] = []
        self.rng = random.Random()
        if not enabled:
            self.status = "Music off."
        elif self.can_stream:
            self.status = "Music on."
        else:
            self.status = "Intro music only: install ffmpeg to hear your own songs."

    @property
    def can_stream(self) -> bool:
        if not self.enabled:
            return False
        if self._download_fn != self._download:
            return True  # a custom fetcher (tests)
        return bool(self.ffmpeg_dir or shutil.which("ffmpeg"))

    def now(self) -> dict:
        """The song the game should be playing: {"id": n, "path": file or None while it downloads}."""
        with self._lock:
            return dict(self._current)

    def play_mood(self, mood: str, tracks: list[Track], track_moods: dict[str, str]) -> None:
        """Start fetching a song for this mood. Returns immediately."""
        if not self.can_stream:
            return
        track = pick_track(mood, tracks, track_moods, self.rng, set(self._recent))
        if track is None:
            return
        if self._recent and self._recent[-1] == track.id:
            return  # already the song for this kind of room
        self._recent = (self._recent + [track.id])[-5:]
        with self._lock:
            self._request += 1
            request = self._request
        self._executor.submit(self._fetch, track, request)

    def _fetch(self, track: Track, request: int) -> None:
        try:
            path = self._download_fn(track)
        except Exception as exc:  # noqa: BLE001 - network, YouTube changes, etc.
            log.warning("Song download failed: %s", describe(exc))  # never the song name: it's profile data
            return
        with self._lock:
            if request != self._request:
                return  # the player has already moved on to another room
            self._current = {"id": request, "path": str(path)}
        self._trim_cache(keep=path)

    def _download(self, track: Track) -> Path:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        target = self.cache_dir / f"{track.id}.mp3"
        if target.exists():
            return target
        from yt_dlp import YoutubeDL

        opts = {
            "format": "bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "noplaylist": True,
            "outtmpl": str(self.cache_dir / f"{track.id}.%(ext)s"),
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}],
        }
        if self.ffmpeg_dir:
            opts["ffmpeg_location"] = str(self.ffmpeg_dir)
        with YoutubeDL(opts) as ydl:
            ydl.download([f"ytsearch1:{track.label} audio"])
        if not target.exists():
            raise FileNotFoundError(target)
        return target

    def _trim_cache(self, keep: Path | None = None) -> None:
        files = sorted(self.cache_dir.glob("*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[KEEP_FILES:]:
            if keep is not None and old == keep:
                continue
            try:
                old.unlink()
            except OSError:
                pass  # the game may still be playing it

    def stop(self) -> None:
        with self._lock:
            self._request += 1
            self._current = {"id": self._request, "path": None}
        self._executor.shutdown(wait=False, cancel_futures=True)

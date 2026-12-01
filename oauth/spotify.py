"""Spotify login and data collection: top tracks and artists, playlists, liked and recent songs."""

from __future__ import annotations

import json
import logging
import secrets
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests
from requests.auth import HTTPBasicAuth
from requests_oauthlib import OAuth2Session

from config import Config
from oauth.callback import wait_for_code
from utils.logs import describe

log = logging.getLogger(__name__)

AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1/"
CALLBACK_PATH = "/spotify_callback"
SCHEMA = 3  # bump when fetch() starts returning new fields, so old data gets refreshed
SCOPES = [
    "user-top-read",
    "user-read-private",
    "user-library-read",
    "playlist-read-private",
    "user-read-recently-played",
]


class SpotifyCollector:
    schema = SCHEMA
    def __init__(self, token_path: Path | None = None):
        self.token_path = token_path or Config.TOKENS_DIR / "spotify.json"
        self.token: dict[str, Any] | None = None

    @property
    def redirect_uri(self) -> str:
        return f"http://{Config.OAUTH_HOST}:{Config.OAUTH_PORT}{CALLBACK_PATH}"

    @staticmethod
    def is_configured() -> bool:
        return bool(Config.SPOTIFY_CLIENT_ID and Config.SPOTIFY_CLIENT_SECRET)

    def _auth(self) -> HTTPBasicAuth:
        return HTTPBasicAuth(Config.SPOTIFY_CLIENT_ID, Config.SPOTIFY_CLIENT_SECRET)

    def load_saved(self) -> bool:
        try:
            token = json.loads(self.token_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        scope = token.get("scope", "")
        granted = set(scope.split() if isinstance(scope, str) else scope)
        if not set(SCOPES) <= granted:
            return False  # saved before new permissions were added
        self.token = token
        try:
            self._refresh_if_needed()
        except requests.RequestException as exc:
            log.info("Saved Spotify login unusable: %s", describe(exc))
            self.token = None
            return False
        return True

    def login(self) -> None:
        session = OAuth2Session(Config.SPOTIFY_CLIENT_ID, redirect_uri=self.redirect_uri,
                                scope=SCOPES, state=secrets.token_urlsafe(16))
        url, state = session.authorization_url(AUTH_URL)
        code = wait_for_code(url, host=Config.OAUTH_HOST, port=Config.OAUTH_PORT,
                             path=CALLBACK_PATH, state=state)
        self.token = session.fetch_token(TOKEN_URL, code=code, auth=self._auth(),
                                         include_client_id=False)
        self._save()

    def _save(self) -> None:
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(json.dumps(self.token), encoding="utf-8")

    def _refresh_if_needed(self) -> None:
        if not self.token:
            raise RuntimeError("Log in first.")
        if self.token.get("expires_at", 0) > time.time() + 60:
            return
        resp = requests.post(
            TOKEN_URL, auth=self._auth(), timeout=15,
            data={"grant_type": "refresh_token", "refresh_token": self.token["refresh_token"]},
        )
        resp.raise_for_status()
        fresh = resp.json()
        fresh.setdefault("refresh_token", self.token["refresh_token"])
        fresh["expires_at"] = time.time() + fresh.get("expires_in", 3600)
        self.token = fresh
        self._save()

    def _get(self, endpoint: str, **params) -> dict:
        self._refresh_if_needed()
        resp = requests.get(API + endpoint, params=params, timeout=15,
                            headers={"Authorization": f"Bearer {self.token['access_token']}"})
        resp.raise_for_status()
        return resp.json()

    def _safe(self, label: str, fn, default):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            log.warning("Spotify %s fetch failed: %s", label, describe(exc))
            return default

    def fetch(self) -> dict:
        def tracks_for(time_range: str, limit: int):
            items = self._get("me/top/tracks", limit=limit, time_range=time_range)["items"]
            return [{"id": t["id"], "name": t["name"],
                     "artists": [a["name"] for a in t["artists"]]} for t in items if t.get("id")]

        def top_tracks():
            return tracks_for("medium_term", 30)

        def artist_names(time_range: str):
            items = self._get("me/top/artists", limit=15, time_range=time_range)["items"]
            return [a["name"] for a in items]

        def top_artists():
            return self._get("me/top/artists", limit=10, time_range="medium_term")["items"]

        def playlists():
            return [p["name"] for p in self._get("me/playlists", limit=20)["items"] if p]

        def liked():
            return [i["track"]["name"] for i in self._get("me/tracks", limit=20)["items"]]

        def recent_items():
            return self._get("me/player/recently-played", limit=20)["items"]

        recent = self._safe("recently played", recent_items, [])
        recent_tracks, recent_hours = [], []
        for item in recent:
            try:
                recent_tracks.append(f"{item['track']['artists'][0]['name']} - {item['track']['name']}")
            except (KeyError, IndexError, TypeError):
                continue
            hour = _local_hour(item.get("played_at", ""))
            if hour is not None:
                recent_hours.append(hour)

        artists = self._safe("top artists", top_artists, [])
        genres: list[str] = []
        for a in artists:
            genres += [g for g in a.get("genres", []) if g not in genres]

        return {
            "schema": SCHEMA,
            "top_tracks": self._safe("top tracks", top_tracks, []),
            # last ~4 weeks vs. several years: lets the story notice what changed in your life
            "top_tracks_short": self._safe("recent top tracks", lambda: tracks_for("short_term", 20), []),
            "top_artists_short": self._safe("recent top artists", lambda: artist_names("short_term"), []),
            "top_artists_long": self._safe("all-time top artists", lambda: artist_names("long_term"), []),
            "top_artists": [a["name"] for a in artists],
            "genres": genres[:15],
            "playlists": self._safe("playlists", playlists, []),
            "liked_tracks": self._safe("liked tracks", liked, []),
            "recent_tracks": recent_tracks,
            "recent_hours": recent_hours,  # local hour (0-23) each recent song was played
            "fetched_at": datetime.now(UTC).isoformat(),
        }


def _local_hour(played_at: str) -> int | None:
    """Spotify's played_at is UTC ISO time ("2026-03-10T01:02:03.456Z"); return the local hour."""
    try:
        return datetime.fromisoformat(played_at.replace("Z", "+00:00")).astimezone().hour
    except (AttributeError, ValueError):
        return None

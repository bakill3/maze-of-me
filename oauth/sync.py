"""Keeps user_profile.json up to date: logs in when needed, refreshes quietly when possible."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from config import Config
from oauth.google import GoogleCollector
from oauth.spotify import SpotifyCollector
from sources import browser, portrait, steam
from utils.json_io import load_json, save_json
from utils.logs import describe

log = logging.getLogger(__name__)

# (profile key, module with enabled() and collect())
LOCAL_SOURCES: list[tuple[str, object]] = [("browser", browser), ("games", steam)]


def is_stale(section: dict | None, max_age_hours: float, now: datetime | None = None) -> bool:
    if not section or not section.get("fetched_at"):
        return True
    try:
        fetched = datetime.fromisoformat(section["fetched_at"])
    except ValueError:
        return True
    if fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=UTC)
    return (now or datetime.now(UTC)) - fetched > timedelta(hours=max_age_hours)


def sync_profile(
    say: Callable[[str], None],
    confirm: Callable[[str], bool],
    path: Path | None = None,
    providers: list[tuple[str, str, object]] | None = None,
) -> dict:
    """Bring every provider's data up to date and return the whole profile."""
    path = path or Config.PROFILE_PATH
    profile = load_json(path, default={}) or {}
    if providers is None:
        providers = [
            ("google", "Google", GoogleCollector()),
            ("spotify", "Spotify", SpotifyCollector()),
        ]
    for key, label, collector in providers:
        section = profile.get(key)
        if not collector.is_configured():
            if not section:
                say(f"{label} isn't set up (see README), so the maze won't use it.")
            continue
        outdated = section and section.get("schema", 1) < getattr(collector, "schema", 1)
        if section and not outdated and not is_stale(section, Config.PROFILE_MAX_AGE_HOURS):
            continue
        try:
            if collector.load_saved():
                say(f"Refreshing your {label} data...")
            elif section:
                continue  # old data but no saved login: keep using it, don't nag
            elif confirm(f"Log in with {label}? A browser window will open."):
                collector.login()
                say(f"Logged in with {label}. Fetching your data...")
            else:
                continue
            fresh = collector.fetch()
        except Exception as exc:  # noqa: BLE001 - never block the game on a login problem
            log.warning("%s sync failed: %s", label, describe(exc))
            say(f"Couldn't reach {label} ({describe(exc)}). Continuing without fresh data.")
            continue
        if key == "spotify" and section:
            # keep mood tags for songs we already classified
            ids = {t["id"] for t in fresh.get("top_tracks", [])}
            old = section.get("track_moods", {})
            fresh["track_moods"] = {k: v for k, v in old.items() if k in ids}
        profile[key] = fresh
        save_json(path, profile)
    if refresh_local(profile):
        save_json(path, profile)
    _portrait(profile)
    return profile


def refresh_local(profile: dict, sources: list[tuple[str, object]] | None = None) -> bool:
    """Re-read the local sources (browser history, game library) into the profile.

    They're cheap and on this machine, so they refresh on every start. A disabled
    source has its section removed: turning it off really means it's gone.
    Returns True if the profile changed.
    """
    changed = False
    for key, source in LOCAL_SOURCES if sources is None else sources:
        try:
            fresh = source.collect() if source.enabled() else {}
        except Exception as exc:  # noqa: BLE001 - a local source must never block the game
            log.warning("Local source %s failed: %s", key, describe(exc))
            continue  # keep whatever we had
        if fresh:
            profile[key] = fresh
            changed = True
        elif key in profile:
            del profile[key]
            changed = True
    return changed


def _portrait(profile: dict) -> None:
    url = ((profile.get("google") or {}).get("profile") or {}).get("picture") or ""
    if url:
        try:
            portrait.update_portrait(url)
        except Exception as exc:  # noqa: BLE001
            log.warning("Portrait failed: %s", describe(exc))

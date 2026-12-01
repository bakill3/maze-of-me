"""Turns the raw user_profile.json written by the OAuth collectors into clean game data."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass(frozen=True)
class Event:
    summary: str
    day: date


@dataclass(frozen=True)
class Birthday:
    name: str
    month: int
    day: int

    def days_until(self, today: date) -> int:
        """Days until the next occurrence (0 = today). Feb 29 counts as Mar 1 in other years."""
        for year in (today.year, today.year + 1):
            try:
                nxt = date(year, self.month, self.day)
            except ValueError:
                nxt = date(year, 3, 1)
            if nxt >= today:
                return (nxt - today).days
        return 365


@dataclass(frozen=True)
class Track:
    id: str
    name: str
    artists: tuple[str, ...]

    @property
    def label(self) -> str:
        return f"{self.artists[0]} - {self.name}" if self.artists else self.name


@dataclass(frozen=True)
class Site:
    domain: str
    visits: int


@dataclass(frozen=True)
class Watched:
    title: str
    count: int  # times watched in the last 30 days


@dataclass(frozen=True)
class Game:
    name: str
    hours: float
    last_played: str = ""  # ISO date, or "" if unknown


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _strings(items) -> list[str]:
    """Keep non-empty strings, drop duplicates, keep order."""
    seen: dict[str, None] = {}
    for item in items or []:
        if isinstance(item, str) and item.strip():
            seen.setdefault(item.strip(), None)
    return list(seen)


def _parse_day(raw: str) -> date | None:
    try:
        return datetime.fromisoformat(raw[:10]).date()
    except (TypeError, ValueError):
        return None


@dataclass
class PlayerData:
    given_name: str = ""
    full_name: str = ""
    events: list[Event] = field(default_factory=list)
    contacts: list[str] = field(default_factory=list)
    birthdays: list[Birthday] = field(default_factory=list)
    videos: list[str] = field(default_factory=list)
    channels: list[str] = field(default_factory=list)
    email_subjects: list[str] = field(default_factory=list)
    tasks: list[str] = field(default_factory=list)
    tracks: list[Track] = field(default_factory=list)
    artists: list[str] = field(default_factory=list)
    genres: list[str] = field(default_factory=list)
    playlists: list[str] = field(default_factory=list)
    liked_tracks: list[str] = field(default_factory=list)
    recent_tracks: list[str] = field(default_factory=list)  # keeps repeats: they mean something
    tracks_short: list[Track] = field(default_factory=list)  # top songs of the last ~4 weeks
    artists_short: list[str] = field(default_factory=list)  # top artists of the last ~4 weeks
    artists_long: list[str] = field(default_factory=list)  # top artists over several years
    # track id -> "happy" | "sad" | "angry" | "neutral"
    track_moods: dict[str, str] = field(default_factory=dict)
    picture_url: str = ""
    past_events: list[Event] = field(default_factory=list)  # last 30 days, oldest first
    recent_hours: list[int] = field(default_factory=list)  # local hour each recent song was played
    # Local browser history (opt-in), already filtered for sensitive topics
    sites: list[Site] = field(default_factory=list)
    youtube_watched: list[Watched] = field(default_factory=list)
    searches: list[str] = field(default_factory=list)  # newest first
    night_searches: list[str] = field(default_factory=list)  # searched between 00:00 and 05:00
    night_share: float = 0.0  # fraction of browsing between 00:00 and 05:00
    busiest_hour: int | None = None
    browse_visits: int = 0
    # Local game library
    games: list[Game] = field(default_factory=list)  # most played first
    epic_installed: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.given_name or (self.full_name.split()[0] if self.full_name else "")

    @property
    def is_empty(self) -> bool:
        return not any(
            (self.events, self.contacts, self.videos, self.channels, self.email_subjects,
             self.tasks, self.tracks, self.artists, self.playlists, self.liked_tracks,
             self.sites, self.youtube_watched, self.games)
        )

    def upcoming_events(self, today: date, within_days: int = 21) -> list[tuple[Event, int]]:
        out = []
        for ev in self.events:
            delta = (ev.day - today).days
            if 0 <= delta <= within_days:
                out.append((ev, delta))
        return sorted(out, key=lambda pair: pair[1])

    def faded_artist(self) -> str | None:
        """An old favourite (years of listening) missing from this month's top artists. One rule,
        used by the story, the locks and the walls, so they all name the same person."""
        recent = {a.lower() for a in self.artists_short}
        if not recent:
            return None
        return next((a for a in self.artists_long[:8] if a.lower() not in recent), None)

    def upcoming_birthdays(self, today: date, within_days: int = 21) -> list[tuple[Birthday, int]]:
        out = [(b, b.days_until(today)) for b in self.birthdays]
        return sorted([p for p in out if p[1] <= within_days], key=lambda pair: pair[1])

    @classmethod
    def from_profile(cls, profile: dict | None) -> PlayerData:
        """Accepts both the current profile format and the old (v0.5) one."""
        profile = profile or {}
        g = profile.get("google") or {}
        s = profile.get("spotify") or {}
        gp = g.get("profile") or {}

        b = profile.get("browser") or {}
        games_section = profile.get("games") or {}

        def parse_events(rows) -> list[Event]:
            out = []
            for ev in rows or []:
                if not isinstance(ev, dict):
                    continue
                day = _parse_day(ev.get("start", ""))
                if day and isinstance(ev.get("summary"), str) and ev["summary"].strip():
                    out.append(Event(ev["summary"].strip(), day))
            return out

        events = parse_events(g.get("calendar_events"))
        past_events = parse_events(g.get("calendar_past"))

        sites = [Site(r["domain"].strip(), _int(r.get("visits")))
                 for r in b.get("top_sites") or []
                 if isinstance(r, dict) and isinstance(r.get("domain"), str) and r["domain"].strip()]
        watched = [Watched(r["title"].strip(), _int(r.get("count"), 1))
                   for r in b.get("youtube_watched") or []
                   if isinstance(r, dict) and isinstance(r.get("title"), str) and r["title"].strip()]
        games = [Game(r["name"].strip(), _float(r.get("hours")),
                      r.get("last_played") if isinstance(r.get("last_played"), str) else "")
                 for r in games_section.get("games") or []
                 if isinstance(r, dict) and isinstance(r.get("name"), str) and r["name"].strip()]
        busiest = b.get("busiest_hour")
        busiest = busiest if isinstance(busiest, int) and 0 <= busiest <= 23 else None

        contacts, birthdays = [], []
        for c in g.get("contacts") or []:
            name = (c.get("name") or "").strip()
            if not name:
                continue
            contacts.append(name)
            bday = c.get("birthday") or {}
            if isinstance(bday, dict) and bday.get("month") and bday.get("day"):
                birthdays.append(Birthday(name, int(bday["month"]), int(bday["day"])))

        # New format: liked_videos [{title, channel}]; old format: youtube_history [{title, channelTitle}]
        video_rows = g.get("liked_videos") or g.get("youtube_history") or []
        videos = _strings(v.get("title") for v in video_rows)
        channels = _strings(
            list(g.get("youtube_channels") or [])
            + [v.get("channel") or v.get("channelTitle") for v in video_rows]
        )

        def parse_tracks(rows) -> list[Track]:
            return [Track(t["id"], t["name"], tuple(_strings(t.get("artists"))))
                    for t in rows or [] if t.get("id") and t.get("name")]

        tracks = parse_tracks(s.get("top_tracks"))
        artists = _strings(s.get("top_artists") or [s.get("top_artist")])

        track_moods = dict(s.get("track_moods") or {})
        if not track_moods:
            # Old profiles may still hold Spotify audio features (removed from the API in 2024).
            for tid, feat in (s.get("audio_features") or {}).items():
                if isinstance(feat, dict) and "valence" in feat:
                    track_moods[tid] = mood_from_audio_features(
                        feat.get("valence", 0.5), feat.get("energy", 0.5)
                    )

        return cls(
            given_name=(gp.get("given_name") or "").strip(),
            full_name=(gp.get("name") or profile.get("full_name") or "").strip(),
            events=events,
            contacts=_strings(contacts),
            birthdays=birthdays,
            videos=videos,
            channels=channels,
            email_subjects=_strings(g.get("gmail_subjects")),
            tasks=_strings(g.get("tasks")),
            tracks=tracks,
            artists=artists,
            genres=_strings(s.get("genres")),
            playlists=_strings(s.get("playlists")),
            liked_tracks=_strings(s.get("liked_tracks")),
            recent_tracks=[t for t in s.get("recent_tracks") or [] if isinstance(t, str) and t],
            tracks_short=parse_tracks(s.get("top_tracks_short")),
            artists_short=_strings(s.get("top_artists_short")),
            artists_long=_strings(s.get("top_artists_long")),
            track_moods=track_moods,
            picture_url=gp.get("picture") if isinstance(gp.get("picture"), str) else "",
            past_events=past_events,
            recent_hours=[h for h in s.get("recent_hours") or [] if isinstance(h, int) and 0 <= h <= 23],
            sites=sites,
            youtube_watched=watched,
            searches=_strings(b.get("searches")),
            night_searches=_strings(b.get("night_searches")),
            night_share=min(max(_float(b.get("night_share")), 0.0), 1.0),
            busiest_hour=busiest,
            browse_visits=_int(b.get("total_visits")),
            games=sorted(games, key=lambda x: -x.hours),
            epic_installed=_strings(games_section.get("epic_installed")),
        )


def mood_from_audio_features(valence: float, energy: float) -> str:
    if energy > 0.7 and valence < 0.4:
        return "angry"
    if valence >= 0.6:
        return "happy"
    if valence <= 0.35:
        return "sad"
    return "neutral"

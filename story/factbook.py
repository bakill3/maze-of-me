"""The fact book: every true thing the maze knows about the player, in the forms the game needs.

The scare in Maze of Me is knowing too much. So the player's real data is put into the world by
code, not left to the AI to maybe mention: each room is built around one fact, the walls carry
more, the objects are labelled with real titles and numbers, and the dark whispers the rest.

Every fact passes the same filters as everything else: nothing sensitive (health, grief, money,
religion, sexuality, legal, adult), no junk (clickbait titles, bare URLs), and real people only
ever appear neutrally (a name on a door frame, never a villain).
"""

from __future__ import annotations

import getpass
import os
import random
import re
import socket
from dataclasses import asdict, dataclass
from datetime import datetime

from player.data import PlayerData
from sources.browser import is_sensitive


@dataclass
class Fact:
    kind: str
    subject: str  # the exact real thing (a song, a search, a game)
    line: str  # a room sentence built around it
    wall: str  # a short scrawl for walls and floors
    whisper: str  # something to whisper in the dark
    theme: str  # the room theme it belongs in (glowing objects)
    label: str = ""  # a short label for an object (vinyl, cabinet, screen)
    weight: int = 5

    def to_dict(self) -> dict:
        return asdict(self)


_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿]")
_URLISH = re.compile(r"(https?://|www\.|\.[a-z]{2,4}(/|$)|^[\w-]+\.(com|net|org|io|pt|app)$)", re.I)


def clean(text: str, max_len: int = 60) -> str:
    """The text if it's fit to put on a wall, else "" (sensitive, junk, clickbait or too long)."""
    text = " ".join(str(text or "").split()).strip(" -|")
    if not text or len(text) > max_len or is_sensitive(text) or _EMOJI.search(text):
        return ""
    words = [w for w in re.findall(r"[A-Za-z]{3,}", text)]
    if len(words) >= 3 and sum(w.isupper() for w in words) >= len(words) / 2:
        return ""  # SHOUTING CLICKBAIT
    return text


def _short(text: str, n: int = 24) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def build(d: PlayerData, interview: dict | None = None, now: datetime | None = None,
          machine: tuple[str, str] | None = None) -> list[Fact]:
    """Every usable fact, most unsettling first."""
    now = now or datetime.now()
    facts: list[Fact] = []
    seen: set[str] = set()

    def add(f: Fact) -> None:
        key = f.subject.lower()
        if f.subject and key not in seen:
            seen.add(key)
            facts.append(f)

    # --- the hours you keep
    if d.busiest_hour is not None:
        h = f"{d.busiest_hour:02d}:00"
        add(Fact("busiest_hour", h, f"Every clock in this room is stuck at {h}. It's the hour you're online the most.",
                 h, f"{h}", "calendar", h, 9))
    if d.night_share >= 0.15:
        pct = round(d.night_share * 100)
        add(Fact("night_share", f"{pct}%", f"A sign above the door: {pct}% OF YOUR NIGHTS END HERE. It means the "
                 "hours after midnight.", f"{pct}% after midnight", "after midnight", "calendar", f"{pct}%", 7))
    late = [x for x in d.recent_hours if x < 5]
    if len(late) >= 3:
        add(Fact("late_listening", f"{len(late)} songs after midnight", f"A radio counts quietly to {len(late)}: the "
                 "songs you played after midnight, just recently.", f"{len(late)} songs, after midnight",
                 "you were awake", "records", f"{len(late)} at night", 6))

    # --- what you searched for when no one was looking
    for q in d.night_searches[:6]:
        q2 = clean(q, 48)
        if q2 and not _URLISH.search(q2):
            add(Fact("night_search", q2, f'Scratched into the wall, low down: "{q2}". It was typed after midnight.',
                     q2, q2, "cinema", _short(q2), 9))
    for q in d.searches[:12]:
        q2 = clean(q, 48)
        if q2 and not _URLISH.search(q2):
            add(Fact("search", q2, f'A screen shows a search bar. Someone is typing: "{q2}". The cursor waits for you.',
                     q2, q2, "cinema", _short(q2), 6))

    # --- the games that have your hours
    for g in d.games[:4]:
        name = clean(g.name, 40)
        if not name or g.hours < 1:
            continue
        hours = f"{g.hours:,.0f}"
        recent = " The screen is still warm: you were here today." if g.last_played == now.date().isoformat() else ""
        add(Fact("game", name, f"An arcade cabinet in the dark runs {name}. The counter reads {hours} hours.{recent}",
                 f"{name}: {hours} h", f"{hours} hours", "arcade", f"{_short(name, 16)} {hours}h",
                 9 if g.hours >= 100 else 6))

    # --- the music
    a2 = clean(d.faded_artist() or "", 40)
    if a2:
        add(Fact("faded_artist", a2, f"{a2} is playing from another room, quieter than it used to be. You stopped "
                 "going in there.", a2, a2, "records", _short(a2), 8))
    loops = [s for s in d.recent_tracks if d.recent_tracks.count(s) >= 3]
    for song in ([loops[0]] if loops else []) + [t.label for t in d.tracks_short[:5]] + d.liked_tracks[:4]:
        s2 = clean(song, 50)
        if s2:
            add(Fact("song", s2, f'"{s2}" leaks through the wall, a little too slow, over and over.', s2, s2,
                     "records", _short(s2), 7 if song in loops else 5))
    for p in d.playlists[:6]:
        p2 = clean(p, 40)
        if p2:
            add(Fact("playlist", p2, f'A cassette on the floor, labelled in your handwriting: "{p2}".', p2, p2,
                     "records", _short(p2), 4))

    # --- what you watch, what you open
    for s in d.sites[:4]:
        dom = clean(s.domain, 30)
        if dom:
            add(Fact("site", dom, f"A monitor glows with {dom}. It's the page you open more than any other.", dom, dom,
                     "cinema", dom, 5 if s is not d.sites[0] else 7))
    for w in d.youtube_watched[:8]:
        t = clean(w.title, 55)
        if t and w.count >= 2:
            add(Fact("video", t, f'The screen replays "{t}". You watched it {w.count} times. It plays it once more.',
                     t, t, "cinema", _short(t), 6))
    for c in d.channels[:6]:
        c2 = clean(c, 30)
        if c2:
            add(Fact("channel", c2, f"Static, then a voice you know from {c2}. You've heard it a hundred times.",
                     c2, c2, "cinema", c2, 3))

    # --- what you left undone, who you know
    for t in d.tasks[:3]:
        t2 = clean(t, 40)
        if t2:
            add(Fact("task", t2, f'A clock with no hands, labelled "{t2}". It has been waiting for you to finish.',
                     t2, t2, "calendar", _short(t2), 8))
    me = d.name.split(" ")[0].lower() if d.name else ""
    names = [n.split()[0] for n in d.contacts if clean(n, 40) and n.split()[0].lower() != me]
    if len(names) >= 5:
        add(Fact("contacts", f"{len(d.contacts)} names", f"{len(d.contacts)} names are carved into the door frame. "
                 f"{names[0]}. {names[1]}. {names[2]}. The rest go on into the dark.",
                 " · ".join(names[:5]), names[0], "library", f"{len(d.contacts)} names", 6))

    # --- what you told the door
    answers = interview or {}
    if clean(answers.get("miss", ""), 60):
        a = clean(answers["miss"], 60)
        add(Fact("said_miss", a, f'Written across the mirror, in your own handwriting: "{a}". That\'s who you miss.',
                 f'"{a}"', a, "mirror", f'"{_short(a, 18)}"', 9))
    if clean(answers.get("avoid", ""), 60):
        a = clean(answers["avoid"], 60)
        add(Fact("said_avoid", a, f'One door here is labelled "{a}". It\'s the only one locked from your side.',
                 f'"{a}"', a, "bedroom", f'"{_short(a, 18)}"', 8))
    if clean(answers.get("days", ""), 60):
        a = clean(answers["days"], 60)
        add(Fact("said_days", a, f'A calendar where every single day says the same thing: "{a}".', f'"{a}"', a,
                 "calendar", f'"{_short(a, 18)}"', 7))

    # --- the machine you're sitting at
    user, host = machine if machine is not None else _machine()
    if user:
        where = f"{user}@{host}" if host else user
        add(Fact("machine", where, f"A terminal blinks in the corner. The prompt reads {where}. It's waiting for "
                 "you to type.", where, user, "cinema", where, 7))

    facts.sort(key=lambda f: -f.weight)
    return facts


def _machine() -> tuple[str, str]:
    from config import Config

    if Config.DEMO:  # the fictional persona's computer, never yours
        import json

        m = json.loads(Config.CODE_ROOT.joinpath("demo", "persona.json").read_text(encoding="utf-8")).get("machine", {})
        return clean(m.get("user", ""), 30), clean(m.get("host", ""), 30)
    try:
        user = os.environ.get("USERNAME") or getpass.getuser()
    except Exception:  # noqa: BLE001
        user = ""
    try:
        host = socket.gethostname()
    except OSError:
        host = ""
    return clean(user, 30), clean(host, 30)


# Kinds of fact that feel alike: a maze anchors at most one room on each, until it runs out.
FAMILY = {"night_search": "searches", "search": "searches", "song": "music", "playlist": "music",
          "late_listening": "night", "night_share": "night", "busiest_hour": "night", "site": "screens",
          "video": "screens", "channel": "screens"}


def haunt(facts: list[Fact], rng: random.Random) -> dict:
    """Spread the facts over the maze: one anchor per room (no repeats), more writing on the walls,
    labels for the objects, three facts per character, secrets nobody has seen yet, and whispers."""
    pool = list(facts)
    used: set[str] = set()

    def take(pred=lambda f: True) -> Fact | None:
        for f in pool:
            if f.subject not in used and pred(f):
                used.add(f.subject)
                return f
        return None

    # Room anchors take one fact of each kind first (so the maze isn't six rooms of searches),
    # strongest first, then whatever is left. The heart keeps what you told the door.
    heart = take(lambda f: f.kind in ("said_miss", "said_avoid", "machine"))
    anchors: list[Fact] = []
    kinds: set[str] = set()
    for f in pool:
        if len(anchors) < 9 and f.subject not in used and FAMILY.get(f.kind, f.kind) not in kinds:
            anchors.append(f)
            kinds.add(FAMILY.get(f.kind, f.kind))
            used.add(f.subject)
    while len(anchors) < 9 and (f := take()):
        anchors.append(f)
    rng.shuffle(anchors)
    anchors.sort(key=lambda f: f.weight)  # the maze grows more knowing as you go deeper
    rooms: list[dict] = [{"anchor": f.to_dict()} for f in anchors]
    rooms += [{"anchor": None}] * (9 - len(rooms))
    rooms.append({"anchor": heart.to_dict() if heart else None})
    characters = {cid: [f.to_dict() for f in (take(), take(), take()) if f]
                  for cid in ("child", "archivist", "shadow")}
    secrets = [f.to_dict() for f in (take(), take(), take()) if f]

    for room in rooms:  # walls and labels may repeat facts: the maze keeps coming back to them
        a = room["anchor"]
        theme = a["theme"] if a else "hall"
        same = [f for f in facts if f.theme == theme and (not a or f.subject != a["subject"])]
        rng.shuffle(same)
        others = [f for f in facts if f not in same]
        rng.shuffle(others)
        room["theme"] = theme
        room["labels"] = ([a["label"]] if a and a["label"] else []) + [f.label for f in same if f.label][:5]
        room["writings"] = [f.wall for f in (same[:2] + others[:2])]
    whispers = [f.whisper for f in facts if f.whisper][:20]
    return {"rooms": rooms, "characters": characters, "secrets": secrets, "whispers": whispers}


ROOM_TITLES = {
    "busiest_hour": "The Room Stuck at {s}", "night_share": "The Hours After Midnight",
    "late_listening": "The Night Radio", "night_search": "The Room of Late Searches", "search": "The Search Room",
    "game": "The {s} Cabinet", "faded_artist": "The Room Where {s} Plays", "song": "The Song Through the Wall",
    "playlist": "The Cassette Room", "site": "The Open Tab", "video": "The Rewatch Room", "channel": "The Static Room",
    "task": "The Unfinished Room", "contacts": "The Door of Names", "said_miss": "The Mirror You Wrote On",
    "said_avoid": "The Locked Door", "said_days": "The Same Day", "machine": "The Terminal",
}


def room_title(anchor: dict) -> str:
    return ROOM_TITLES.get(anchor["kind"], "The Room That Knows").format(s=_short(anchor["subject"], 22))


def welcome(d: PlayerData, facts: list[Fact], now: datetime | None = None) -> str:
    """The first thing the maze says: the day, the time, and that it already knows."""
    now = now or datetime.now()
    when = f"{now.strftime('%A')}, {now.strftime('%H:%M')}."
    top = next((f for f in facts if f.kind in ("game", "busiest_hour", "night_search", "song")), None)
    hook = {
        "game": "{s}. {w}. And now you're here instead.",
        "busiest_hour": "You're usually online at {s}. Tonight you came here.",
        "night_search": 'The last thing you searched at night was "{s}". The maze remembers it for you.',
        "song": '"{s}" is still stuck in your head. It followed you in.',
    }
    if top is None:
        return f"{when} The maze has been waiting for you."
    return f"{when} " + hook[top.kind].format(s=top.subject, w=top.whisper)

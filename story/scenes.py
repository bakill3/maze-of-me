"""Scenes: the scripted set pieces of a journey, each built from the player's real data.

Rooms used to be a sentence and an object. Now the side rooms each hold a scene: a small
piece of play (a fake desktop that types your searches, a door carving your contacts' names,
an arcade cabinet counting your real hours...). The game client (Godot) plays them; this
module decides which scenes a journey gets, fills them with data, and judges what the
player chose.

A scene only appears if there is real data for it. Nothing here is ever invented.
"""

from __future__ import annotations

from datetime import datetime

from player.data import PlayerData
from story.factbook import Fact, clean

# Which scene each room prefers, in the order the journey meets them. If a scene has no data,
# the room takes the next unused scene that does (or stays a plain room).
SLOTS = {"r1": "search_bar", "r2": "desktop", "r4": "names", "r5": "playlist", "r7": "arcade", "r8": "clock"}
FALLBACK_ORDER = ["search_bar", "desktop", "names", "playlist", "arcade", "clock"]

# The question each character asks at the end of their scene, and how each answer moves their trust.
QUESTIONS = {
    "search_bar": ("child", "Those are all yours. Should I delete them?",
                   [("Delete them", 0), ("Keep them", 0), ("Read them to me", 1)]),
    "names": ("archivist", "I carve every name you stop saying. Should I keep carving?",
              [("Keep carving", 1), ("Let them fade", -1)]),
    "arcade": ("shadow", "{hours} hours. Was it worth it?", [("Yes", 0), ("No", 1), ("I don't know", 1)]),
}


def _searches(d: PlayerData, n: int) -> list[str]:
    out: list[str] = []
    for q in d.night_searches + d.searches:
        q2 = clean(q, 48)
        if q2 and "." not in q2.split(" ")[0] and q2.lower() not in {x.lower() for x in out}:
            out.append(q2)
    return out[:n]


def _search_bar(d: PlayerData, facts: list[Fact]) -> dict | None:
    found = _searches(d, 8)
    if len(found) < 3:
        return None
    night = {clean(q, 48) for q in d.night_searches}
    return {"searches": found, "night": [q for q in found if q in night]}


def _desktop(d: PlayerData, facts: list[Fact]) -> dict | None:
    sites = [s.domain for s in d.sites[:6] if clean(s.domain, 30)]
    found = _searches(d, 6)
    if len(sites) < 3 and len(found) < 3:
        return None
    machine = next((f.subject for f in facts if f.kind == "machine"), "")
    games = [g.name for g in d.games[:3] if clean(g.name, 30)]
    return {"sites": sites, "searches": found, "machine": machine, "games": games, "name": d.name}


def _names(d: PlayerData, facts: list[Fact]) -> dict | None:
    names: list[str] = []
    me = d.name.split(" ")[0].lower() if d.name else ""
    for n in d.contacts:
        first = clean(n, 40).split(" ")[0] if clean(n, 40) else ""
        if first and first not in names and first.lower() != me:  # you're in your own contacts, often
            names.append(first)
    if len(names) < 5:
        return None
    return {"names": names[:14], "count": len(d.contacts)}


def _playlist(d: PlayerData, facts: list[Fact]) -> dict | None:
    loops = [s for s in d.recent_tracks if d.recent_tracks.count(s) >= 3]
    top = clean(loops[0] if loops else (d.tracks_short[0].label if d.tracks_short else ""), 50)
    if not top:
        return None
    others = [clean(t.label, 50) for t in d.tracks_short[1:] + d.tracks[:6]]
    songs = [top] + [s for s in dict.fromkeys(others) if s and s != top][:3]
    if len(songs) < 4:
        return None
    faded = clean(d.faded_artist() or "", 40)
    # the right door's place is mixed in deterministically by the song titles themselves
    order = sorted(songs, key=lambda s: sum(map(ord, s)) % 97)
    return {"songs": order, "answer": order.index(top), "faded": faded,
            "hint": "One of these doors plays the song that followed you most this month."}


def _arcade(d: PlayerData, facts: list[Fact]) -> dict | None:
    game = next((g for g in d.games if g.hours >= 10 and clean(g.name, 30)), None)
    if game is None:
        return None
    return {"game": clean(game.name, 30), "hours": round(game.hours)}


def _clock(d: PlayerData, facts: list[Fact]) -> dict | None:
    if d.busiest_hour is None and d.night_share < 0.15:
        return None
    hour = d.busiest_hour if d.busiest_hour is not None else 3
    return {"hour": hour, "night_share": round(d.night_share * 100)}


BUILDERS = {"search_bar": _search_bar, "desktop": _desktop, "names": _names, "playlist": _playlist,
            "arcade": _arcade, "clock": _clock}


def build(d: PlayerData, facts: list[Fact], interview: dict | None = None,
          now: datetime | None = None) -> dict[str, dict]:
    """room id -> scene (kind + data). Rooms without data for any scene are left out."""
    ready = {kind: data for kind, fn in BUILDERS.items() if (data := fn(d, facts)) is not None}
    used: set[str] = set()
    scenes: dict[str, dict] = {}
    for room, kind in SLOTS.items():
        pick = kind if kind in ready and kind not in used else next(
            (k for k in FALLBACK_ORDER if k in ready and k not in used), None)
        if pick is None:
            continue
        used.add(pick)
        scene = {"kind": pick, **ready[pick]}
        if pick in QUESTIONS:
            speaker, question, options = QUESTIONS[pick]
            scene.update(speaker=speaker, question=question.format(hours=f"{scene.get('hours', 0):,}"),
                         options=[o for o, _ in options])
        scenes[room] = scene
    # the chase through the last hall, and the mirror at the heart
    words = _searches(d, 8) or [f.whisper for f in facts if f.whisper][:8]
    scenes["r6"] = {"kind": "chase", "words": words}
    said = [clean(v, 60) for k, v in (interview or {}).items() if k in ("days", "miss", "avoid") and clean(v, 60)]
    scenes["r9"] = {"kind": "mirror", "said": said}
    return scenes


def judge(scene: dict, result: dict) -> tuple[int, str]:
    """(trust change for the scene's character, what they answered in words) for a finished scene."""
    kind = scene.get("kind", "")
    if kind not in QUESTIONS:
        return 0, ""
    options = QUESTIONS[kind][2]
    choice = result.get("choice")
    if not isinstance(choice, int) or not 0 <= choice < len(options):
        return 0, ""
    text, delta = options[choice]
    return delta, text


def dossier(d: PlayerData, facts: list[Fact]) -> list[str]:
    """The opening: what the maze is reading, as terminal lines. Counts and real names only."""
    lines = ["> opening user_profile"]
    if d.name:
        lines.append(f"> subject: {d.name}")
    machine = next((f.subject for f in facts if f.kind == "machine"), "")
    if machine:
        lines.append(f"> machine: {machine}")
    if d.contacts:
        lines.append(f"> contacts: {len(d.contacts)} names")
    if d.games:
        top = max(d.games, key=lambda g: g.hours)
        total = sum(g.hours for g in d.games)
        lines.append(f"> hours: {total:,.0f} in {len(d.games)} games ({top.name}: {top.hours:,.0f})")
    if d.tracks or d.artists:
        lines.append(f"> music: {len(d.tracks)} songs, {len(d.playlists)} playlists, "
                     f"{len(d.artists_long)} old favourites")
    if d.searches:
        lines.append(f"> searches: {len(d.searches)} recent, {len(d.night_searches)} after midnight")
    if d.busiest_hour is not None:
        lines.append(f"> most awake at: {d.busiest_hour:02d}:00")
    lines += ["> building your maze", "> done. come in."]
    return lines


def starring(d: PlayerData, facts: list[Fact]) -> list[str]:
    """The credits: the cast of your journey, which is your own life."""
    seen: list[str] = []
    for f in facts:
        cast = ("game", "faded_artist", "song", "site", "night_search", "busiest_hour", "task", "said_miss")
        if f.kind in cast and f.subject not in seen:
            seen.append(f.subject)
    return seen[:12]

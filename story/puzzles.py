"""Puzzles only the player can solve: questions about their own life.

Answers always come straight from the player's data (never from the AI), so
they're guaranteed correct. Wrong options come from the player's own data when
possible ("which of YOUR songs..."), which makes the question genuinely hard.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from datetime import date

from player.data import PlayerData
from sources.browser import is_sensitive

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]

POPULAR_CHANNELS = [
    "MrBeast", "PewDiePie", "Veritasium", "Kurzgesagt", "Marques Brownlee", "Mark Rober",
    "Vsauce", "Linus Tech Tips", "Dude Perfect", "Smosh", "TED", "Lofi Girl", "BBC News",
    "Fireship", "Gordon Ramsay", "Joe Rogan", "Corridor Crew", "Tom Scott", "CGP Grey",
]
DECOY_PLAYLISTS = [
    "late night drive", "gym hype", "rainy days", "songs for the shower", "focus mode",
    "summer 2019", "sad hours", "road trip", "chill vibes", "throwbacks", "sleep",
]
DECOY_TASKS = [
    "Call the bank", "Renew passport", "Buy a birthday present", "Clean the garage",
    "Reply to that email", "Book a dentist appointment", "Learn to cook something new",
]
POPULAR_SITES = [
    "youtube.com", "google.com", "reddit.com", "wikipedia.org", "instagram.com", "facebook.com", "x.com",
    "amazon.com", "netflix.com", "twitch.tv", "github.com", "linkedin.com", "tiktok.com", "chatgpt.com",
    "stackoverflow.com", "pinterest.com", "imdb.com", "spotify.com", "discord.com", "whatsapp.com",
]
POPULAR_GAMES = [
    "Counter-Strike 2", "Dota 2", "Minecraft", "Fortnite", "League of Legends", "Grand Theft Auto V",
    "Elden Ring", "Stardew Valley", "Apex Legends", "The Witcher 3: Wild Hunt", "Rocket League",
    "Baldur's Gate 3", "Cyberpunk 2077", "Terraria", "Red Dead Redemption 2", "Hollow Knight",
]
GENERIC = [
    ("The more you take, the more you leave behind. What are they?",
     ["Footsteps", "Memories", "Shadows", "Promises"], 0),
    ("What belongs to you, but others use it more than you do?",
     ["Your name", "Your time", "Your voice", "Your face"], 0),
    ("What can you keep after giving it to someone?",
     ["Your word", "A secret", "A gift", "A smile"], 0),
]


@dataclass
class Puzzle:
    id: str
    kind: str
    question: str
    options: list[str]
    answer: int
    truth: str  # what the answer says about the player, for the AI and the ending
    mode: str = "choice"  # "choice": pick one option; "order": put every option in the right order
    order: list[int] = field(default_factory=list)  # "order" mode: option indices, first to last

    def public(self) -> dict:
        """What the game client gets: no answer."""
        return {"id": self.id, "question": self.question, "options": self.options, "mode": self.mode}

    def check(self, choice: int | None = None, order: list[int] | None = None) -> bool:
        if self.mode == "order":
            return list(order or []) == self.order
        return choice == self.answer

    def solution(self) -> str:
        """The right answer, in words."""
        if self.mode == "order":
            return ", then ".join(self.options[i] for i in self.order)
        return self.options[self.answer]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Puzzle:
        return cls(**d)


def _distinct(items, exclude: set[str]) -> list[str]:
    seen, out = set(exclude), []
    for item in items:
        key = item.lower()
        if item and key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _build(rng: random.Random, kind: str, question: str, answer: str, pool: list[str],
           truth: str) -> Puzzle | None:
    decoys = _distinct(pool, {answer.lower()})
    if len(decoys) < 3:
        return None
    options = rng.sample(decoys, 3) + [answer]
    rng.shuffle(options)
    return Puzzle(id="", kind=kind, question=question, options=options,
                  answer=options.index(answer), truth=truth)


def _build_order(rng: random.Random, kind: str, question: str, in_order: list[str], truth: str) -> Puzzle | None:
    """A lock that asks for several of the player's things in the right order."""
    if len(in_order) < 3 or len({x.lower() for x in in_order}) < len(in_order):
        return None
    options = list(in_order)
    while options == in_order:
        rng.shuffle(options)
    return Puzzle(id="", kind=kind, question=question, options=options, answer=0, truth=truth,
                  mode="order", order=[options.index(x) for x in in_order])


def candidate_puzzles(d: PlayerData, rng: random.Random, today: date | None = None) -> list[Puzzle]:
    today = today or date.today()
    found: list[Puzzle | None] = []

    if d.tracks_short:
        top = d.tracks_short[0].label
        others = [t.label for t in d.tracks_short[5:]] + [t.label for t in d.tracks[8:]]
        found.append(_build(rng, "song_of_now", "One song has followed you more than any other this month. "
                            "Which?", top, others, f'Their song of the month is "{top}".'))

    if d.artists_long:
        old = d.artists_long[0]
        others = d.artists_short + d.artists + d.artists_long[6:]
        found.append(_build(rng, "oldest_artist", "One voice has stayed with you longer than all the others. "
                            "Whose?", old, others, f"{old} has been with them for years."))

    loops = [s for s in d.recent_tracks if d.recent_tracks.count(s) >= 3]
    if loops:
        song = loops[0]
        others = [s for s in d.recent_tracks if d.recent_tracks.count(s) == 1]
        found.append(_build(rng, "on_repeat", "You kept playing one of these, over and over. Which?", song,
                            others, f'They had "{song}" on repeat.'))

    birthdays = d.upcoming_birthdays(today, within_days=21)
    if birthdays:
        name = birthdays[0][0].name
        others = [c for c in d.contacts if c != name]
        found.append(_build(rng, "birthday", "Someone's birthday is coming soon. Whose?", name, others,
                            f"{name}'s birthday is coming up."))

    if d.tasks:
        task = rng.choice(d.tasks)
        found.append(_build(rng, "unfinished", "One of these is something you left unfinished. Which?", task,
                            DECOY_TASKS, f'They left "{task}" unfinished.'))

    if d.playlists:
        playlist = rng.choice(d.playlists[:10])
        found.append(_build(rng, "playlist", "One of these is a playlist you made. Which one?", playlist,
                            DECOY_PLAYLISTS, f'They made a playlist called "{playlist}".'))

    if d.channels:
        channel = rng.choice(d.channels[:10])
        pool = [c for c in POPULAR_CHANNELS if c.lower() not in {x.lower() for x in d.channels}]
        found.append(_build(rng, "channel", "You return to one of these again and again. Which?", channel,
                            pool, f"They keep watching {channel}."))

    if d.youtube_watched and d.youtube_watched[0].count >= 2:
        top = max(d.youtube_watched, key=lambda w: w.count)
        others = [w.title for w in d.youtube_watched if w.count < top.count]
        found.append(_build(rng, "watched_video", "One video kept pulling you back this month. Which?", top.title,
                            others, f'They kept rewatching "{top.title}".'))

    played = [g for g in d.games if g.hours > 0]
    if played:
        top_game = played[0]
        own = [g.name for g in d.games if g.hours < top_game.hours] + d.epic_installed
        owned = {g.name.lower() for g in d.games} | {e.lower() for e in d.epic_installed}
        pool = own if len(_distinct(own, {top_game.name.lower()})) >= 3 else (
            own + [g for g in POPULAR_GAMES if g.lower() not in owned])
        found.append(_build(rng, "most_played_game", "You've lost more hours to one of these than any other. "
                            "Which?", top_game.name, pool, f"They've spent {top_game.hours:g} hours in "
                            f"{top_game.name}."))

    if d.sites:
        site = d.sites[0].domain
        top5 = {s.domain.lower() for s in d.sites[:5]}
        pool = [s for s in POPULAR_SITES if s.lower() not in top5]
        found.append(_build(rng, "top_site", "Which of these do you open the most?", site, pool,
                            f"The site they open most is {site}."))

    # An artist who was with them for years but isn't any more.
    artist = d.faded_artist()
    if artist and len(d.artists_short) >= 3:
        found.append(_build(rng, "stopped_artist", "One of these voices used to fill your days, and then you "
                            "stopped listening. Whose?", artist, d.artists_short,
                            f"They listened to {artist} for years, then stopped."))

    # Their songs of the month, in the order they played them most.
    if len(d.tracks_short) >= 4:
        top = [t.label for t in d.tracks_short[:4]]
        found.append(_build_order(rng, "song_ranking", "Put this month's songs in order: the one you played "
                                  "most first.", top, "Their most played songs this month, in order: "
                                  + ", then ".join(f'"{t}"' for t in top) + "."))

    # Their own days, in order (recent past and near future).
    days: dict[str, date] = {}
    for ev in d.past_events + [e for e, _ in d.upcoming_events(today, within_days=30)]:
        if is_sensitive(ev.summary):  # no doctor's appointments or money matters in a lock
            continue
        if ev.summary.lower() not in {k.lower() for k in days} and ev.day not in days.values():
            days[ev.summary] = ev.day
    if len(days) >= 4:
        picked = rng.sample(sorted(days, key=lambda k: days[k]), 4)
        in_order = sorted(picked, key=lambda k: days[k])
        found.append(_build_order(rng, "calendar_order", "Put these days of yours in order, the earliest first.",
                                  in_order, "Their days, in order: " + ", then ".join(f'"{x}"' for x in in_order)
                                  + "."))

    # Which month someone close to them was born in.
    with_birthdays = [b for b in d.birthdays if 1 <= b.month <= 12]
    if with_birthdays:
        b = rng.choice(with_birthdays[:10])
        month = MONTHS[b.month - 1]
        found.append(_build(rng, "birthday_month", f"In which month was {b.name} born?", month, MONTHS,
                            f"{b.name}'s birthday is in {month}."))

    # Something they searched for in the small hours, among their daytime searches.
    night = [q for q in d.night_searches if not is_sensitive(q)]
    if night:
        query = night[0]
        day = [q for q in d.searches if q not in d.night_searches and not is_sensitive(q)]
        found.append(_build(rng, "late_night", "One of these, you searched for after midnight. Which?", query,
                            day, f"After midnight, they searched for '{query}'."))

    return [p for p in found if p]


# Puzzles that say more about a person come first.
PRIORITY = ["on_repeat", "late_night", "watched_video", "stopped_artist", "calendar_order", "oldest_artist",
            "most_played_game", "song_ranking", "birthday_month", "song_of_now", "birthday", "unfinished",
            "top_site", "playlist", "channel"]
# Locks from the same part of someone's life feel repetitive, so a journey takes one of each first.
FAMILY = {"on_repeat": "music", "stopped_artist": "music", "oldest_artist": "music", "song_ranking": "music",
          "song_of_now": "music", "playlist": "music", "late_night": "browsing", "top_site": "browsing",
          "watched_video": "video", "channel": "video", "calendar_order": "days", "birthday": "days",
          "birthday_month": "days", "unfinished": "days", "most_played_game": "games"}


def choose_puzzles(d: PlayerData, rng: random.Random, count: int = 3,
                   today: date | None = None) -> list[Puzzle]:
    pool = sorted(candidate_puzzles(d, rng, today), key=lambda p: PRIORITY.index(p.kind))
    chosen: list[Puzzle] = []
    families: set[str] = set()
    for p in pool:  # one per part of their life first...
        if len(chosen) < count and FAMILY[p.kind] not in families:
            chosen.append(p)
            families.add(FAMILY[p.kind])
    for p in pool:  # ...then whatever is left, if there's room
        if len(chosen) < count and p not in chosen:
            chosen.append(p)
    chosen.sort(key=lambda p: PRIORITY.index(p.kind))
    generic = list(GENERIC)
    rng.shuffle(generic)
    while len(chosen) < count and generic:
        question, options, answer = generic.pop()
        opts = list(options)
        rng.shuffle(opts)
        chosen.append(Puzzle(id="", kind="riddle", question=question, options=opts,
                             answer=opts.index(options[answer]), truth=""))
    # Gentler questions first, the most personal one last.
    chosen.reverse()
    for i, p in enumerate(chosen):
        p.id = f"p{i + 1}"
    return chosen

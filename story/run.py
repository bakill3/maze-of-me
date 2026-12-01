"""One journey through the maze: its structure, state and rules.

The game client (Godot) draws and moves; this decides what things mean.

The loop of each act:
  1. find the act's lost memory (it's the key to the lock),
  2. talk to the act's character: they know what the lock will ask, and hint at it if they trust you,
  3. bring the memory to the locked door and answer its question about your own life,
  4. go deeper. After three acts: the Heart of the Maze, and a final choice.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from llm import fallback
from llm.narrator import Narrator, _clean
from llm.prompts import ACT_TONES, NARRATOR_RULES
from llm.quality import sentence_issue
from player.data import PlayerData
from story import factbook
from story import scenes as scene_book
from story.insights import Insight, find_insights
from story.plan import CHARACTER_BRIEFS, CHARACTER_IDS, ROLES, generate_plan
from story.puzzles import Puzzle, choose_puzzles
from story.safety import CARE_RULES, GENTLE_TONE, SUPPORT_LINE, harms_real_person, is_distressed, is_tender
from utils.logs import describe

log = logging.getLogger(__name__)

RUN_VERSION = 6
READABLE_VERSIONS = {2, 3, 4, 5, 6}  # older saves are archived, not silently dropped
TONES = ["kind", "honest", "playful", "curious", "evasive", "sad", "hostile"]
TONE_TO_MOOD = {"kind": "happy", "playful": "happy", "honest": "neutral", "curious": "neutral",
                "evasive": "neutral", "sad": "sad", "hostile": "angry"}
# How each tone of the player's message moves a character's trust. Kept gentle on purpose:
# one rude line shouldn't ruin a whole act.
TONE_TRUST = {"kind": 1, "honest": 1, "sad": 1, "playful": 0, "curious": 0, "evasive": 0, "hostile": -1}
MIN_WORDS_FOR_TRUST = 3  # "a" or "ok" shouldn't win anyone over
# The player asking how to move on. They always get a plain answer, never a riddle.
ASKING_FOR_HELP = re.compile(
    r"\b(how do i|how to|where|what (?:do|should|now)|next|door|lock|stuck|lost|pass|leave|exit|way out|"
    r"help|hint|progress|go on|move on|let me)\b",
    re.IGNORECASE,
)
SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+")
# Reading the player's tone without asking the AI (so trust works while a reply streams).
KIND_WORDS = re.compile(r"\b(sorry|thank|thanks|love|care|please|friend|glad|hope|forgive|beautiful|kind)\b", re.I)
SAD_WORDS = re.compile(r"\b(sad|tired|lonely|alone|lost|hurt|cry|crying|afraid|scared|empty|miss)\b", re.I)
HINT_TRUST = 1  # trust needed before a character hints at the lock's answer
COMPANION_TRUST = 2  # a character this warm sends their light with you for the rest of the journey
COLD_TRUST = -2  # a character this cold keeps their answers short and won't help with the lock
WARM_ROOMS, COLD_ROOMS = 3, -3  # total trust at which rooms grow lighter, or darker

# Named endings, tracked in the journal. Which one you reach depends on how you walked the maze.
ENDINGS = {
    "whole": ("Everything, Remembered", "Every secret found, every truth known."),
    "shadow": ("The Shadow Keeps the Key", "Cruelty all the way to the heart."),
    "stranger": ("A Stranger Who Knows Your Name", "The maze knew you better than you knew yourself."),
    "lighter": ("Lighter Than Before", "Kind to them, and you set something down at the end."),
    "outward": ("The Door Opens Outward", "They came to trust you."),
    "long_way": ("The Long Way Home", "You walked it mostly alone."),
}
# What a side memory is called, by the kind of fact it holds.
SECRET_NAMES = {
    "faded_artist": "A song you outgrew", "new_obsession": "A new sound", "song_of_now": "This month's song",
    "on_repeat": "The loop", "birthday": "A date you keep", "event": "A day ahead", "unfinished": "The list",
    "playlist": "A playlist's name", "watching": "A familiar channel", "liked_video": "A small like",
    "contacts": "All those names", "genres": "Where your music lives", "night_owl": "The small hours",
    "watch_loop": "The video again", "searches": "Something you asked", "top_site": "The open tab",
    "game_hours": "Lost hours", "late_listening": "Songs after midnight", "past_event": "A day behind you",
    "interview_days": "Your days, in your words", "interview_miss": "Someone you miss",
    "interview_avoid": "What you avoid",
}
GENERIC_SECRETS = [
    ("A light left on", "Someone left a light on in this room, a long time ago. It was you."),
    ("Chalk on the floor", "A child's drawing of a door, and an arrow pointing out. You remember drawing it."),
    ("A held breath", "You notice you've been holding your breath for a long time. You let it go."),
]
SECRET_ROOMS = {1: 2, 2: 1, 3: 2}
FACT_SECRET_NAMES = {
    "busiest_hour": "The hour you keep", "night_share": "After midnight", "late_listening": "The night radio",
    "night_search": "What you typed at night", "search": "Something you asked", "game": "Where the hours went",
    "faded_artist": "A voice you stopped hearing", "song": "The song in your head", "playlist": "A cassette",
    "site": "The open tab", "video": "The rewatch", "channel": "A familiar voice", "task": "The unfinished thing",
    "contacts": "All those names", "said_miss": "What you said at the door", "said_avoid": "The locked door",
    "said_days": "Every day the same", "machine": "The terminal",
}
SECRET_TRUST = 2  # a character this warm (or this talked-to) lets their secret slip
SECRET_AFTER_EXCHANGES = 4
ARC_BEATS = {1: "setup", 2: "turn", 3: "revelation"}

# The narrator notices how you move through the maze. Each remark is made at most once a journey.
REMARKS = {
    "cruel": "Behind you, a door closes harder than it needs to. The maze heard what you said.",
    "kind": "The walls are warmer where you've been kind. You can feel it in the floor.",
    "lingering": "You stayed a long time back there. Something in that room wanted you to.",
    "rushing": "You're running. The maze lets you, but it remembers every room you didn't look at.",
}
RUSH_SECONDS, LINGER_SECONDS = 6.0, 120.0  # act -> offset from the hub: 1 = the character's room, 2 = the memory's
# Small models sometimes miss rudeness entirely, so obvious hostility is also caught here, in code.
HOSTILE = re.compile(
    r"\b(fuck\w*|shit\w*|bitch\w*|asshole|bastard|idiot|stupid|dumb|moron|loser|shut up|go away|"
    r"hate you|kill (?:you|u)|i(?:'ll| will) kill|die\b|screw you|piss off|useless|pathetic|ugly)",
    re.IGNORECASE,
)
OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}

INTERVIEW_QUESTIONS = [
    {"id": "days", "question": "Before you go in... what do you spend your days doing?"},
    {"id": "miss", "question": "Who do you miss?"},
    {"id": "avoid", "question": "What have you been avoiding?"},
]

TALK_SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "tone": {"type": "string", "enum": TONES},
    },
    "required": ["reply", "tone"],
}
ENDING_SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}, "ending": {"type": "string"}},
    "required": ["title", "ending"],
}


# What a room is about decides the glowing objects that furnish it. First match wins.
ROOM_THEMES = [
    ("mirror", r"mirror|reflect|glass|heart|twin|yourself"),
    ("cinema", r"screen|video|film|cinema|watch|tv|television|channel|stream|projector|youtube"),
    ("records", r"song|music|melod|vinyl|record|playlist|radio|tune|album|sing|hum|chorus|cassette|tape"),
    ("calendar", r"calendar|date|birthday|appointment|plan|clock|hour|day|week|deadline|schedule|time"),
    ("arcade", r"game|arcade|play|controller|console|level|pixel|save file|score"),
    ("library", r"book|page|letter|note|word|writ|archive|shel|task|list|code|ink|paper|file|unfinished"),
    ("bedroom", r"child|bed|sleep|dream|toy|drawing|crayon|small room|blanket"),
]


def room_theme(role: str, title: str, description: str) -> str:
    """Pick a room's theme from its role and what the story says it contains."""
    if role == "heart":
        return "mirror"
    text = f"{title} {description}".lower()
    for theme, pattern in ROOM_THEMES:
        if re.search(pattern, text):
            return theme
    return {"hub": "hall", "character": "bedroom", "memory": "library"}.get(role, "hall")


def build_layout(rng: random.Random) -> list[dict]:
    """Ten rooms: three act hubs in a vertical spine, each with two side rooms, then the heart."""
    rooms = [{"id": f"r{i}", "act": act, "role": role, "exits": {}} for i, (role, act) in enumerate(ROLES)]

    def link(a: int, direction: str, b: int, lock: str | None = None) -> None:
        rooms[a]["exits"][direction] = {"to": f"r{b}", "lock": lock}
        rooms[b]["exits"][OPPOSITE[direction]] = {"to": f"r{a}", "lock": None}

    for act in (1, 2, 3):
        hub = 3 * (act - 1)
        sides = ["W", "E"]
        rng.shuffle(sides)
        link(hub, sides[0], hub + 1)  # character room
        link(hub, sides[1], hub + 2)  # memory room
        link(hub, "N", hub + 3, lock=f"p{act}")  # next hub (or the heart) behind this act's puzzle
        rooms[hub]["puzzle"] = f"p{act}"
        rooms[hub + 1]["character"] = CHARACTER_IDS[act - 1]
        rooms[hub + 2]["memory"] = f"m{act}"
    rooms[9]["characters"] = list(CHARACTER_IDS)
    return rooms


def classify_tone(text: str) -> str:
    """How the player spoke, from their words alone."""
    if is_distressed(text):
        return "sad"
    if HOSTILE.search(text):
        return "hostile"
    if SAD_WORDS.search(text):
        return "sad"
    if KIND_WORDS.search(text):
        return "kind"
    if text.strip().endswith("?"):
        return "curious"
    return "evasive" if len(text.split()) < MIN_WORDS_FOR_TRUST else "honest"


def migrate(d: dict) -> dict:
    """Bring an older save up to the current format."""
    if d.get("version") == 2:
        d.setdefault("ending_draft", None)
        d["version"] = 3
    if d.get("version") == 3:
        d.setdefault("secrets", {})  # older journeys simply have no secrets to find
        d.setdefault("secrets_found", [])
        d.setdefault("previous", None)
        d["version"] = 4
    if d.get("version") == 4:
        d.setdefault("haunting", {})  # journeys from before the fact book simply have none
        d.setdefault("welcome", "")
        d["version"] = 5
    if d.get("version") == 5:
        for key, empty in (("scenes", {}), ("scenes_done", []), ("choices", {}), ("dossier", []), ("starring", [])):
            d.setdefault(key, empty)  # older journeys have no scenes: their rooms stay as they were
        d["version"] = 6
    return d


def apply_haunting(plan: dict, haunting: dict) -> None:
    """Make sure every room is about its real fact. The AI's description is kept only if it names
    the fact; otherwise the fact's own sentence replaces it. Repeated rooms get their fact's title."""
    seen_titles: set[str] = set()
    seen_text: set[str] = set()
    for room, h in zip(plan["rooms"], haunting.get("rooms", []), strict=False):
        anchor = h.get("anchor")
        if not anchor:
            if room.get("title", "") in seen_titles:  # no fact to name it after: at least don't repeat
                room["title"] = next(f"{room['title']}, {w}" for w in ("Deeper", "Deepest", "Again", "Once More",
                                                                       "Still") if f"{room['title']}, {w}"
                                     not in seen_titles)
            seen_titles.add(room.get("title", ""))
            continue
        text = room.get("description", "")
        if anchor["subject"].lower() not in text.lower() or text in seen_text:
            room["description"] = anchor["line"]
        if room.get("title", "") in seen_titles:
            room["title"] = factbook.room_title(anchor)
        seen_titles.add(room["title"])
        seen_text.add(room["description"])


def make_secrets(insights: list[Insight], rng: random.Random) -> dict[str, dict]:
    """Three side memories, one per act, hidden behind cold flames. Made from smaller true facts
    (the biggest ones already shape the story), or gentle generic ones when data is thin."""
    small = [i for i in insights if i.kind not in ("night", "previous_run")][3:]
    generic = list(GENERIC_SECRETS)
    rng.shuffle(generic)
    secrets = {}
    for act in (1, 2, 3):
        if small:
            insight = small.pop(0)
            name, text = SECRET_NAMES.get(insight.kind, "A small, true thing"), insight.text
        else:
            name, text = generic.pop()
        room = f"r{3 * (act - 1) + SECRET_ROOMS[act]}"
        secrets[f"s{act}"] = {"name": name, "text": text, "room": room}
    return secrets


def people_mentioned(data: PlayerData, insights: list[Insight], puzzles: list[Puzzle]) -> list[str]:
    """Real people the story may name (from the facts it was given), so lines about them stay kind."""
    told = " ".join(i.text for i in insights) + " " + " ".join(o for p in puzzles for o in p.options)
    return sorted({b.name for b in data.birthdays if b.name and b.name in told})


def previous_text(previous: dict | None) -> str:
    """One line about their last journey, for the story and the characters ("last time you...")."""
    if not previous:
        return ""
    parts = [f'Last time they walked the maze ("{previous.get("title", "")}"), it ended in '
             f'"{previous.get("ending_name") or previous.get("ending", "")}".']
    if previous.get("left_behind"):
        parts.append(f"They left {previous['left_behind']} behind at the heart.")
    if previous.get("tone"):
        parts.append(f"They mostly spoke {previous['tone']}ly." if previous["tone"] in ("kind", "honest", "playful")
                     else f"They were mostly {previous['tone']}.")
    return " ".join(parts)


def interview_insights(answers: dict | None) -> list[Insight]:
    """What the player told the maze at the door. The most personal material there is."""
    answers = answers or {}
    out = []
    texts = {
        "days": "When asked what they spend their days doing, they said: \"{}\".",
        "miss": "When asked who they miss, they said: \"{}\".",
        "avoid": "When asked what they've been avoiding, they said: \"{}\".",
    }
    for key, template in texts.items():
        value = " ".join(str(answers.get(key, "")).split())[:160]
        if value:
            out.append(Insight(f"interview_{key}", template.format(value), 10, value))
    return out


@dataclass
class Run:
    seed: int
    player_name: str
    plan: dict
    layout: list[dict]
    puzzles: dict[str, Puzzle]
    insights: list[dict]
    interview: dict = field(default_factory=dict)
    characters: dict[str, dict] = field(default_factory=dict)  # id -> {trust, history}
    solved: dict[str, bool] = field(default_factory=dict)  # puzzle id -> answered correctly?
    inventory: list[str] = field(default_factory=list)  # memory ids
    visited: list[str] = field(default_factory=list)
    current: str = "r0"
    light: float = 100.0  # the lantern, 0-100; the game client burns it down and refills it
    tones: list[str] = field(default_factory=list)
    ending: dict | None = None
    ending_draft: dict | None = None  # written in the background once every lock is open
    secrets: dict[str, dict] = field(default_factory=dict)  # id -> {name, text, room}
    haunting: dict = field(default_factory=dict)  # the fact book spread over the maze (story/factbook.py)
    welcome: str = ""  # the first thing the maze says: the day, the time, what it knows
    scenes: dict = field(default_factory=dict)  # room id -> scripted scene (story/scenes.py)
    scenes_done: list[str] = field(default_factory=list)
    choices: dict = field(default_factory=dict)  # scene kind -> {"question", "answer"}
    dossier: list[str] = field(default_factory=list)  # the opening terminal: what the maze read
    starring: list[str] = field(default_factory=list)  # the credits: the cast of your life
    secrets_found: list[str] = field(default_factory=list)
    previous: dict | None = None  # a short summary of their last finished journey
    gentle: bool = False  # they seem to be going through something hard: everything turns soft
    support_shown: bool = False
    remarks: list[str] = field(default_factory=list)  # narrator remarks already made
    people: list[str] = field(default_factory=list)  # real names the story may mention (kept kind)
    _entered_at: float = field(default=0.0, repr=False, compare=False)  # not saved: timing only
    _stays: list[float] = field(default_factory=list, repr=False, compare=False)
    _since_remark: int = field(default=99, repr=False, compare=False)

    # ------------------------------------------------------------------ creation
    @classmethod
    def new(cls, data: PlayerData, narrator: Narrator, rng: random.Random | None = None,
            interview: dict | None = None, previous: dict | None = None) -> Run:
        rng = rng or random.Random()
        insights: list[Insight] = interview_insights(interview) + find_insights(data)
        if previous_text(previous):
            insights.append(Insight("previous_run", previous_text(previous), 6))
        insights.sort(key=lambda i: -i.weight)
        puzzles = choose_puzzles(data, rng)
        gentle = any(is_distressed(str(v)) for v in (interview or {}).values())
        facts = factbook.build(data, interview)
        haunting = factbook.haunt(facts, rng)
        anchors = [(h["anchor"] or {}).get("line", "") for h in haunting["rooms"]]
        plan = generate_plan(narrator, data.name, insights, [p.truth for p in puzzles if p.truth], rng,
                             real_names=data.contacts, gentle=gentle, anchors=anchors)
        apply_haunting(plan, haunting)
        secrets = make_secrets(insights, rng)
        for sid, fact in zip(["s1", "s2", "s3"], haunting["secrets"], strict=False):
            secrets[sid]["name"] = SECRET_NAMES.get(fact["kind"], FACT_SECRET_NAMES.get(fact["kind"],
                                                                                      "A small, true thing"))
            secrets[sid]["text"] = fact["line"]
        run = cls(
            seed=rng.randrange(2**31), player_name=data.name, plan=plan, layout=build_layout(rng),
            puzzles={p.id: p for p in puzzles},
            insights=[{"kind": i.kind, "text": i.text} for i in insights[:10]],
            interview=dict(interview or {}),
            characters={cid: {"trust": 0, "history": []} for cid in CHARACTER_IDS},
            secrets=secrets,
            haunting=haunting,
            welcome=factbook.welcome(data, facts),
            scenes=scene_book.build(data, facts, interview),
            dossier=scene_book.dossier(data, facts),
            starring=scene_book.starring(data, facts),
            previous=dict(previous) if previous else None,
            gentle=gentle,
            people=people_mentioned(data, insights, puzzles),
        )
        run.visited.append("r0")
        return run

    # ------------------------------------------------------------------ views
    def room(self, room_id: str) -> dict:
        for r in self.layout:
            if r["id"] == room_id:
                return r
        raise KeyError(f"unknown room {room_id}")

    def character_info(self, cid: str) -> dict:
        return self.plan["characters"][CHARACTER_IDS.index(cid)]

    def _room_haunt(self, room_id: str) -> dict:
        rooms = self.haunting.get("rooms") or []
        i = int(room_id[1:])
        return rooms[i] if i < len(rooms) and rooms[i].get("anchor") else {}

    @property
    def warmth(self) -> int:
        """How the characters feel about them, all together."""
        return sum(c["trust"] for c in self.characters.values())

    def companions(self) -> list[str]:
        """Characters warm enough to send their light along."""
        return [cid for cid in CHARACTER_IDS if self.characters[cid]["trust"] >= COMPANION_TRUST]

    def lantern_text(self, room: dict) -> str:
        """Words written on the floor that only show up in lantern light."""
        if room.get("puzzle") and room["puzzle"] in self.puzzles:
            p = self.puzzles[room["puzzle"]]
            if p.mode == "order":
                return f'First comes "{p.options[p.order[0]][:28]}".'
            wrong = next(o for i, o in enumerate(p.options) if i != p.answer)
            return f"Whatever it asks, it isn't \"{wrong[:28]}\"."  # rules out one, gives nothing away
        if any(s["room"] == room["id"] for s in self.secrets.values()):
            return "Three cold flames. Wake them with your light."
        return ""

    @property
    def stage(self) -> int:
        """The act the player is working on: 1-3, or 4 once every lock is open."""
        return min(len(self.solved), 3) + 1

    def objective(self) -> str:
        """One plain sentence: what to do next. Shown at all times."""
        if self.ending is not None:
            return ""
        if self.current == "r9":
            return "Stand at the heart and answer it."
        act = self.stage
        if act == 4:
            return "Go north, to the Heart of the Maze."
        memory, cid = f"m{act}", CHARACTER_IDS[act - 1]
        name = self.character_info(cid)["name"]
        if memory not in self.inventory:
            if not self.characters[cid]["history"]:
                return f"Find the memory lost in this part of the maze. {name} is waiting nearby."
            return "Find the memory lost in this part of the maze."
        if self.characters[cid]["trust"] < HINT_TRUST:
            return f"Bring the memory to the locked door. {name} knows what it will ask, if you earn their trust."
        return "Bring the memory to the locked door and answer it."

    def public(self) -> dict:
        """Everything the game client needs to build and restore the maze (no puzzle answers)."""
        rooms = []
        for r, text in zip(self.layout, self.plan["rooms"], strict=True):
            exits = {}
            for d, e in r["exits"].items():
                locked = bool(e["lock"]) and e["lock"] not in self.solved
                exits[d] = {"to": e["to"], "lock": e["lock"], "locked": locked}
            rooms.append({
                "id": r["id"], "act": r["act"], "role": r["role"], "title": text["title"],
                "description": text["description"], "mood": text["mood"], "exits": exits,
                "theme": self._room_haunt(r["id"]).get("theme") or room_theme(r["role"], text["title"],
                                                                                text["description"]),
                "writings": self._room_haunt(r["id"]).get("writings", []),
                "scene": self.scenes.get(r["id"]) if r["id"] not in self.scenes_done else None,
                "labels": self._room_haunt(r["id"]).get("labels", []),
                "character": r.get("character"), "characters": r.get("characters", []),
                "memory": r.get("memory"), "puzzle": r.get("puzzle"),
                "secret": next((sid for sid, s in self.secrets.items() if s["room"] == r["id"]), None),
                "lantern_text": self.lantern_text(r),
            })
        return {
            "title": self.plan["title"],
            "premise": self.plan["premise"],
            "lost_thing": self.plan["lost_thing"],
            "final_question": self.plan["final_question"],
            "player_name": self.player_name,
            "rooms": rooms,
            "characters": {
                cid: {**self.character_info(cid), "trust": self.characters[cid]["trust"],
                      "met": bool(self.characters[cid]["history"])}
                for cid in CHARACTER_IDS
            },
            "memories": {f"m{i + 1}": m for i, m in enumerate(self.plan["memories"])},
            "puzzles": {pid: p.public() for pid, p in self.puzzles.items()},
            "secrets": {sid: {"name": s["name"], "text": s["text"], "room": s["room"]}
                        for sid, s in self.secrets.items()},
            "endings": {k: name for k, (name, _) in ENDINGS.items()},
            "whispers": list(self.haunting.get("whispers", [])),
            "dossier": list(self.dossier),
            "choices": {k: dict(v) for k, v in self.choices.items()},
            "starring": list(self.starring),
            "welcome": self.welcome,
            "state": self.state(),
        }

    def state(self) -> dict:
        return {"current": self.current, "visited": self.visited, "solved": self.solved,
                "inventory": self.inventory, "finished": self.ending is not None,
                "light": self.light, "objective": self.objective(), "secrets_found": self.secrets_found,
                "warmth": self.warmth, "companions": self.companions(), "gentle": self.gentle}

    # ------------------------------------------------------------------ actions
    def enter(self, room_id: str, light: float | None = None, now: float | None = None) -> dict:
        room = self.room(room_id)
        if room_id not in self.visited:
            self.visited.append(room_id)
        changed = room_id != self.current
        self.current = room_id
        if light is not None:
            self.light = max(0.0, min(100.0, float(light)))
        remark = self._remark(time.monotonic() if now is None else now) if changed else ""
        return self.plan["rooms"][int(room_id[1:])] | {"act": room["act"], "remark": remark}

    def _remark(self, now: float) -> str:
        """Something the narrator notices about how they're walking the maze (or "")."""
        if self._entered_at:
            self._stays = (self._stays + [now - self._entered_at])[-3:]
        self._entered_at = now
        self._since_remark += 1
        if self._since_remark < 3 or self.ending is not None:
            return ""
        recent = self.tones[-4:]
        wanted = []
        if recent.count("hostile") >= 2 and not self.gentle:
            wanted.append("cruel")
        if sum(t in ("kind", "honest") for t in recent) >= 2:
            wanted.append("kind")
        if self._stays and self._stays[-1] >= LINGER_SECONDS:
            wanted.append("lingering")
        if len(self._stays) == 3 and max(self._stays) < RUSH_SECONDS and not self.gentle:
            wanted.append("rushing")
        for kind in wanted:
            if kind not in self.remarks:
                self.remarks.append(kind)
                self._since_remark = 0
                return REMARKS[kind]
        return ""

    def talk(self, narrator: Narrator, cid: str, text: str) -> dict:
        """One exchange, all at once (used when streaming isn't available, and by tests)."""
        ctx = self.talk_prepare(cid, text, plain=False)
        data = narrator._ask(ctx["system"], ctx["user"], TALK_SCHEMA, temperature=0.85, max_tokens=200) or {}
        reply = _clean(data.get("reply"), 400)
        for sentence in SENTENCE_SPLIT.split(reply):
            self.accept_sentence(ctx, sentence)
        joined = " ".join(ctx["sentences"])
        if ctx["help"] and not re.search(r"\b(door|lock|memory|north|room)\b", joined, re.I):
            ctx["sentences"].insert(0, ctx["help"])  # never leave someone stuck behind a riddle
        tone = data.get("tone") if data.get("tone") in TONES else None
        return self.talk_finish(ctx, narrator, model_tone=tone)

    def talk_prepare(self, cid: str, text: str, plain: bool = True) -> dict:
        """Everything needed to ask a character for a reply. `plain` asks for spoken words only
        (for streaming); otherwise for JSON with a tone label."""
        if cid not in self.characters:
            raise KeyError(f"unknown character {cid}")
        text = " ".join(text.split())[:300]
        support = ""
        if is_distressed(text):
            self.gentle = True
            if not self.support_shown:
                self.support_shown = True
                support = SUPPORT_LINE
        info = self.character_info(cid)
        state = self.characters[cid]
        act = CHARACTER_IDS.index(cid) + 1
        system, user = self._talk_prompt(cid, info, state, act, text, plain=plain)
        said = {self._norm(x) for x in SENTENCE_SPLIT.split(info["opening_line"])}
        for h in state["history"]:
            said.update(self._norm(x) for x in SENTENCE_SPLIT.split(h["reply"]))
        return {"cid": cid, "text": text, "info": info, "state": state, "act": act, "system": system,
                "user": user, "said": said, "sentences": [], "rejected": 0, "support": support,
                "help": self.guidance() if ASKING_FOR_HELP.search(text) else ""}

    def accept_sentence(self, ctx: dict, sentence: str) -> str:
        """Clean one sentence of a reply; returns "" if it's junk or a repeat."""
        sentence = _clean(sentence, 300)
        name = ctx["info"]["name"].lower()
        if not ctx["sentences"] and sentence.lower().startswith(name + ":"):
            sentence = sentence[len(name) + 1:].strip()
        sentence = sentence.strip('"“”')
        key = self._norm(sentence)
        if not key or key in ctx["said"]:
            return ""
        if sentence_issue(sentence) or harms_real_person(sentence, self.people):
            ctx["rejected"] = ctx.get("rejected", 0) + 1  # generic, assistant-like, or unkind to someone real
            return ""
        ctx["said"].add(key)
        ctx["sentences"].append(sentence)
        return sentence

    def talk_finish(self, ctx: dict, narrator: Narrator, model_tone: str | None = None) -> dict:
        """Record the exchange: tone, trust, history. Falls back to a hand-written line if needed."""
        state, text = ctx["state"], ctx["text"]
        reply = " ".join(ctx["sentences"]).strip()
        if not reply:
            reply = self._fallback_reply(narrator, ctx["cid"], state)
            ctx["sentences"] = [reply]
            ctx["fallback"] = True
        tone = model_tone or classify_tone(text)
        if HOSTILE.search(text):
            tone = "hostile"
        if is_distressed(text):
            tone = "sad"  # someone hurting is never "cruel", whatever words they use
        change = TONE_TRUST[tone]
        if change > 0 and len(text.split()) < MIN_WORDS_FOR_TRUST:
            change = 0
        if tone == "hostile" and self.tones[-1:] == ["hostile"]:
            change = -2  # repeated cruelty cuts deeper
        state["trust"] = max(-5, min(5, state["trust"] + change))
        state["history"].append({"player": text, "reply": reply, "tone": tone})
        self.tones.append(tone)
        out = {"reply": reply, "sentences": list(ctx["sentences"]), "tone": tone, "trust": state["trust"],
               "trust_change": change, "objective": self.objective(), "gentle": self.gentle}
        if ctx.get("support"):
            out["support"] = ctx["support"]
        return out

    @staticmethod
    def _norm(sentence: str) -> str:
        return re.sub(r"[^a-z0-9 ]", "", sentence.lower()).strip()

    def _without_repeats(self, reply: str, info: dict, state: dict) -> str:
        """Drop any sentence this character has already said. Small models love to loop."""
        said = {self._norm(x) for x in SENTENCE_SPLIT.split(info["opening_line"])}
        for h in state["history"]:
            said.update(self._norm(x) for x in SENTENCE_SPLIT.split(h["reply"]))
        kept = [x for x in SENTENCE_SPLIT.split(reply) if x and self._norm(x) not in said]
        return " ".join(kept).strip()

    def guidance(self) -> str:
        """Plain directions to the next step, in words a character can say."""
        act = self.stage
        if self.current == "r9":
            return "Go to the heart in the middle of this room and answer it."
        if act == 4:
            return "Go back to the hall and take the door to the north. The heart is waiting."
        memory = f"m{act}"
        hub = f"r{3 * (act - 1)}"
        if memory not in self.inventory:
            mem_room = next(r for r in self.layout if r.get("memory") == memory)
            side = next(d for d, e in self.room(hub)["exits"].items() if e["to"] == mem_room["id"])
            where = {"W": "west", "E": "east"}.get(side, "other")
            return f"Your memory is in the room to the {where} of the hall. Pick it up."
        if self.current != hub:
            return "Take your memory back to the hall and touch the locked door to the north."
        return "Touch the locked door to the north with your memory, and answer what it asks."

    def _fallback_reply(self, narrator: Narrator, cid: str, state: dict) -> str:
        """A hand-written line in this character's voice that they haven't said yet."""
        used = {h["reply"] for h in state["history"]}
        pool = fallback.GENTLE if self.gentle else fallback.REPLIES.get(cid, [])
        options = [r for r in pool if r not in used]
        options += [r for p in fallback.REPLIES.values() for r in p if r not in used and r not in options]
        return narrator.rng.choice(options[:3]) if options else "..."

    def _talk_prompt(self, cid: str, info: dict, state: dict, act: int, text: str,
                     plain: bool = False) -> tuple[str, str]:
        puzzle = self.puzzles.get(f"p{act}")
        answer = puzzle.options[puzzle.answer] if puzzle else ""
        tone = GENTLE_TONE if self.gentle else ACT_TONES[act]
        voice = f"How you talk: {info['voice']}\n" if info.get("voice") else ""
        system = (
            f"{NARRATOR_RULES}\n\n{tone}\n\n{CARE_RULES}\n\n"
            f"You are {info['name']}: {CHARACTER_BRIEFS[cid]}.\n"
            f"Personality: {info['personality']}\nWhat you want from the player: {info['want']}\n{voice}\n"
            "Rules:\n"
            "- Reply in 1 to 3 short sentences (under 45 words), in character, speaking directly to the player.\n"
            "- React to HOW they treat you. If they are cruel or threatening, show it: hurt, cold, or (if you "
            "are the Shadow) amused. Never ignore it, never lecture.\n"
            "- Be concrete and unsettling: say the real details you know about them, exactly (names, numbers, "
            "titles, times). The fear comes from how much you know, never from cruelty.\n"
            "- First answer what they actually just said. Never ignore it to recite a riddle.\n"
            "- Never say vague things like 'your silence', 'who you are', 'the truth', 'you stopped looking', "
            "'you know what you've been avoiding'.\n"
            "- Shape of a good line: one exact fact from your list, then one pointed question about it. "
            "Never invent a number, date, title or event that isn't in your list.\n"
            "- You may answer with a question.\n"
            + ("- Reply with only the words you say: no name, no quotes, no stage directions."
               if plain else "- tone: label the PLAYER's last message with one word.")
        )
        known = "\n".join(f"- {i['text']}" for i in self.insights[:4]) or "- nothing yet"
        mine = [f["line"] for f in (self.haunting.get("characters") or {}).get(cid, [])]
        if mine:
            known += ("\nThings only you know about them, exactly. Bring them up plainly, with the exact names, "
                      "numbers and titles, like someone who has been watching them for a long time:\n"
                      + "\n".join(f"- {line}" for line in mine))
        lines = [
            f"Journey: {self.plan['title']}. They are looking for: {self.plan['lost_thing']}.",
            f"What you know about them (real):\n{known}",
            "Their goal in this act: find the lost memory in a nearby room, bring it to the locked door, "
            "and answer the question the lock asks. If they seem lost or ask what to do, tell them plainly, "
            "in your own voice.",
        ]
        if puzzle and f"p{act}" not in self.solved:
            lines.append(f'The lock in this act will ask: "{puzzle.question}" The true answer is "{answer}".')
            if state["trust"] >= HINT_TRUST:
                lines.append(f'You trust them now: give a clear hint pointing to "{answer}" '
                             "(you may even say it, if they ask directly).")
            else:
                lines.append("You don't trust them enough yet to help with the lock. If they ask, say so, "
                             "and tell them what would change your mind.")
        truths = [("knew" if ok else "did NOT know") + f": {self.puzzles[p].truth}"
                  for p, ok in self.solved.items() if self.puzzles[p].truth]
        if truths:
            lines.append("What the maze tested them on:\n" + "\n".join(f"- {t}" for t in truths))
        others = [
            f'- To {self.character_info(o)["name"]} they said: "{h["player"]}"'
            for o in CHARACTER_IDS if o != cid for h in self.characters[o]["history"][-2:]
        ]
        if others:
            lines.append("You overheard them talking to others:\n" + "\n".join(others))
        beat = (self.plan.get("arc") or {}).get(ARC_BEATS[act])
        if beat:
            lines.append(f"Where the story is now: {beat}")
        if info.get("secret"):
            if state["trust"] >= SECRET_TRUST or len(state["history"]) >= SECRET_AFTER_EXCHANGES:
                lines.append(f"Your secret, which you may now let slip, gently and in your own words: {info['secret']}")
            else:
                lines.append(f"You have a secret ({info['secret']}). Don't tell it yet; at most hint that "
                             "there's something you're not saying.")
        tender = [i["text"] for i in self.insights if i["kind"].startswith("interview_") and is_tender(i["text"])]
        if tender:
            lines.append("Tender (handle with great care, never for scares): " + " ".join(tender))
        if self.gentle:
            lines.append("They may be hurting right now. Be kind, slow and simple. No riddles, no tests.")
        lines.append(f"Your trust in them: {state['trust']} (from -5 to 5).")
        if state["trust"] <= COLD_TRUST:
            lines.append("They have hurt you. You are cold now: short answers, no warmth. (If they ask how to "
                         "move on, still tell them plainly.)")
        elif state["trust"] >= COMPANION_TRUST:
            lines.append("You are fond of them now, and your light walks with them. Let it show.")
        if self.previous:
            lines.append(previous_text(self.previous) + " You may remember it, and notice if they've changed.")
        if state["history"]:
            lines.append("Your conversation so far:")
            for h in state["history"][-6:]:
                lines += [f"Player: {h['player']}", f"{info['name']}: {h['reply']}"]
        else:
            lines.append(f'You already greeted them with: "{info["opening_line"]}"')
        if ASKING_FOR_HELP.search(text):
            lines.append(f"(They are asking how to move on. Your first sentence must plainly say: "
                         f"\"{self.guidance()}\" Then you may add one line in character.)")
        lines.append("Never repeat a sentence you have already said.")
        if is_distressed(text):
            lines.append("(Their next message sounds like real pain. Be gentle and warm. Don't treat it as a "
                         "game, don't joke, don't test them.)")
        elif HOSTILE.search(text):
            lines.append("(Their next message is cruel. React to the cruelty itself, in character. "
                         "Do not change the subject.)")
        lines.append(f"Player: {text}")
        return system, "\n".join(lines)

    def answer(self, puzzle_id: str, choice: int | None = None, order: list[int] | None = None) -> dict:
        puzzle = self.puzzles[puzzle_id]
        memory = f"m{puzzle_id[1:]}"
        if puzzle_id in self.solved:
            return {"correct": self.solved[puzzle_id], "line": "The lock is already open.",
                    "answer": puzzle.answer, "objective": self.objective()}
        if memory not in self.inventory:
            return {"needs_memory": True, "line": "The lock is cold. It wants a memory you haven't found yet.",
                    "objective": self.objective()}
        correct = puzzle.check(choice, order)
        self.solved[puzzle_id] = correct
        if correct:
            line = "The lock turns at once. It recognised you."
        elif puzzle.kind == "riddle":
            line = f"The lock sighs and opens anyway. The answer was: {puzzle.solution()}."
        elif puzzle.mode == "order":
            line = f'The lock opens anyway, slowly. "You don\'t remember the order?" It was: {puzzle.solution()}.'
        else:
            line = f'The lock opens anyway, slowly. "You didn\'t know?" The answer was {puzzle.solution()}.'
        return {"correct": correct, "line": line, "answer": puzzle.answer, "objective": self.objective()}

    def complete_scene(self, room_id: str, result: dict | None = None) -> dict:
        """A scene was played to its end: record it (it won't replay), apply what was chosen,
        and hand over the room's memory if the scene was guarding it."""
        scene = self.scenes.get(room_id)
        if scene is None:
            raise KeyError(f"no scene in {room_id}")
        result = result or {}
        out: dict = {}
        if room_id not in self.scenes_done:
            self.scenes_done.append(room_id)
            delta, answer = scene_book.judge(scene, result)
            if answer:
                cid = scene["speaker"]
                state = self.characters[cid]
                state["trust"] = max(-5, min(5, state["trust"] + delta))
                self.choices[scene["kind"]] = {"question": scene["question"], "answer": answer}
                out.update(character=cid, trust=state["trust"], trust_change=delta, answer=answer)
        memory = self.room(room_id).get("memory")
        if memory and memory not in self.inventory:
            self.inventory.append(memory)
            out["memory"] = self.plan["memories"][int(memory[1:]) - 1]
        return out | {"inventory": self.inventory, "objective": self.objective()}

    def find_secret(self, secret_id: str) -> dict:
        secret = self.secrets[secret_id]
        if secret_id not in self.secrets_found:
            self.secrets_found.append(secret_id)
        return {"secret": {"name": secret["name"], "text": secret["text"]}, "found": len(self.secrets_found),
                "total": len(self.secrets), "objective": self.objective()}

    def ending_kind(self, left: str | None) -> str:
        """Which named ending this journey reaches."""
        known = sum(self.solved.values())
        cruel = self.tones.count("hostile")
        if self.secrets and len(self.secrets_found) == len(self.secrets) and known == len(self.puzzles):
            return "whole"
        if self.warmth <= -4 or cruel >= 4:
            return "shadow"
        if known <= 1:
            return "stranger"
        if left and self.warmth >= 2:
            return "lighter"
        if self.warmth >= 2:
            return "outward"
        return "long_way"

    def pickup(self, memory_id: str) -> dict:
        index = int(memory_id[1:]) - 1
        memory = self.plan["memories"][index]
        if memory_id not in self.inventory:
            self.inventory.append(memory_id)
        return {"memory": memory, "inventory": self.inventory, "objective": self.objective()}

    def _ending_facts(self, left: str | None, kept: list[str], draft: bool) -> list[str]:
        trust = {self.character_info(c)["name"]: self.characters[c]["trust"] for c in CHARACTER_IDS}
        known = sum(self.solved.values())
        dominant = max(set(self.tones), key=self.tones.count) if self.tones else "quiet"
        said = [h["player"] for c in CHARACTER_IDS for h in self.characters[c]["history"]][-5:]
        facts = [
            f"Journey: {self.plan['title']}. They were looking for: {self.plan['lost_thing']}.",
            "What the maze knew about them:\n" + "\n".join(f"- {i['text']}" for i in self.insights[:5]),
            f"Questions about themselves answered correctly: {known} of {len(self.puzzles)}.",
            "Truths they missed: " + ("; ".join(self.puzzles[p].truth for p, ok in self.solved.items()
                                                if not ok and self.puzzles[p].truth) or "none"),
            "How much each character came to trust them (-5..5): "
            + ", ".join(f"{n} {t}" for n, t in trust.items()),
            f"How they mostly spoke: {dominant}.",
            "Things they said: " + (" | ".join(said) or "almost nothing"),
            "What they answered when the characters asked: "
            + ("; ".join(f'"{c["question"]}" - "{c["answer"]}"' for c in self.choices.values()) or "nothing"),
            "Secret side memories they uncovered: "
            + ("; ".join(self.secrets[s]["text"] for s in self.secrets_found) or "none"),
        ]
        if self.previous:
            facts.append(previous_text(self.previous) + " Notice, gently, whether they've changed.")
        if draft:
            facts.append("Their final choice at the heart is still to come: do not mention what they keep "
                         "or leave behind.")
        else:
            facts += [f"Memories they carry out: {', '.join(kept) or 'none'}.",
                      f"What they chose to leave behind at the heart: {left or 'nothing, they kept everything'}."]
        return facts

    def _ending_system(self) -> str:
        return f"{NARRATOR_RULES}\n\n{GENTLE_TONE if self.gentle else ACT_TONES[3]}\n\n{CARE_RULES}"

    def draft_ending(self, narrator: Narrator, should_abort=None) -> dict | None:
        """Write the ending ahead of time (streamed, so it can step aside for the player)."""
        system = self._ending_system()
        user = "\n".join(self._ending_facts(None, [], draft=True) + [
            "",
            "Write their ending. First line: its title, 2 to 5 words. Then a blank line. Then 120-160 words, "
            "second person, honest and warm, reflecting how they treated the three characters back to them "
            "and naming the real details. No cliches. End with one short line on its own.",
        ])
        text = "".join(narrator.stream(system, user, temperature=0.8, max_tokens=500, should_abort=should_abort))
        title, _, body = text.strip().partition("\n")
        body = _clean(body, 2200, paragraphs=True)
        if len(body.split()) < 40:
            return None
        self.ending_draft = {"title": _clean(title, 60).strip("# "), "ending": body}
        return self.ending_draft

    def _coda(self, left: str | None) -> str:
        if left:
            return f"At the very end, you set down {left}. The room breathes easier without it."
        return "You keep everything you carried. Some things are worth the weight."

    def finish(self, narrator: Narrator, leave_behind: str | None) -> dict:
        if self.ending is not None:
            return self.ending
        kept = [self.plan["memories"][int(m[1:]) - 1]["name"] for m in self.inventory if m != leave_behind]
        left = (self.plan["memories"][int(leave_behind[1:]) - 1]["name"]
                if leave_behind and leave_behind in self.inventory else None)
        trust = {self.character_info(c)["name"]: self.characters[c]["trust"] for c in CHARACTER_IDS}
        base = self._fallback_ending(left, sum(self.solved.values()), trust)
        kind = self.ending_kind(left)
        named = {"kind": kind, "name": ENDINGS[kind][0], "secrets": len(self.secrets_found)}
        if self.ending_draft:
            # Instant: the draft was written while they walked to the heart; add their final choice.
            paragraphs = self.ending_draft["ending"].split("\n\n")
            paragraphs.insert(max(1, len(paragraphs) - 1), self._coda(left))
            self.ending = {"title": self.ending_draft["title"] or base["title"],
                           "ending": "\n\n".join(paragraphs)} | named
            return self.ending
        system = self._ending_system()
        user = "\n".join(self._ending_facts(left, kept, draft=False) + [
            "",
            "Write their ending. title: 2-5 words. ending: 120-180 words, second person, honest and warm, "
            "reflecting their choices and how they treated the three characters back to them, naming the "
            "real details. No cliches. End with one short line on its own.",
        ])
        data = narrator._ask(system, user, ENDING_SCHEMA, temperature=0.8, max_tokens=700) or {}
        text = _clean(data.get("ending"), 2200, paragraphs=True)
        self.ending = (base if len(text.split()) < 40 else {
            "title": _clean(data.get("title"), 60) or base["title"], "ending": text}) | named
        return self.ending

    def _fallback_ending(self, left: str | None, known: int, trust: dict[str, int]) -> dict:
        warm = sum(trust.values()) >= 0
        title = "The Door Opens Outward" if warm else "The Long Way Home"
        parts = [
            f"You reach the heart of the maze still looking for {self.plan['lost_thing']}.",
            f"You knew {known} of the {len(self.puzzles)} truths it asked you about. "
            + ("The rest surprised you, and that is its own kind of answer." if known < len(self.puzzles)
               else "You know yourself better than you admit."),
            "The figures who walked with you stand at the edges: "
            + ("they are smiling." if warm else "they keep their distance, but they stayed."),
            f"You leave {left} behind, and the room feels lighter." if left
            else "You keep everything. Some things are worth carrying.",
            "",
            "The maze lets you go.",
        ]
        return {"title": title, "ending": "\n\n".join([" ".join(parts[:4]), parts[4], parts[-1]]).strip()}

    # ------------------------------------------------------------------ saving
    def to_dict(self) -> dict:
        return {
            "version": RUN_VERSION, "seed": self.seed, "player_name": self.player_name, "plan": self.plan,
            "layout": self.layout, "puzzles": {k: p.to_dict() for k, p in self.puzzles.items()},
            "insights": self.insights, "interview": self.interview, "characters": self.characters,
            "solved": self.solved, "inventory": self.inventory, "visited": self.visited,
            "current": self.current, "light": self.light, "tones": self.tones, "ending": self.ending,
            "ending_draft": self.ending_draft, "secrets": self.secrets, "secrets_found": self.secrets_found,
            "previous": self.previous, "gentle": self.gentle, "support_shown": self.support_shown,
            "haunting": self.haunting, "welcome": self.welcome, "scenes": self.scenes,
            "scenes_done": self.scenes_done, "choices": self.choices, "dossier": self.dossier,
            "starring": self.starring,
            "remarks": self.remarks, "people": self.people,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Run:
        version = d.get("version")
        if version not in READABLE_VERSIONS:
            raise ValueError(f"unsupported run version {version!r}")
        d = migrate(dict(d))
        d.pop("version")
        d["puzzles"] = {k: Puzzle.from_dict(p) for k, p in d["puzzles"].items()}
        return cls(**d)

    def save(self, path: Path) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)

    archived: Path | None = None  # set by load() when an old or broken save was moved aside

    @classmethod
    def load(cls, path: Path) -> Run | None:
        """The saved journey; an unreadable or too-old save is moved aside (never deleted)."""
        try:
            return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            return None
        except (ValueError, KeyError, TypeError) as exc:
            stamp = int(path.stat().st_mtime)
            target = path.with_name(f"{path.stem}.archived-{stamp}{path.suffix}")
            os.replace(path, target)
            Run.archived = target
            log.warning("Archived an unreadable run save (%s) as %s", describe(exc), target.name)
            return None

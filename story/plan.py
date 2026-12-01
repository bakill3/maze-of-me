"""The story plan: one AI call at the start of a run writes the whole journey.

The structure is fixed (10 rooms, 3 acts, 3 characters) so the game client can
build it reliably. The AI fills it with a story built around the player's
strongest insights. If the AI fails, a hand-written plan uses the same insights.
"""

from __future__ import annotations

import random
import re

from llm.narrator import Narrator, _clean, time_of_day
from llm.prompts import NARRATOR_RULES
from llm.quality import scrub
from story.insights import Insight
from story.safety import CARE_RULES, GENTLE_TONE

MOODS = ["happy", "sad", "angry", "neutral"]
CHARACTER_IDS = ["child", "archivist", "shadow"]
ACT_NAMES = ["Awakening", "Whispers", "Collapse"]

# Room roles in order. The game client lays them out; ids are r0..r9.
#   act hub (with the puzzle lock leading on), character room, memory room ... then the heart.
ROLES = [
    ("hub", 1), ("character", 1), ("memory", 1),
    ("hub", 2), ("character", 2), ("memory", 2),
    ("hub", 3), ("character", 3), ("memory", 3),
    ("heart", 3),
]

CHARACTER_BRIEFS = {
    "child": "a younger version of the player: curious, honest, easily hurt, remembers what they used to love",
    "archivist": "a calm keeper who collects the player's memories and knows more than they say",
    "shadow": "everything the player avoids looking at: sharp, teasing, unsettlingly accurate, not evil",
}

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "premise": {"type": "string"},
        "lost_thing": {"type": "string"},
        "characters": {
            "type": "array", "minItems": 3, "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "personality": {"type": "string"},
                    "want": {"type": "string"},
                    "voice": {"type": "string"},
                    "secret": {"type": "string"},
                    "opening_line": {"type": "string"},
                },
                "required": ["name", "personality", "want", "voice", "secret", "opening_line"],
            },
        },
        "rooms": {
            "type": "array", "minItems": 10, "maxItems": 10,
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "mood": {"type": "string", "enum": MOODS},
                },
                "required": ["title", "description", "mood"],
            },
        },
        "memories": {
            "type": "array", "minItems": 3, "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "text": {"type": "string"}},
                "required": ["name", "text"],
            },
        },
        "final_question": {"type": "string"},
        "arc": {
            "type": "object",
            "properties": {"setup": {"type": "string"}, "turn": {"type": "string"},
                           "revelation": {"type": "string"}},
            "required": ["setup", "turn", "revelation"],
        },
    },
    "required": ["title", "premise", "lost_thing", "characters", "rooms", "memories", "final_question", "arc"],
}

STYLE = """\
Writing rules:
- Concrete and specific. Short sentences. No cliches: never write "dust motes", "honeysuckle",
  "a tapestry of", "echoes of", "whispers of", "palpable", "a testament to".
- Room descriptions are 1 or 2 sentences, max 35 words, each with one strange, specific detail.
- The real details below are the emotional core. Use them as they are, but treat them with care:
  notice patterns, ask what they mean, never mock."""


def plan_prompt(name: str, insights: list[Insight], puzzle_truths: list[str],
                gentle: bool = False, anchors: list[str] | None = None) -> tuple[str, str]:
    system = f"{NARRATOR_RULES}\n\n{STYLE}\n\n{CARE_RULES}"
    if gentle:
        system += f"\n\n{GENTLE_TONE} This applies to the whole journey: soft, hopeful, no threats."
    facts = "\n".join(f"- {i.text}" for i in insights[:6]) or "- (no personal data: keep it universal)"
    roles = []
    for idx, (role, act) in enumerate(ROLES):
        if role == "hub":
            what = f"the central hall of Act {act}, with a locked door that only opens to the truth"
        elif role == "character":
            cid = CHARACTER_IDS[act - 1]
            what = f"the room where character {act} ({cid}) waits"
        elif role == "memory":
            what = f"a room holding memory object {act}"
        else:
            what = "THE HEART OF THE MAZE, where everything ends and the final choice is made"
        anchor = (anchors or [""] * 10)[idx] if anchors and idx < len(anchors) else ""
        roles.append(f"{idx + 1}. Act {act}: {what}" + (f". BUILT AROUND THIS REAL FACT (name it exactly): {anchor}"
                                                       if anchor else ""))
    lines = [
        f"Plan a 15-minute journey through a maze built from the life of {name or 'the player'}.",
        f"It is {time_of_day()} for them.",
        "",
        "What the maze knows about them (real):",
        facts,
    ]
    if puzzle_truths:
        lines += ["", "Truths the maze will test them on:"] + [f"- {t}" for t in puzzle_truths]
    lines += [
        "",
        "Acts: I Awakening (gentle, curious), II Whispers (the maze knows too much), "
        "III Collapse (raw, reflective).",
        "",
        "Fields:",
        "- title: the name of this journey, 2 to 5 words.",
        "- premise: 2 sentences, second person: why they woke up in this maze.",
        "- lost_thing: what they are looking for, a short phrase (something they lost or stopped doing).",
        "- characters: exactly 3, in this order:",
        f"  1. {CHARACTER_BRIEFS['child']}",
        f"  2. {CHARACTER_BRIEFS['archivist']}",
        f"  3. {CHARACTER_BRIEFS['shadow']}",
        "  Each: an evocative name (never a real person's name), personality (1 sentence), "
        "want (what they want from the player, 1 sentence), voice (how they talk, a few words: "
        "e.g. 'short questions, never finishes a sentence'), secret (something they know about the player "
        "or about themselves, revealed only late, 1 sentence, never cruel), opening_line (what they say first).",
        "- rooms: exactly 10, in this order:",
        *[f"  {r}" for r in roles],
        "- memories: exactly 3 objects, one per act, each tied to one real detail above. "
        "name: 2-4 words. text: 1-2 sentences felt when picking it up.",
        "- final_question: the question the maze asks at the heart, about what they will let go of.",
        "- arc: the story's shape in 3 sentences. setup (Act I: what seems to be going on), "
        "turn (Act II: what they realise is really going on), revelation (Act III: the truth about "
        "the lost thing, said gently).",
    ]
    return system, "\n".join(lines)


def fallback_plan(name: str, insights: list[Insight], rng: random.Random) -> dict:
    subjects = [i.subject for i in insights if i.subject] or ["something you forgot", "a song", "a name"]
    while len(subjects) < 3:
        subjects.append(subjects[-1])
    moods = ["neutral", "happy", "happy", "neutral", "sad", "neutral", "angry", "sad", "sad", "neutral"]
    rooms = [
        ("The Waking Hall", "Doors breathe in the walls. One of them is locked, and the lock has a keyhole "
         "shaped like a question."),
        ("The Small Room", "Crayon drawings cover the walls, all of the same door."),
        ("The Shelf of Firsts", f"A single shelf, labelled in your handwriting: {subjects[0]}."),
        ("The Hall of Names", "Names are carved into the floor. Some have been scratched out."),
        ("The Archive", "Drawers to the ceiling, each one labelled with a day of your life."),
        ("The Listening Room", f"A radio plays {subjects[1]} on a loop, slightly too slow."),
        ("The Bent Corridor", "The walls lean in. The floor is wet, but it isn't raining."),
        ("The Mirror Room", "Every mirror shows you a second too late."),
        ("The Room You Avoid", f"Something here is labelled {subjects[2]}. You don't want to look at it."),
        ("The Heart of the Maze", "Everything you carried is here, waiting. So is a door that opens outward."),
    ]
    return {
        "title": "The Maze of You",
        "premise": f"You fell asleep and woke up inside your own life, {name or 'traveller'}. "
                   "Somewhere in here is the thing you stopped looking for.",
        "lost_thing": "the version of you that wasn't afraid",
        "characters": [
            {"name": "The Child", "personality": "Curious and honest, and hurt too easily.",
             "want": "To be remembered.", "voice": "short questions, big pauses",
             "secret": "They kept every drawing you threw away.",
             "opening_line": "You came back! Do you still remember me?"},
            {"name": "The Archivist", "personality": "Calm and precise, never in a hurry.",
             "want": "For you to admit what you already know.", "voice": "precise, dry, a little formal",
             "secret": "The drawer they guard most carefully is the one you asked them to lock.",
             "opening_line": "I keep everything you drop. You drop a lot."},
            {"name": "The Shadow", "personality": "Sharp, teasing, and right more often than you'd like.",
             "want": "To be looked at, once.", "voice": "teasing, quick, uncomfortably accurate",
             "secret": "It isn't trying to scare you. It's trying to get you to stop running.",
             "opening_line": "Finally. I've been standing behind you for years."},
        ],
        "arc": {"setup": "You woke up in a maze made of your own life, and something in it is missing.",
                "turn": "The maze isn't keeping you in. You built these walls yourself, one avoided thing at a time.",
                "revelation": "What you lost was never taken. You set it down, and you can pick it up again."},
        "rooms": [{"title": t, "description": d, "mood": m} for (t, d), m in zip(rooms, moods, strict=True)],
        "memories": [
            {"name": "a worn ticket stub", "text": f"It smells like {subjects[0]}. You were happy then, weren't you?"},
            {"name": "a scratched cassette", "text": f"It still plays {subjects[1]}, if you hold it right."},
            {"name": "a folded note", "text": f"In your handwriting: {subjects[2]}. You never finished the sentence."},
        ],
        "final_question": "Which of these will you finally leave behind?",
    }


def generate_plan(narrator: Narrator, name: str, insights: list[Insight], puzzle_truths: list[str],
                  rng: random.Random, real_names: list[str] | None = None, gentle: bool = False,
                  anchors: list[str] | None = None) -> dict:
    base = fallback_plan(name, insights, rng)
    system, user = plan_prompt(name, insights, puzzle_truths, gentle=gentle, anchors=anchors)
    data = narrator._ask(system, user, PLAN_SCHEMA, temperature=0.9, max_tokens=2200) or {}
    return merge_plan(base, data, player_name=name, real_names=real_names or [])




def is_real_person(name: str, player_name: str, real_names: list[str]) -> bool:
    """Characters are archetypes. Never the player (or a nickname of theirs), never someone they know."""
    words = [w for w in re.findall(r"[a-zà-ÿ]+", name.lower()) if w not in {"the", "a", "of"}]
    if any(c.isdigit() for c in name) or not words:
        return bool(any(c.isdigit() for c in name))
    first = player_name.split()[0].lower() if player_name else ""
    if first and any(w == first or (len(w) >= 3 and first.startswith(w[:3])) for w in words):
        return True
    known = {w.lower() for n in real_names for w in n.split() if len(w) >= 3}
    return any(w in known for w in words)


def merge_plan(base: dict, data: dict, player_name: str = "", real_names: list[str] | None = None) -> dict:
    """Take every valid AI field, keep the fallback for anything missing or broken."""
    plan = {k: (list(v) if isinstance(v, list) else v) for k, v in base.items()}
    for key, limit in (("title", 60), ("premise", 400), ("lost_thing", 120), ("final_question", 200)):
        value = _clean(data.get(key), limit)
        if value:
            plan[key] = value

    def merge_list(key: str, fields: dict[str, int]) -> None:
        items = data.get(key)
        if not isinstance(items, list):
            return
        for i, item in enumerate(items[: len(plan[key])]):
            if not isinstance(item, dict):
                continue
            merged = dict(plan[key][i])
            for field, limit in fields.items():
                value = scrub(_clean(item.get(field), limit))
                if value:
                    merged[field] = value
            plan[key][i] = merged

    merge_list("characters", {"name": 40, "personality": 200, "want": 200, "voice": 120, "secret": 220,
                              "opening_line": 220})
    if isinstance(data.get("arc"), dict):
        arc = dict(plan["arc"])
        for beat in ("setup", "turn", "revelation"):
            value = scrub(_clean(data["arc"].get(beat), 260))
            if value:
                arc[beat] = value
        plan["arc"] = arc
    # Characters are archetypes: never the player ("Gabriel, 14", "Gabe"), never a real contact.
    for i, ch in enumerate(plan["characters"]):
        if is_real_person(ch["name"], player_name, real_names or []):
            plan["characters"][i]["name"] = base["characters"][i]["name"]
    merge_list("rooms", {"title": 50, "description": 300})
    merge_list("memories", {"name": 40, "text": 260})
    if isinstance(data.get("rooms"), list):
        for i, item in enumerate(data["rooms"][:10]):
            if isinstance(item, dict) and item.get("mood") in MOODS:
                plan["rooms"][i]["mood"] = item["mood"]
    return plan

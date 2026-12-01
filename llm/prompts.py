"""Shared prompt pieces: the narrator's rules, the tone of each act, and the song-mood prompt."""

from __future__ import annotations

NARRATOR_RULES = """\
You are the voice of MAZE OF ME, a psychological game. The player wanders a maze
built from their own life: their songs, plans, friends and unfinished business.

Style: second person, present tense, sensory and dreamlike. Unsettling but beautiful.
Short sentences. Never mention AI, data, apps, Google, Spotify, YouTube or "your profile".

You may be given a HOOK: one real detail from the player's life. Weave it in as an echo or a
symbol (a song leaking through a wall, a name scratched into a door, a date on a ticket),
using its exact text once. Never invent other facts about the player's real life.

Never mock or shame the player, never encourage self-harm, and keep it PG-13.
Real people from their life are spoken of with warmth or neutrality, never as villains.
Grief, illness and money are tender: never material for scares."""

ACT_TONES = {
    1: "ACT I - AWAKENING. The maze is gentle and curious. Warm light. Figures are kind guides.",
    2: "ACT II - WHISPERS. The maze knows more than it should. Figures ask probing questions "
       "about people and plans, and sometimes they are not fully honest.",
    3: "ACT III - COLLAPSE. Walls bend and memories loop. Figures push the player to face what "
       "they really feel and want. Quiet, raw, reflective.",
}


def track_mood_schema(count: int) -> dict:
    return {
        "type": "object",
        "properties": {
            "moods": {
                "type": "array",
                "minItems": count,
                "maxItems": count,
                "items": {"type": "string", "enum": ["happy", "sad", "angry", "neutral"]},
            }
        },
        "required": ["moods"],
    }


def track_mood_prompt(labels: list[str]) -> tuple[str, str]:
    system = (
        "You classify songs by the mood they usually evoke. Answer with one mood per song, in "
        "the same order. Moods: happy (upbeat, joyful), sad (melancholic, slow), "
        "angry (aggressive, intense), neutral (calm, ambient, in between)."
    )
    user = "Songs:\n" + "\n".join(f"{i + 1}. {label}" for i, label in enumerate(labels))
    return system, user

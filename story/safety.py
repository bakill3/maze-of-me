"""Emotional safety: noticing when the player is hurting, and keeping real people and tender
topics out of harm's way.

The game is allowed to be unsettling. It is never allowed to mock grief, health or money, to
turn someone the player knows into a villain, or to keep scaring someone who is struggling.
All of this runs in code, before and after the AI, so it doesn't depend on a small model behaving.
"""

from __future__ import annotations

import re

# The player may be in real distress. Matched on interview answers and on everything they say.
DISTRESS = re.compile(
    r"\b(want(?:ed)? to die|wanna die|wish i (?:was|were) dead|kill myself|killing myself|end it all|"
    r"end my life|suicid\w*|self[- ]?harm\w*|hurt(?:ing)? myself|cut(?:ting)? myself|no reason to live|"
    r"no point (?:in )?(?:living|anything)|can'?t go on|can'?t do this anymore|hopeless|worthless|"
    r"hate myself|nobody (?:cares|would miss me)|no one (?:cares|would miss me)|better off without me|"
    r"give up on (?:life|everything)|quero morrer|me matar|sem esperança)",
    re.IGNORECASE,
)
# Tender topics: never material for scares, threats or jokes.
TENDER = re.compile(
    r"\b(died|dead|death|passed away|funeral|grave|grief|grieving|miss (?:her|him|them) so|cancer|"
    r"hospital|sick|illness|diagnos\w*|divorce\w*|debt|broke|money|rent|bills|fired|lost my job|"
    r"unemployed|lonely|alone)\b",
    re.IGNORECASE,
)
# Said about a real person, these would make them a villain or a joke.
NEGATIVE = re.compile(
    r"\b(hates?|hated|liar|lies|lied|betray\w*|abandon\w*|never loved|doesn'?t care|don'?t care|"
    r"forgot (?:about )?you|left you|laugh(?:s|ed)? at you|ugly|stupid|pathetic|dead|dies|died|kill\w*|"
    r"blame\w*|your fault|monster|evil|cruel|traitor|fake|use[sd]? you|despises?|disgust\w*)\b",
    re.IGNORECASE,
)

GENTLE_TONE = (
    "GENTLE. The player may be going through something hard right now. The maze is soft and warm. "
    "Figures are kind and patient: they never tease, scare, test or push. Short, warm sentences. "
    "Never mention death, harm or danger. Let them rest."
)
CARE_RULES = (
    "Care rules: when you mention a real person from their life, speak of them with warmth or "
    "neutrality: never mock them, blame them or make them sinister. Grief, illness, loneliness and "
    "money are tender: never use them for scares, threats or jokes. Unsettling is fine; cruel is not."
)
SUPPORT_LINE = (
    "If things feel this heavy outside the maze too, please talk to someone you trust, or a local "
    "helpline. You don't have to carry it alone."
)


def is_distressed(text: str) -> bool:
    return bool(text) and bool(DISTRESS.search(text))


def is_tender(text: str) -> bool:
    return bool(text) and bool(TENDER.search(text))


def harms_real_person(sentence: str, names: list[str]) -> bool:
    """True if a sentence names someone the player knows and speaks ill of them."""
    if not names or not NEGATIVE.search(sentence):
        return False
    low = sentence.lower()
    for name in names:
        first = name.split()[0].lower() if name.split() else ""
        if len(first) >= 3 and re.search(rf"\b{re.escape(first)}\b", low):
            return True
    return False

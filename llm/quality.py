"""A second look at every line the AI writes, before the player sees it.

Small models drift into stock phrases, assistant-speak and loops. Lines that fail here are
dropped (and replaced by hand-written ones if nothing is left), so the characters keep sounding
like people in a strange place, not like a chatbot.
"""

from __future__ import annotations

import re

# Stock phrases that make writing feel generated. Matched anywhere, lower case.
CLICHES = (
    "dust mote", "honeysuckle", "tapestry", "palpable", "testament to", "a symphony of", "echoes of",
    "whispers of", "the maze listens", "some doors only open", "delve", "embark", "journey of self",
    "unlock your", "navigate the", "in the grand scheme", "a dance of", "the weight of the world",
    "time stands still", "a kaleidoscope", "the fabric of", "ethereal", "labyrinth of your mind",
    # the vague therapy-speak small models fall back on instead of saying something real
    "who you are", "stopped looking", "your silence", "your own silence", "a truth you", "you're not lost",
    "you are not lost", "you know what you've been avoiding", "you know what you're avoiding",
    "what you're running from", "scribbles of code",
)
# Things an assistant says, never a character.
ASSISTANT = re.compile(
    r"\b(as an ai|language model|i'?m (?:just )?an ai|i am an ai|i'?m here to help|i am here to help|"
    r"how can i (?:help|assist)|feel free to|it'?s important to (?:remember|note)|"
    r"great question|i hope this helps|in conclusion|as a reminder)\b",
    re.IGNORECASE,
)
MAX_WORDS = 45


def sentence_issue(sentence: str) -> str | None:
    """Why a sentence shouldn't reach the player, or None if it's fine."""
    text = sentence.strip()
    if not re.search(r"[A-Za-zÀ-ÿ]", text):
        return "empty"
    low = text.lower()
    if ASSISTANT.search(text):
        return "assistant"
    if any(c in low for c in CLICHES):
        return "cliche"
    if len(text.split()) > MAX_WORDS:
        return "too long"
    if re.search(r"\b(\w+)( \1\b){2,}", low):  # "no no no no"
        return "stutter"
    return None


def scrub(text: str) -> str:
    """Drop sentences that fail the check, if anything else is left."""
    sentences = re.split(r"(?<=[.!?…])\s+", text)
    kept = [s for s in sentences if s and sentence_issue(s) not in ("assistant", "cliche")]
    return " ".join(kept) if kept else text

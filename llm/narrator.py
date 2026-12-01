"""Safe access to the AI: one place that asks, cleans the answer, and gives up gracefully.

Callers get None when the AI is missing or returns something unusable, and fall back
to hand-written text. After a few failures in a
row it stops asking, so the game never stalls on a dead server.
"""

from __future__ import annotations

import logging
import random
import re
import threading
from datetime import datetime

from llm import prompts
from llm.client import Aborted, LLMClient, LLMError
from utils.logs import describe

log = logging.getLogger(__name__)

MAX_FAILURES = 3

# Model control tokens that sometimes leak into the text, e.g. <start_of_image>, <|im_end|>, <END>
_SPECIAL_TOKENS = re.compile(r"<\|?[a-zA-Z_]+\|?>")
_MARKDOWN = re.compile(r"\*+|_{2,}|^#+\s*", re.MULTILINE)
# The model sometimes "closes" its JSON inside a string and keeps typing junk: `...sorrow?" } সৌতা`
_JSON_LEAK = re.compile(r"[\"”]\s*[}\]].*$", re.DOTALL)
_SENTENCE_END = re.compile(r"[.!?…][\"”’')]?")


def _trim_tail(text: str) -> str:
    """Drop a dangling half-sentence at the end, if most of the text is complete sentences."""
    text = text.rstrip()
    if not text or _SENTENCE_END.fullmatch(text[-2:]) or text[-1] in ".!?…":
        return text
    ends = list(_SENTENCE_END.finditer(text))
    if ends and ends[-1].end() > len(text) * 0.6:
        return text[: ends[-1].end()]
    return text


def _clean(value, max_len: int, paragraphs: bool = False) -> str:
    """Strip model junk and markdown. Collapses whitespace (keeping paragraph breaks if asked)."""
    if not isinstance(value, str):
        return ""
    text = _JSON_LEAK.sub("", value)
    text = _trim_tail(_MARKDOWN.sub("", _SPECIAL_TOKENS.sub("", text)))
    if paragraphs:
        parts = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text)]
        text = "\n\n".join(p for p in parts if p)
    else:
        text = " ".join(text.split())
    return text[:max_len].strip()


def time_of_day(now: datetime | None = None) -> str:
    hour = (now or datetime.now()).hour
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 18:
        return "afternoon"
    if 18 <= hour < 23:
        return "evening"
    return "the middle of the night"


class Narrator:
    def __init__(self, client: LLMClient | None, rng: random.Random | None = None):
        self.client = client
        self.rng = rng or random.Random()
        self._failures = 0
        self._lock = threading.Lock()

    @property
    def online(self) -> bool:
        return self.client is not None

    def _ask(self, system: str, user: str, schema: dict, temperature: float = 0.9,
             max_tokens: int = 600) -> dict | None:
        client = self.client
        if client is None:
            return None
        try:
            data = client.chat_json(system, user, schema, temperature, max_tokens)
        except LLMError as exc:
            log.warning("AI call failed: %s", describe(exc))
            with self._lock:
                self._failures += 1
                if self._failures >= MAX_FAILURES:
                    log.warning("Too many AI failures in a row; switching to offline text.")
                    self.client = None
            return None
        with self._lock:
            self._failures = 0
        return data

    def stream(self, system: str, user: str, temperature: float = 0.85, max_tokens: int = 200,
               should_abort=None):
        """Plain text from the AI, piece by piece. Yields nothing if the AI is unavailable or fails;
        re-raises Aborted so background callers know to retry later."""
        client = self.client
        if client is None or not hasattr(client, "stream_text"):
            return
        try:
            yield from client.stream_text(system, user, temperature, max_tokens, should_abort)
        except Aborted:
            raise
        except LLMError as exc:
            log.warning("AI stream failed: %s", describe(exc))
            with self._lock:
                self._failures += 1
                if self._failures >= MAX_FAILURES:
                    log.warning("Too many AI failures in a row; switching to offline text.")
                    self.client = None
            return
        with self._lock:
            self._failures = 0

    # ------------------------------------------------------------------ music
    def classify_tracks(self, labels: list[str]) -> list[str] | None:
        """One mood per song label, or None if the AI can't help."""
        if not labels:
            return []
        system, user = prompts.track_mood_prompt(labels)
        data = self._ask(system, user, prompts.track_mood_schema(len(labels)), temperature=0.2,
                         max_tokens=40 + 10 * len(labels))
        moods = (data or {}).get("moods")
        if not isinstance(moods, list) or len(moods) != len(labels):
            return None
        valid = {"happy", "sad", "angry", "neutral"}
        return [m if m in valid else "neutral" for m in moods]

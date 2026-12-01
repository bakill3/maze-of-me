"""Minimal client for a local Ollama server (https://ollama.com).

Uses Ollama's structured outputs: we pass a JSON schema and the model must reply
with JSON that matches it.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Protocol

import requests

from utils.logs import describe

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    def chat_json(self, system: str, user: str, schema: dict, temperature: float = 0.9,
                  max_tokens: int = 600) -> dict:
        ...


KEEP_ALIVE = "30m"  # keep the model in memory between rooms
THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)
# Ollama on a single consumer GPU handles one request at a time; parallel calls from the game's
# threads (room prefetch, conversations) caused 500 errors. Queue them instead.
_CALL_LOCK = threading.Lock()


class Priority:
    """Who goes first. Anything the player is waiting on runs in `foreground()`; background work
    (pre-rendering voices, drafting the ending) checks `busy()` and steps aside."""

    def __init__(self) -> None:
        self._count = 0
        self._cond = threading.Condition()

    @contextmanager
    def foreground(self):
        with self._cond:
            self._count += 1
        try:
            yield
        finally:
            with self._cond:
                self._count -= 1
                self._cond.notify_all()

    def busy(self) -> bool:
        return self._count > 0

    def wait_until_idle(self, timeout: float | None = None) -> bool:
        with self._cond:
            return self._cond.wait_for(lambda: self._count == 0, timeout)


PRIORITY = Priority()


class Aborted(LLMError):
    """A background stream stopped early so a foreground request could run."""


class OllamaClient:
    def __init__(self, host: str, model: str, timeout: float = 120):
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout

    def warm_up(self, timeout: float = 300) -> bool:
        """Load the model into memory now, so the first room doesn't wait for it."""
        try:
            resp = requests.post(f"{self.host}/api/generate",
                                 json={"model": self.model, "keep_alive": KEEP_ALIVE},
                                 timeout=timeout)
            resp.raise_for_status()
            return True
        except requests.RequestException as exc:
            log.warning("Model warm-up failed: %s", describe(exc))
            return False

    def status(self) -> tuple[bool, str]:
        """(ready, human readable reason)."""
        try:
            resp = requests.get(f"{self.host}/api/tags", timeout=3)
            resp.raise_for_status()
        except requests.RequestException:
            return False, f"Ollama isn't running at {self.host}."
        names = {m.get("name", "") for m in resp.json().get("models", [])}
        wanted = {self.model, f"{self.model}:latest"}
        if names & wanted:
            return True, f"Using {self.model} via Ollama."
        return False, f"Ollama is running but the model '{self.model}' isn't downloaded."

    def chat_json(self, system: str, user: str, schema: dict, temperature: float = 0.9,
                  max_tokens: int = 600) -> dict:
        """One structured answer. Retries once, since small local models occasionally slip."""
        last: LLMError | None = None
        for attempt in range(2):
            try:
                with _CALL_LOCK:
                    return self._chat_once(system, user, schema, temperature if attempt == 0 else 0.6,
                                           max_tokens)
            except LLMError as exc:
                last = exc
                log.info("AI call attempt %d failed: %s", attempt + 1, exc)
        raise last  # type: ignore[misc]

    def stream_text(self, system: str, user: str, temperature: float = 0.85, max_tokens: int = 200,
                    should_abort: Callable[[], bool] | None = None) -> Iterator[str]:
        """Plain-text answer, piece by piece as the model writes it.

        `should_abort` is checked between pieces; when it returns True the stream stops and
        raises Aborted (background work uses this to let the player's requests go first).
        """
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": True,
            "keep_alive": KEEP_ALIVE,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if is_thinking_model(self.model):
            payload["think"] = False
        with _CALL_LOCK:
            try:
                with requests.post(f"{self.host}/api/chat", json=payload, stream=True,
                                   timeout=self.timeout) as resp:
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if should_abort and should_abort():
                            raise Aborted("stepped aside for a foreground request")
                        if not line:
                            continue
                        msg = json.loads(line)
                        piece = (msg.get("message") or {}).get("content", "")
                        if piece:
                            yield piece
                        if msg.get("done"):
                            return
            except Aborted:
                raise
            except (requests.RequestException, ValueError) as exc:
                raise LLMError(f"Ollama stream failed ({describe(exc)})") from exc

    def _chat_once(self, system: str, user: str, schema: dict, temperature: float, max_tokens: int) -> dict:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "format": schema,
            "stream": False,
            "keep_alive": KEEP_ALIVE,
            # The token cap stops a runaway answer quickly instead of hanging until timeout.
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if is_thinking_model(self.model):
            payload["think"] = False  # reasoning models: skip the hidden "thinking" step, it's slow
        try:
            resp = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
            resp.raise_for_status()
            content = resp.json()["message"]["content"]
        except (requests.RequestException, KeyError, ValueError) as exc:
            raise LLMError(f"Ollama request failed ({describe(exc)})") from exc
        content = THINK_BLOCK.sub("", content).strip()
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            # The raw text is built from the player's data: only in debug logs.
            log.debug("Invalid JSON from the model: %r", content[:500])
            raise LLMError(f"Model returned invalid JSON ({len(content)} chars)") from exc
        if not isinstance(data, dict):
            raise LLMError("Model returned JSON that isn't an object")
        return data


def is_thinking_model(name: str) -> bool:
    return name.split(":")[0].lower() in {"qwen3", "deepseek-r1", "qwq", "magistral", "gpt-oss"}


def pick_model(host: str, preferred: list[str]) -> str | None:
    """The first preferred model that is downloaded, or None."""
    try:
        resp = requests.get(f"{host.rstrip('/')}/api/tags", timeout=3)
        resp.raise_for_status()
    except requests.RequestException:
        return None
    names = {m.get("name", "") for m in resp.json().get("models", [])}
    for model in preferred:
        if model in names or f"{model}:latest" in names:
            return model
    return None

"""Logging that never writes personal data by default.

mazeofme.log is for "what happened and how long it took": events, timings, error *types*.
It must never contain the player's name, their data, what they typed, or raw AI output
(which is built from their data). Exception messages can carry any of those (an API reply,
a model's text, a file path with the Windows user name), so by default only the exception
type is logged.

Set MAZE_DEBUG_LOGS=true for full detail while debugging. Off by default; delete the log after.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

# Libraries that log URLs, tokens or request details at INFO level.
NOISY = ("google_auth_oauthlib", "googleapiclient", "google", "oauthlib", "requests_oauthlib", "urllib3",
         "phonemizer", "yt_dlp")


def debug_enabled() -> bool:
    return os.getenv("MAZE_DEBUG_LOGS", "").strip().lower() in {"1", "true", "yes", "on"}


def describe(exc: BaseException) -> str:
    """What to log about an error: just its type, unless debug logging is on."""
    if debug_enabled():
        text = " ".join(str(exc).split())
        return f"{type(exc).__name__}: {text[:300]}" if text else type(exc).__name__
    return type(exc).__name__


def setup(log_path: Path, console: bool = True) -> None:
    debug = debug_enabled()
    handlers: list[logging.Handler] = [logging.FileHandler(log_path, encoding="utf-8")]
    if console:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )
    for name in NOISY:
        logging.getLogger(name).setLevel(logging.INFO if debug else logging.WARNING)
    if debug:
        logging.getLogger(__name__).warning("Debug logging is ON: the log may contain personal data.")

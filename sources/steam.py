"""Local game library: Steam playtime from its own files, plus installed Epic Games titles.

On by default (LOCAL_GAMES=false turns it off): it only reads files on this
machine and game names are low-sensitivity. Steam stores minutes played and the
last time each game ran in a per-user localconfig.vdf, and game names in each
library's appmanifest_*.acf.
"""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import UTC, datetime
from pathlib import Path

from utils.logs import describe

log = logging.getLogger(__name__)

DEFAULT_ENABLED = True
TOP_GAMES = 15
DEFAULT_STEAM = Path(r"C:\Program Files (x86)\Steam")
EPIC_MANIFESTS = Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests")
# Steam installs these as "apps" too, but they're tools, not games.
NOT_GAMES = re.compile(r"redistributable|steamworks|proton|steam linux runtime|steamvr|soundtrack|dedicated server"
                       r"|unreal engine|sdk\b", re.IGNORECASE)


def enabled() -> bool:
    value = os.getenv("LOCAL_GAMES")
    if value is None:
        return DEFAULT_ENABLED
    return value.strip().lower() in {"1", "true", "yes", "on"}


# --- A tiny, forgiving VDF (Valve KeyValues) parser -----------------------------------------
_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])|(//[^\n]*)|(\[[^\]]*\])|([^\s{}"]+)')


def _unescape(text: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text)


def parse_vdf(text: str) -> dict:
    """Parse KeyValues text into nested dicts. Never raises: broken input gives whatever parsed."""
    root: dict = {}
    stack = [root]
    key: str | None = None
    for m in _TOKEN.finditer(text or ""):
        quoted, brace, comment, condition, bare = m.groups()
        if comment is not None or condition is not None:
            continue  # comments and platform conditions like [$WIN32]
        if brace == "{":
            child: dict = {}
            if key is not None:
                existing = stack[-1].get(key)
                child = existing if isinstance(existing, dict) else child  # repeated blocks merge
                stack[-1][key] = child
            stack.append(child)
            key = None
        elif brace == "}":
            if len(stack) > 1:
                stack.pop()
            key = None
        else:
            token = _unescape(quoted) if quoted is not None else bare
            if key is None:
                key = token
            else:
                stack[-1][key] = token
                key = None
    return root


def vdf_get(node, *path: str):
    """Walk nested dicts by key, ignoring case (Steam isn't consistent about "Valve" vs "valve")."""
    for part in path:
        if not isinstance(node, dict):
            return None
        lowered = {k.lower(): v for k, v in node.items()}
        node = lowered.get(part.lower())
    return node


def _read_vdf(path: Path) -> dict:
    try:
        return parse_vdf(path.read_text(encoding="utf-8", errors="replace"))
    except OSError as exc:
        log.warning("Couldn't read %s: %s", path.name, describe(exc))
        return {}


# --- Finding Steam ------------------------------------------------------------------------
def find_steam() -> Path | None:
    """Steam's install folder, from the registry, else the usual default."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            path = Path(winreg.QueryValueEx(key, "SteamPath")[0])
            if path.is_dir():
                return path
    except (ImportError, OSError):
        pass
    return DEFAULT_STEAM if DEFAULT_STEAM.is_dir() else None


def library_folders(steam: Path) -> list[Path]:
    """Every Steam library: the main install plus any listed in libraryfolders.vdf (old or new format)."""
    folders = [steam]
    data = vdf_get(_read_vdf(steam / "steamapps" / "libraryfolders.vdf"), "libraryfolders") or {}
    for value in data.values() if isinstance(data, dict) else []:
        raw = value.get("path") if isinstance(value, dict) else value if isinstance(value, str) else None
        if raw and Path(raw).is_dir() and Path(raw).resolve() not in {f.resolve() for f in folders}:
            folders.append(Path(raw))
    return folders


def installed_names(steam: Path) -> dict[str, str]:
    """appid -> game name, from every library's appmanifest files."""
    names: dict[str, str] = {}
    for lib in library_folders(steam):
        for acf in sorted((lib / "steamapps").glob("appmanifest_*.acf")):
            state = vdf_get(_read_vdf(acf), "AppState") or {}
            appid, name = state.get("appid"), state.get("name")
            if appid and name:
                names[str(appid)] = name
    return names


def playtimes(steam: Path) -> dict[str, tuple[int, int]]:
    """appid -> (minutes played, last played unix time), across every Steam account on this PC."""
    out: dict[str, tuple[int, int]] = {}
    for cfg in sorted((steam / "userdata").glob("*/config/localconfig.vdf")):
        apps = vdf_get(_read_vdf(cfg), "UserLocalConfigStore", "Software", "Valve", "Steam", "apps") or {}
        for appid, info in apps.items():
            if not isinstance(info, dict):
                continue
            minutes = _int(vdf_get(info, "Playtime"))
            last = _int(vdf_get(info, "LastPlayed"))
            old = out.get(appid, (0, 0))
            out[appid] = (max(minutes, old[0]), max(last, old[1]))
    return out


def _int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _iso_day(ts: int) -> str:
    if ts <= 0:
        return ""
    try:
        return datetime.fromtimestamp(ts, UTC).astimezone().date().isoformat()
    except (OverflowError, OSError, ValueError):
        return ""


def steam_games(steam: Path) -> list[dict]:
    names = installed_names(steam)
    played = playtimes(steam)
    games = []
    for appid, name in names.items():
        if NOT_GAMES.search(name):
            continue
        minutes, last = played.get(appid, (0, 0))
        games.append({"name": name, "hours": round(minutes / 60, 1), "last_played": _iso_day(last)})
    games.sort(key=lambda g: (-g["hours"], g["name"].lower()))
    return games[:TOP_GAMES]


def epic_games(folder: Path | None = None) -> list[str]:
    """Names of games installed through the Epic Games launcher (it doesn't keep playtime locally)."""
    folder = folder or EPIC_MANIFESTS
    names: list[str] = []
    for item in sorted(folder.glob("*.item")) if folder.is_dir() else []:
        try:
            name = (json.loads(item.read_text(encoding="utf-8", errors="replace")).get("DisplayName") or "").strip()
        except (OSError, ValueError, AttributeError):
            continue
        if name and not NOT_GAMES.search(name) and name not in names:
            names.append(name)
    return names


def collect(now: datetime | None = None) -> dict:
    """Steam + Epic summary, or {} when neither is installed (or reading fails)."""
    try:
        steam = find_steam()
        games = steam_games(steam) if steam else []
        epic = epic_games()
    except Exception as exc:  # noqa: BLE001 - odd files must never break the game
        log.warning("Couldn't read the local game library: %s", describe(exc))
        return {}
    if not games and not epic:
        return {}
    return {"games": games, "epic_installed": epic, "fetched_at": (now or datetime.now(UTC)).isoformat()}

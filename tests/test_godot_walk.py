"""Runs the Godot walking regression test (godot/tests/walk_test.gd) headless.

It needs a Godot 4.7+ executable: set GODOT_BIN, put `godot` on PATH, or keep the official
Godot_v4.*_win64.exe on the Desktop or in Downloads. Skipped when none is found.
"""

import json
import os
import random
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import SAMPLE_PROFILE

from llm.narrator import Narrator
from player.data import PlayerData
from story.run import Run

ROOT = Path(__file__).resolve().parent.parent


def find_godot() -> str | None:
    if os.getenv("GODOT_BIN"):
        return os.environ["GODOT_BIN"]
    for name in ("godot", "godot4", "Godot"):
        found = shutil.which(name)
        if found:
            return found
    for folder in (Path.home() / "Desktop", Path.home() / "Downloads"):
        candidates = sorted(p for p in folder.glob("Godot_v4*_win64.exe") if "console" not in p.name.lower())
        if candidates:
            return str(candidates[-1])
    return None


GODOT = find_godot()


@pytest.fixture(scope="module")
def imported():
    """Refresh Godot's list of named scripts once, so newly added scripts are known."""
    subprocess.run([GODOT, "--headless", "--path", str(ROOT / "godot"), "--import"],
                   capture_output=True, text=True, timeout=240)


# A plain journey, a kind one (warm rooms, companions following you), a cruel one (cold, dark
# rooms), Story mode with the lantern low, so the Shadow is out while you walk, and a gentle
# journey (the player seemed to be struggling).
VARIANTS = {"plain": (0, False, 100.0, False), "kind": (3, False, 100.0, False),
            "cruel": (-3, False, 100.0, False), "story": (0, True, 25.0, False),
            "gentle": (0, False, 25.0, True)}  # someone struggling: lantern low, but the Shadow stays away


@pytest.mark.skipif(GODOT is None, reason="Godot executable not found (set GODOT_BIN)")
@pytest.mark.parametrize("variant", list(VARIANTS))
def test_walking_through_every_door(tmp_path, imported, variant):
    trust, story_mode, light, gentle = VARIANTS[variant]
    run = Run.new(PlayerData.from_profile(SAMPLE_PROFILE), Narrator(None), random.Random(3))
    for c in run.characters.values():
        c["trust"] = trust
    run.light = light
    run.gentle = gentle
    data = run.public()
    data["_story_mode"] = story_mode
    fixture = tmp_path / "run.json"
    fixture.write_text(json.dumps(data), encoding="utf-8")
    env = dict(os.environ, MAZE_WALKTEST_FIXTURE=str(fixture), MAZE_PORT="1")
    result = subprocess.run(
        [GODOT, "--headless", "--path", str(ROOT / "godot"), "res://tests/walk_test.tscn"],
        env=env, capture_output=True, text=True, timeout=240,
    )
    out = result.stdout + result.stderr
    walk_lines = [line for line in out.splitlines() if line.startswith(("ok ", "WALKTEST"))]
    assert "WALKTEST PASS" in out, "\n".join(walk_lines) or out[-3000:]
    errors = [line for line in out.splitlines() if line.startswith(("SCRIPT ERROR", "ERROR"))
              and "leak" not in line and "RID" not in line]
    assert not errors, "\n".join(errors)
    assert result.returncode == 0

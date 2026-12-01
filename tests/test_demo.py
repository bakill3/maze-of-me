"""Demo mode: a fictional persona, so anyone can play (and every README image is safe to share)."""

import json
import os
import random
import subprocess
import sys
from pathlib import Path

from conftest import FakeLLM

from llm.narrator import Narrator
from player.data import PlayerData
from story import factbook, scenes
from story.run import Run

ROOT = Path(__file__).resolve().parent.parent
PERSONA = json.loads((ROOT / "demo" / "persona.json").read_text(encoding="utf-8"))


def persona_data() -> PlayerData:
    return PlayerData.from_profile(PERSONA)


def test_the_persona_lights_up_every_scene():
    d = persona_data()
    facts = factbook.build(d, PERSONA["interview"]["answers"], machine=("alex", "ALEX-LAPTOP"))
    kinds = {sc["kind"] for sc in scenes.build(d, facts, PERSONA["interview"]["answers"]).values()}
    assert kinds == {"search_bar", "desktop", "names", "playlist", "arcade", "clock", "chase", "mirror"}
    assert d.name == "Alex" and d.faded_artist() == "Bon Iver"


def test_a_whole_journey_works_on_the_persona():
    run = Run.new(persona_data(), Narrator(FakeLLM(replies=[{}])), random.Random(7),
                  interview=PERSONA["interview"]["answers"])
    pub = run.public()
    assert len(pub["rooms"]) == 10 and pub["welcome"] and pub["dossier"]
    assert any(r["writings"] for r in pub["rooms"])


def test_demo_mode_keeps_everything_in_its_own_folder(tmp_path):
    env = dict(os.environ, MAZE_DEMO="1")
    env.pop("MAZE_HOME", None)
    code = ("import config, json; c = config.Config; "
            "print(json.dumps([str(c.ROOT), c.DEMO, str(c.PROFILE_PATH), os.environ['BROWSER_HISTORY']]))")
    out = subprocess.run([sys.executable, "-c", "import os; " + code], env=env, cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout
    root, demo, profile, browser = json.loads(out)
    assert demo and Path(root) == ROOT / "demo" / "home" and Path(profile).parent == ROOT / "demo" / "home"
    assert browser == "false"  # never the real browser history in a demo
    assert json.loads(Path(profile).read_text(encoding="utf-8"))["google"]["profile"]["given_name"] == "Alex"


def test_the_persona_is_clearly_fictional_and_safe():
    text = json.dumps(PERSONA).lower()
    assert "fictional" in PERSONA["_about"].lower()
    for word in ("@gmail", "@hotmail", "gabriel"):
        assert word not in text

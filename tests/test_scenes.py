"""Phase 9: scripted scenes built from real data, the choices inside them, and the opening and credits."""

import random

from conftest import FakeLLM

from llm.narrator import Narrator
from player.data import Game, PlayerData, Site, Track
from story import factbook, scenes
from story.run import Run, migrate


def rich() -> PlayerData:
    return PlayerData(
        given_name="Gabriel", busiest_hour=3, night_share=0.32,
        night_searches=["cheat engine online games", "depression symptoms"],
        searches=["how to market steam game", "hubuddies.com", "steam cut", "unknown error php"],
        games=[Game("Counter-Strike 2", 1027.2), Game("AION 2", 119.7)],
        artists_long=["Bárbara Tinoco", "Daft Punk"], artists_short=["Daft Punk", "Caamp", "X"],
        tracks_short=[Track(str(i), f"Song {i}", (f"Artist {i}",)) for i in range(6)],
        recent_tracks=["Loop - Song"] * 4, sites=[Site(d, 10) for d in ("chessigma.com", "linkedin.com", "chess.com")],
        contacts=["Ana Silva", "Pedro Costa", "Rita", "Joao", "Marta", "Luis"],
    )


def build(d=None, interview=None):
    d = d or rich()
    interview = {"miss": "No one", "avoid": "Exercise"} if interview is None else interview
    facts = factbook.build(d, interview, machine=("Gabriel", "PC"))
    return scenes.build(d, facts, interview), facts


def test_every_scene_gets_real_data():
    s, _ = build()
    kinds = {r: sc["kind"] for r, sc in s.items()}
    assert kinds == {"r1": "search_bar", "r2": "desktop", "r4": "names", "r5": "playlist", "r7": "arcade",
                     "r8": "clock", "r6": "chase", "r9": "mirror"}
    assert "depression symptoms" not in s["r1"]["searches"] and "hubuddies.com" not in s["r1"]["searches"]
    assert s["r1"]["night"] == ["cheat engine online games"]
    assert s["r2"]["machine"] == "Gabriel@PC" and "chessigma.com" in s["r2"]["sites"]
    assert s["r4"]["names"][:2] == ["Ana", "Pedro"] and s["r4"]["count"] == 6
    assert s["r5"]["songs"][s["r5"]["answer"]] == "Loop - Song" and s["r5"]["faded"] == "Bárbara Tinoco"
    assert s["r7"]["question"] == "1,027 hours. Was it worth it?" and s["r7"]["speaker"] == "shadow"
    assert s["r8"]["hour"] == 3
    assert s["r9"]["said"] == ["No one", "Exercise"]


def test_no_data_means_no_invented_scenes():
    s, _ = build(PlayerData(), {})
    assert set(s) == {"r6", "r9"}  # only the chase and the mirror, which work with nothing
    assert s["r9"]["said"] == []


def test_missing_data_moves_scenes_to_other_rooms():
    d = rich()
    d.contacts = []
    s, _ = build(d)
    assert "names" not in [sc["kind"] for sc in s.values()]
    assert s["r4"]["kind"] in ("playlist", "arcade", "clock")


def test_choices_move_trust_and_reach_the_ending():
    d = rich()
    run = Run.new(d, Narrator(FakeLLM(replies=[{}])), random.Random(1), interview={"miss": "No one"})
    assert run.public()["rooms"][7]["scene"]["kind"] == "arcade"
    out = run.complete_scene("r7", {"choice": 1})
    assert out["answer"] == "No" and out["trust_change"] == 1 and run.characters["shadow"]["trust"] == 1
    assert run.public()["rooms"][7]["scene"] is None  # it won't replay
    again = run.complete_scene("r7", {"choice": 1})
    assert "trust_change" not in again and run.characters["shadow"]["trust"] == 1
    facts = "\n".join(run._ending_facts(None, [], draft=True))
    assert '"No"' in facts and "Was it worth it" in facts


def test_a_memory_rooms_scene_hands_over_the_memory():
    run = Run.new(rich(), Narrator(FakeLLM(replies=[{}])), random.Random(1))
    out = run.complete_scene("r2", {})
    assert "m1" in run.inventory and out["memory"]["name"]


def test_bad_choices_are_ignored():
    s, _ = build()
    assert scenes.judge(s["r1"], {"choice": 9}) == (0, "")
    assert scenes.judge(s["r2"], {"choice": 0}) == (0, "")  # the desktop asks nothing


def test_dossier_and_credits():
    d = rich()
    facts = factbook.build(d, {}, machine=("Gabriel", "PC"))
    lines = scenes.dossier(d, facts)
    assert any("1,147 in 2 games" in x for x in lines) and any("03:00" in x for x in lines)
    assert "Counter-Strike 2" in scenes.starring(d, facts)


def test_server_scene_route(tmp_path, monkeypatch):
    import server

    monkeypatch.setattr(server, "RUN_PATH", tmp_path / "run.json")
    brain = server.Brain(sync=False, music=False, client=FakeLLM(), voices=False)
    brain.data = rich()
    brain.new_run({})
    assert "inventory" in brain.scene({"room": "r6", "result": {}})
    assert ("POST", "/scene") in server.ROUTES


def test_v5_saves_migrate():
    d = migrate({"version": 5})
    assert d["scenes"] == {} and d["choices"] == {} and d["version"] == 6

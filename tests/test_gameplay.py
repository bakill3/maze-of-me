"""Phase 4: lock types, secrets, named endings, memory between journeys."""

import json
import random
from datetime import date, datetime

from conftest import SAMPLE_PROFILE, FakeLLM

from llm.narrator import Narrator
from player.data import Birthday, Event, PlayerData, Track
from sources.browser import summarize
from story.puzzles import FAMILY, PRIORITY, Puzzle, candidate_puzzles, choose_puzzles
from story.run import ENDINGS, RUN_VERSION, Run, migrate

TODAY = date(2026, 3, 10)


def kinds(d: PlayerData, seed: int = 1) -> dict[str, Puzzle]:
    return {p.kind: p for p in candidate_puzzles(d, random.Random(seed), today=TODAY)}


def new_run(data=None, previous=None, seed=4) -> Run:
    data = data or PlayerData.from_profile(SAMPLE_PROFILE)
    return Run.new(data, Narrator(FakeLLM(replies=[{}])), random.Random(seed), previous=previous)


# ---------------------------------------------------------------------- lock types
def test_every_lock_kind_has_a_priority_and_family():
    assert set(PRIORITY) == set(FAMILY)


def test_stopped_artist_is_someone_they_no_longer_play():
    d = PlayerData(artists_long=["Old Friend", "Still Here"], artists_short=["Still Here", "New A", "New B", "New C"])
    p = kinds(d)["stopped_artist"]
    assert p.solution() == "Old Friend"
    assert set(p.options) - {"Old Friend"} <= {"Still Here", "New A", "New B", "New C"}


def test_song_ranking_is_an_ordering_lock():
    tracks = [Track(f"t{i}", f"Song {i}", (f"Artist {i}",)) for i in range(6)]
    p = kinds(PlayerData(tracks_short=tracks))["song_ranking"]
    assert p.mode == "order" and sorted(p.order) == [0, 1, 2, 3]
    assert [p.options[i] for i in p.order] == [t.label for t in tracks[:4]]
    assert p.check(order=p.order) and not p.check(order=list(reversed(p.order)))
    assert p.options != [t.label for t in tracks[:4]]  # never shown already solved
    assert "mode" in p.public() and "order" not in p.public()


def test_calendar_order_uses_their_days_and_skips_sensitive_ones():
    past = [Event("Dentist", date(2026, 3, 1)), Event("Band practice", date(2026, 3, 2)),
            Event("Moving day", date(2026, 3, 4))]
    future = [Event("Mum's dinner", date(2026, 3, 12)), Event("Exam", date(2026, 3, 20))]
    p = kinds(PlayerData(past_events=past, events=future))["calendar_order"]
    assert "Dentist" not in p.options
    days = {e.summary: e.day for e in past + future}
    in_order = [p.options[i] for i in p.order]
    assert in_order == sorted(in_order, key=lambda s: days[s])


def test_birthday_month():
    p = kinds(PlayerData(birthdays=[Birthday("Charles", 7, 2)]))["birthday_month"]
    assert p.solution() == "July" and "Charles" in p.question and len(set(p.options)) == 4


def test_late_night_search_hides_among_their_daytime_searches():
    d = PlayerData(night_searches=["why do cats purr", "depression symptoms"],
                   searches=["why do cats purr", "bread recipe", "train times", "weather lisbon",
                             "depression symptoms"])
    p = kinds(d)["late_night"]
    assert p.solution() == "why do cats purr"
    assert "depression symptoms" not in p.options


def test_browser_keeps_night_searches_separately():
    visits = [("https://www.google.com/search?q=why+do+cats+purr", "x", datetime(2026, 3, 1, 2, 30)),
              ("https://www.google.com/search?q=bread+recipe", "x", datetime(2026, 3, 1, 14, 0))]
    summary = summarize(visits)
    assert summary["night_searches"] == ["why do cats purr"]
    assert PlayerData.from_profile({"browser": summary}).night_searches == ["why do cats purr"]


def test_a_journey_takes_locks_from_different_parts_of_life():
    tracks = [Track(f"t{i}", f"Song {i}", (f"Artist {i}",)) for i in range(12)]
    d = PlayerData(tracks_short=tracks, recent_tracks=["Loop - Song"] * 4 + ["a - b", "c - d", "e - f"],
                   artists_long=["Old", "Gone"], artists_short=["N1", "N2", "N3", "N4"],
                   birthdays=[Birthday("Charles", 7, 2)])
    chosen = choose_puzzles(d, random.Random(3), today=TODAY)
    assert len({FAMILY[p.kind] for p in chosen}) == 2  # music and days, not three music locks
    assert chosen[-1].kind == "on_repeat"


def test_old_saved_puzzles_still_load():
    old = {"id": "p1", "kind": "riddle", "question": "q", "options": ["a", "b", "c", "d"], "answer": 2, "truth": ""}
    p = Puzzle.from_dict(old)
    assert p.mode == "choice" and p.check(choice=2) and p.solution() == "c"


# ---------------------------------------------------------------------- secrets and light
def test_each_act_hides_a_secret_behind_cold_flames():
    run = new_run()
    pub = run.public()
    assert set(pub["secrets"]) == {"s1", "s2", "s3"}
    rooms = {r["id"]: r for r in pub["rooms"]}
    for sid, s in pub["secrets"].items():
        assert rooms[s["room"]]["secret"] == sid
        assert "cold flames" in rooms[s["room"]]["lantern_text"]
        assert rooms[s["room"]]["role"] != "hub"  # never in the hall, where the lock is
    out = run.find_secret("s2")
    assert out["found"] == 1 and out["secret"]["text"]
    assert run.state()["secrets_found"] == ["s2"]


def test_lantern_writing_in_the_hall_hints_at_the_lock():
    run = new_run()
    hall = run.public()["rooms"][0]
    p = run.puzzles["p1"]
    assert hall["lantern_text"]
    if p.mode == "choice":  # it rules out a wrong option, never names the right one
        assert p.solution() not in hall["lantern_text"]
        assert any(o[:28] in hall["lantern_text"] for i, o in enumerate(p.options) if i != p.answer)


def test_secrets_without_data_are_gentle_generic_ones():
    run = Run.new(PlayerData(), Narrator(None), random.Random(1))
    assert len(run.secrets) == 3 and all(s["text"] for s in run.secrets.values())


# ---------------------------------------------------------------------- how you treat them
def test_warmth_and_companions():
    run = new_run()
    run.characters["child"]["trust"] = 3
    run.characters["shadow"]["trust"] = -1
    state = run.state()
    assert state["warmth"] == 2 and state["companions"] == ["child"]


def test_cold_and_warm_characters_are_told_so():
    run = new_run()
    run.characters["child"]["trust"] = -3
    system, user = run._talk_prompt("child", run.character_info("child"), run.characters["child"], 1, "hello")
    assert "cold now" in user
    run.characters["child"]["trust"] = 3
    system, user = run._talk_prompt("child", run.character_info("child"), run.characters["child"], 1, "hello")
    assert "light walks with them" in user


# ---------------------------------------------------------------------- endings
def finish(run: Run, left=None) -> dict:
    return run.finish(Narrator(None), left)


def test_named_endings():
    kind = new_run()
    for c in kind.characters.values():
        c["trust"] = 2
    kind.solved = {"p1": True, "p2": True, "p3": False}
    kind.inventory = ["m1", "m2", "m3"]
    assert finish(kind)["kind"] == "outward"

    lighter = new_run()
    for c in lighter.characters.values():
        c["trust"] = 2
    lighter.solved = {"p1": True, "p2": True, "p3": False}
    lighter.inventory = ["m1", "m2"]
    assert finish(lighter, "m2")["kind"] == "lighter"

    cruel = new_run()
    for c in cruel.characters.values():
        c["trust"] = -2
    cruel.solved = {"p1": True, "p2": True, "p3": True}
    ending = finish(cruel)
    assert ending["kind"] == "shadow" and ending["name"] == ENDINGS["shadow"][0]

    stranger = new_run()
    stranger.solved = {"p1": False, "p2": True, "p3": False}
    assert finish(stranger)["kind"] == "stranger"

    whole = new_run()
    whole.solved = {"p1": True, "p2": True, "p3": True}
    whole.secrets_found = ["s1", "s2", "s3"]
    assert finish(whole)["kind"] == "whole"

    alone = new_run()
    alone.solved = {"p1": True, "p2": True, "p3": False}
    assert finish(alone)["kind"] == "long_way"


def test_secrets_reach_the_ending_prompt():
    run = new_run()
    run.find_secret("s1")
    facts = "\n".join(run._ending_facts(None, [], draft=False))
    assert run.secrets["s1"]["text"] in facts


# ---------------------------------------------------------------------- memory between journeys
def test_the_maze_remembers_the_last_journey():
    previous = {"title": "The Hall of Wires", "ending_name": "The Long Way Home", "left_behind": "a song",
                "tone": "hostile"}
    run = new_run(previous=previous)
    assert any(i["kind"] == "previous_run" for i in run.insights) or run.previous == previous
    system, user = run._talk_prompt("child", run.character_info("child"), run.characters["child"], 1, "hi")
    assert "Last time" in user and "The Long Way Home" in user
    assert "Last time" in "\n".join(run._ending_facts(None, [], draft=True))


def test_first_journey_has_no_memory_of_another():
    run = new_run()
    _, user = run._talk_prompt("child", run.character_info("child"), run.characters["child"], 1, "hi")
    assert "Last time" not in user


# ---------------------------------------------------------------------- saves
def test_v3_save_migrates_to_v4(tmp_path):
    run = new_run()
    d = run.to_dict()
    d["version"] = 3
    for key in ("secrets", "secrets_found", "previous"):
        d.pop(key)
    for p in d["puzzles"].values():
        p.pop("mode")
        p.pop("order")
    path = tmp_path / "run.json"
    path.write_text(json.dumps(d), encoding="utf-8")
    loaded = Run.load(path)
    assert loaded is not None and loaded.secrets == {} and loaded.secrets_found == []
    assert loaded.to_dict()["version"] == RUN_VERSION
    assert migrate({"version": 2})["version"] == RUN_VERSION


def test_server_secret_order_and_journal(tmp_path, monkeypatch):
    import server

    monkeypatch.setattr(server, "RUN_PATH", tmp_path / "run.json")
    brain = server.Brain(sync=False, music=False, client=FakeLLM(), voices=False)
    brain.data = PlayerData.from_profile(SAMPLE_PROFILE)
    brain.new_run({})
    assert brain.secret({"secret": "s1"})["found"] == 1
    brain.pickup({"memory": "m1"})
    p1 = brain.run.puzzles["p1"]
    body = {"puzzle": "p1", "order": p1.order} if p1.mode == "order" else {"puzzle": "p1", "choice": p1.answer}
    assert brain.answer(body)["correct"]
    brain.finish({"leave_behind": None})
    journal = brain.journal({})
    entry = journal["runs"][-1]
    assert entry["ending_kind"] in ENDINGS and entry["secrets"] == 1
    assert [e["found"] for e in journal["endings"]].count(True) == 1
    # the next journey remembers this one
    brain.new_run({})
    assert brain.run.previous["ending_kind"] == entry["ending_kind"]

import json
import random
import threading
import urllib.request
from datetime import date, datetime

import pytest
from conftest import SAMPLE_PROFILE, FakeLLM

from llm.narrator import Narrator
from player.data import PlayerData
from story.insights import find_insights
from story.plan import PLAN_SCHEMA, fallback_plan, merge_plan
from story.puzzles import choose_puzzles
from story.run import Run, build_layout

RICH = json.loads(json.dumps(SAMPLE_PROFILE))
RICH["spotify"].update({
    "top_tracks_short": [{"id": f"s{i}", "name": f"Now {i}", "artists": [f"A{i}"]} for i in range(12)],
    "top_artists_short": ["New Love", "Joy Band", "X", "Y"],
    "top_artists_long": ["Old Friend", "Joy Band", "Z", "W", "V", "U", "T", "S"],
    "recent_tracks": ["Loop - Song"] * 4 + ["One - a", "Two - b", "Three - c", "Four - d"],
})
TODAY = date(2026, 3, 10)


@pytest.fixture
def rich():
    return PlayerData.from_profile(RICH)


def test_insights_find_meaningful_patterns(rich):
    found = {i.kind: i for i in find_insights(rich, TODAY, datetime(2026, 3, 10, 2))}
    assert "Old Friend" in found["faded_artist"].text
    assert "New Love" in found["new_obsession"].text
    assert "4 times" in found["on_repeat"].text
    assert "Charles" in found["birthday"].text
    assert "night" in found
    weights = [i.weight for i in find_insights(rich, TODAY)]
    assert weights == sorted(weights, reverse=True)


def test_no_data_still_works():
    assert find_insights(PlayerData(), TODAY, datetime(2026, 3, 10, 14)) == []
    puzzles = choose_puzzles(PlayerData(), random.Random(1), today=TODAY)
    assert len(puzzles) == 3 and all(p.kind == "riddle" for p in puzzles)


def test_puzzle_answers_come_from_real_data(rich):
    puzzles = choose_puzzles(rich, random.Random(2), today=TODAY)
    assert [p.id for p in puzzles] == ["p1", "p2", "p3"]
    for p in puzzles:
        assert len(p.options) == 4 and len(set(p.options)) == 4
        assert 0 <= p.answer < 4
    by_kind = {p.kind: p for p in puzzles}
    assert by_kind["on_repeat"].options[by_kind["on_repeat"].answer] == "Loop - Song"
    assert puzzles[-1].kind == "on_repeat"  # most personal question comes last
    assert "answer" not in puzzles[0].public()


def test_layout_is_connected_with_locks():
    rooms = build_layout(random.Random(3))
    assert len(rooms) == 10
    for act, hub in ((1, 0), (2, 3), (3, 6)):
        assert rooms[hub]["exits"]["N"]["lock"] == f"p{act}"
    seen, todo = set(), ["r0"]
    while todo:
        rid = todo.pop()
        seen.add(rid)
        for e in rooms[int(rid[1:])]["exits"].values():
            if e["to"] not in seen:
                todo.append(e["to"])
    assert len(seen) == 10


def test_bad_ai_plan_falls_back_per_field(rich):
    base = fallback_plan("Ada", [], random.Random(1))
    plan = merge_plan(base, {"title": "**Real Title**", "rooms": [{"title": "", "mood": "angry"}],
                             "characters": "broken"})
    assert plan["title"] == "Real Title"
    assert plan["rooms"][0]["title"] == base["rooms"][0]["title"]
    assert plan["rooms"][0]["mood"] == "angry"
    assert plan["characters"] == base["characters"]
    assert len(PLAN_SCHEMA["required"]) == 8  # the story arc joined in Phase 5


def new_run(data, llm=None):
    return Run.new(data, Narrator(llm or FakeLLM()), random.Random(5))


def test_full_journey(rich, tmp_path):
    llm = FakeLLM(replies=[{}])  # empty plan -> fallback plan
    run = new_run(rich, llm)
    pub = run.public()
    assert len(pub["rooms"]) == 10 and pub["rooms"][0]["exits"]["N"]["locked"]
    assert "answer" not in json.dumps(pub["puzzles"])
    assert "Find the memory" in pub["state"]["objective"]

    llm.replies = [{"reply": "That hurt.", "tone": "hostile"}, {"reply": "Stop.", "tone": "hostile"}]
    out = run.talk(Narrator(llm), "child", "I will kill you")
    assert (out["reply"], out["tone"], out["trust"], out["trust_change"]) == ("That hurt.", "hostile", -1, -1)
    assert run.talk(Narrator(llm), "child", "I mean it")["trust_change"] == -2  # repeated cruelty cuts deeper

    p1 = run.puzzles["p1"]
    blocked = run.answer("p1", p1.answer)
    assert blocked.get("needs_memory") and "p1" not in run.solved  # the lock wants its memory first
    run.pickup("m1")
    assert "locked door" in run.objective()
    assert run.answer("p1", p1.answer)["correct"]
    run.pickup("m2")
    wrong = (run.puzzles["p2"].answer + 1) % 4
    result = run.answer("p2", wrong)
    assert not result["correct"] and "answer was" in result["line"]
    assert not run.public()["rooms"][0]["exits"]["N"]["locked"]

    llm.replies = [{"title": "Fine", "ending": "word " * 60}]
    ending = run.finish(Narrator(llm), "m2")
    assert ending["title"] == "Fine"
    ending_prompt = llm.calls[-1]["user"]
    assert "I will kill you" in ending_prompt and "leave behind" in ending_prompt

    run.save(tmp_path / "run.json")
    loaded = Run.load(tmp_path / "run.json")
    assert loaded.to_dict() == run.to_dict()


def test_trusted_characters_hint_at_the_lock(rich):
    llm = FakeLLM(replies=[{}])
    run = new_run(rich, llm)
    answer = run.puzzles["p1"].options[run.puzzles["p1"].answer]
    llm.replies = [{"reply": "Hm.", "tone": "evasive"}]
    run.talk(Narrator(llm), "child", "what is this place")
    assert "don't trust them enough" in llm.calls[-1]["user"]
    llm.replies = [{"reply": "Oh.", "tone": "kind"}, {"reply": "Listen.", "tone": "kind"}]
    run.talk(Narrator(llm), "child", "I'm sorry, I missed you")
    run.talk(Narrator(llm), "child", "what will the lock ask?")
    assert f'clear hint pointing to "{answer}"' in llm.calls[-1]["user"]


def test_interview_answers_drive_the_story(rich):
    llm = FakeLLM(replies=[{}])
    run = Run.new(rich, Narrator(llm), random.Random(1), interview={"days": "writing code", "miss": "my grandmother"})
    plan_prompt = llm.calls[0]["user"]
    assert "my grandmother" in plan_prompt and "writing code" in plan_prompt
    assert run.insights[0]["kind"].startswith("interview_")


def test_fallback_replies_dont_repeat(rich):
    run = Run.new(rich, Narrator(None), random.Random(1))
    replies = [run.talk(Narrator(None), "child", f"hello {i}")["reply"] for i in range(4)]
    assert len(set(replies)) == 4


def test_characters_overhear_each_other(rich):
    llm = FakeLLM()
    run = new_run(rich, llm)
    run.talk(Narrator(llm), "child", "I miss playing music")
    run.talk(Narrator(llm), "archivist", "hello")
    assert "I miss playing music" in llm.calls[-1]["user"]


def test_offline_run(rich):
    run = Run.new(rich, Narrator(None), random.Random(1))
    assert run.talk(Narrator(None), "shadow", "hi")["reply"]
    assert run.finish(Narrator(None), None)["ending"]


def test_server_end_to_end(tmp_path, monkeypatch):
    import server

    monkeypatch.setattr(server, "RUN_PATH", tmp_path / "run.json")
    brain = server.Brain(sync=False, music=False, client=FakeLLM(), voices=False)
    brain.data = PlayerData.from_profile(RICH)
    srv = server.serve(brain, port=0)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def call(path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        assert call("/health")[1]["ok"]
        assert call("/talk", {"character": "child", "text": "hi"})[0] == 400  # no run yet
        status, pub = call("/run/new", {})
        assert status == 200 and len(pub["rooms"]) == 10
        assert call("/enter", {"room": "r1", "light": 64})[1]["objective"]
        assert call("/talk", {"character": "child", "text": "hi"})[1]["reply"]
        assert call("/answer", {"puzzle": "p1", "choice": 0})[1]["needs_memory"]
        assert call("/pickup", {"memory": "m1"})[1]["inventory"] == ["m1"]
        assert "correct" in call("/answer", {"puzzle": "p1", "choice": 0})[1]
        assert call("/interview")[1]["questions"]
        assert call("/voice", {"text": "hi", "speaker": "child"})[1] == {"path": None}
        assert call("/run/new", {"resume": True})[1]["state"]["current"] == "r1"
        assert call("/finish", {"leave_behind": "m1"})[1]["ending"]
        assert call("/nope")[0] == 404
    finally:
        srv.shutdown()


def test_obvious_hostility_is_caught_even_if_the_model_misses_it(rich):
    llm = FakeLLM(replies=[{}])
    run = new_run(rich, llm)
    llm.replies = [{"reply": "Hm?", "tone": "curious"}]
    out = run.talk(Narrator(llm), "child", "Fuck off")
    assert out["tone"] == "hostile" and out["trust_change"] < 0
    assert "Their next message is cruel" in llm.calls[-1]["user"]


def test_characters_never_repeat_themselves(rich):
    llm = FakeLLM(replies=[{}])
    run = new_run(rich, llm)
    opening = run.character_info("child")["opening_line"]
    llm.replies = [{"reply": f"{opening} Something new.", "tone": "honest"},
                   {"reply": f"{opening} Something new.", "tone": "honest"}]
    first = run.talk(Narrator(llm), "child", "hello there friend")["reply"]
    assert first == "Something new."
    second = run.talk(Narrator(llm), "child", "hello again friend")["reply"]
    assert second and second != first  # fully repeated -> a fresh fallback line


def test_asking_how_to_progress_gets_a_plain_answer(rich):
    llm = FakeLLM(replies=[{}])
    run = new_run(rich, llm)
    llm.replies = [{"reply": "The maze remembers every click.", "tone": "curious"}]
    out = run.talk(Narrator(llm), "child", "Bro just let me pass to the next room")
    assert "memory is in the room to the" in out["reply"]
    run.pickup("m1")
    llm.replies = [{"reply": "Hm.", "tone": "curious"}]
    run.current = "r1"
    assert "back to the hall" in run.talk(Narrator(llm), "child", "how do I get out")["reply"]


def test_short_or_curious_messages_dont_buy_trust(rich):
    llm = FakeLLM(replies=[{}])
    run = new_run(rich, llm)
    llm.replies = [{"reply": "Yes?", "tone": "kind"}, {"reply": "Oh?", "tone": "curious"}]
    assert run.talk(Narrator(llm), "child", "a")["trust_change"] == 0
    assert run.talk(Narrator(llm), "child", "what is this place really")["trust_change"] == 0


def test_characters_never_take_the_players_name():
    base = fallback_plan("Gabriel", [], random.Random(1))
    data = {"characters": [{"name": "Gabriel, 14"}, {"name": "Age 9"}, {"name": "The Veil"}]}
    plan = merge_plan(base, data, player_name="Gabriel")
    assert [c["name"] for c in plan["characters"]] == [base["characters"][0]["name"],
                                                       base["characters"][1]["name"], "The Veil"]


def test_characters_are_never_real_people():
    from story.plan import is_real_person

    assert is_real_person("Gabriel, 14", "Gabriel", [])
    assert is_real_person("Gabe", "Gabriel", [])
    assert is_real_person("Little Gabby", "Gabriel", [])
    assert is_real_person("Charles the Keeper", "Ada", ["Charles Babbage"])
    assert is_real_person("Age 9", "Ada", [])
    assert not is_real_person("The Archivist", "Gabriel", ["Charles Babbage"])
    assert not is_real_person("Lívia", "Gabriel", ["Charles Babbage"])


def test_room_themes_follow_what_the_room_is_about():
    from story.run import room_theme

    assert room_theme("memory", "The Static Room", "A looping video plays on a wall screen.") == "cinema"
    assert room_theme("memory", "Tinoco's Echo", "A record player turns a vinyl nobody chose.") == "records"
    assert room_theme("hub", "The Waiting Hall", "Somebody's birthday is circled in red.") == "calendar"
    assert room_theme("heart", "Anything", "anything") == "mirror"
    assert room_theme("hub", "A Bare Corridor", "Grey walls.") == "hall"
    pub = Run.new(PlayerData.from_profile(SAMPLE_PROFILE), Narrator(None), random.Random(4)).public()
    assert all(r["theme"] for r in pub["rooms"])

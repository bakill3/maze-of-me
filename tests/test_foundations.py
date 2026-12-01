"""Phase 1: streaming replies, priorities, the early ending, save migration, journal and settings."""

import json
import random
import time

import pytest
from conftest import SAMPLE_PROFILE, FakeLLM

from llm.client import PRIORITY, Aborted
from llm.narrator import Narrator
from player.data import PlayerData
from story.run import RUN_VERSION, Run, classify_tone


@pytest.fixture
def brain():
    import server

    b = server.Brain(sync=False, music=False, client=FakeLLM(replies=[{}]), voices=False)
    b.data = PlayerData.from_profile(SAMPLE_PROFILE)
    b.new_run({})
    return b


def poll_until_done(brain, job_id, timeout=5.0):
    sentences, since, deadline = [], 0, time.time() + timeout
    while time.time() < deadline:
        out = brain.talk_poll({"id": job_id, "since": since})
        sentences += out["sentences"]
        since += len(out["sentences"])
        if out["done"]:
            return sentences, out
        time.sleep(0.02)
    raise AssertionError("conversation never finished")


def test_streamed_reply_arrives_sentence_by_sentence(brain):
    brain.narrator.client.replies = [{"text": "You took your time. I kept your drawings. Do you remember them?"}]
    job = brain.talk_start({"character": "child", "text": "Hello, I'm sorry I was away so long"})
    sentences, out = poll_until_done(brain, job["id"])
    assert [s["text"] for s in sentences] == ["You took your time.", "I kept your drawings.", "Do you remember them?"]
    assert out["result"]["tone"] == "kind" and out["result"]["trust_change"] == 1
    assert brain.run.characters["child"]["history"][-1]["reply"].startswith("You took your time.")


def test_asking_for_help_gets_a_plain_first_sentence(brain):
    brain.narrator.client.replies = [{"text": "The maze remembers every click."}]
    job = brain.talk_start({"character": "child", "text": "how do I get to the next room?"})
    sentences, _ = poll_until_done(brain, job["id"])
    assert "memory is in the room to the" in sentences[0]["text"]


def test_offline_stream_falls_back_to_a_written_line(brain):
    brain.narrator.client = None
    job = brain.talk_start({"character": "child", "text": "hello there"})
    sentences, out = poll_until_done(brain, job["id"])
    assert len(sentences) == 1 and sentences[0]["text"] == out["result"]["reply"]


def test_repeated_sentences_are_dropped_while_streaming(brain):
    opening = brain.run.character_info("child")["opening_line"]
    brain.narrator.client.replies = [{"text": f"{opening} Something new here."}]
    job = brain.talk_start({"character": "child", "text": "hi again friend"})
    sentences, _ = poll_until_done(brain, job["id"])
    assert [s["text"] for s in sentences] == ["Something new here."]


def test_unknown_conversation_is_a_bad_request(brain):
    with pytest.raises(LookupError):
        brain.talk_poll({"id": "nope"})


def test_background_streams_step_aside_for_the_player():
    narrator = Narrator(FakeLLM(replies=[{"text": "one two three four five"}]))
    with PRIORITY.foreground(), pytest.raises(Aborted):
        list(narrator.stream("s", "u", should_abort=PRIORITY.busy))
    assert not PRIORITY.busy()


def test_tone_from_words_alone():
    assert classify_tone("Fuck off") == "hostile"
    assert classify_tone("I'm so tired and lonely") == "sad"
    assert classify_tone("thank you for waiting") == "kind"
    assert classify_tone("what is this place?") == "curious"
    assert classify_tone("ok") == "evasive"
    assert classify_tone("I used to draw every single day") == "honest"


def test_ending_drafted_early_makes_the_finish_instant():
    llm = FakeLLM(replies=[{}])
    run = Run.new(PlayerData.from_profile(SAMPLE_PROFILE), Narrator(llm), random.Random(1))
    llm.replies = [{"text": "Echoes Kept\n\n" + ("You walked far. " * 25) + "\n\nGo home."}]
    assert run.draft_ending(Narrator(llm))["title"] == "Echoes Kept"
    run.pickup("m1")
    calls = len(llm.calls)
    ending = run.finish(Narrator(llm), "m1")
    assert len(llm.calls) == calls  # no AI call at the finish
    assert "set down" in ending["ending"] and ending["ending"].endswith("Go home.")


def test_brain_drafts_the_ending_once_every_lock_is_open(brain):
    run = brain.run
    for i in (1, 2, 3):
        run.pickup(f"m{i}")
    brain.narrator.client.replies = [{"text": "A Quiet Door\n\n" + ("You listened. " * 30) + "\n\nGo on."}]
    for i in (1, 2, 3):
        brain.answer({"puzzle": f"p{i}", "choice": 0})
    brain._drafting.join(timeout=5)
    assert run.ending_draft and run.ending_draft["title"] == "A Quiet Door"
    assert brain.finish({"leave_behind": None})["title"] == "A Quiet Door"


def test_v2_saves_migrate_and_old_saves_are_archived(tmp_path):
    run = Run.new(PlayerData.from_profile(SAMPLE_PROFILE), Narrator(None), random.Random(2))
    v2 = run.to_dict()
    v2["version"] = 2
    v2.pop("ending_draft")
    path = tmp_path / "run_save.json"
    path.write_text(json.dumps(v2), encoding="utf-8")
    loaded = Run.load(path)
    assert loaded is not None and loaded.ending_draft is None and loaded.to_dict()["version"] == RUN_VERSION

    path.write_text(json.dumps({"version": 1, "rooms": []}), encoding="utf-8")
    Run.archived = None
    assert Run.load(path) is None
    assert not path.exists() and Run.archived and Run.archived.exists()  # moved aside, never deleted


def test_journal_and_settings(brain):
    import server

    brain.run.pickup("m1")
    brain.finish({"leave_behind": "m1"})
    entry = brain.journal({})["runs"][-1]
    assert entry["left_behind"] and entry["ending"]
    assert server.JOURNAL_PATH.exists()
    out = brain.set_settings({"story_mode": True, "nonsense": 1})
    assert out["story_mode"] is True and "nonsense" not in out
    assert json.loads(server.SETTINGS_PATH.read_text(encoding="utf-8"))["story_mode"] is True


def test_switching_a_source_off_hides_its_data(brain):
    brain.profile = json.loads(json.dumps(SAMPLE_PROFILE))
    brain.set_settings({"sources": {"spotify": False}})
    assert brain.data.tracks == [] and brain.data.contacts  # Spotify gone, Google still there
    assert brain.data_sources({})["spotify"]["enabled"] is False
    brain.set_settings({"sources": {"spotify": True}})
    assert brain.data.tracks


def test_local_sources_follow_the_players_choice(brain, monkeypatch):
    import os

    brain.set_settings({"sources": {"browser": False}})
    assert os.environ["BROWSER_HISTORY"] == "false"


def test_forget_everything_needs_confirmation_and_wipes_the_sandbox(brain):
    import server
    from config import Config

    Config.PROFILE_PATH.write_text("{}", encoding="utf-8")
    Config.TOKENS_DIR.mkdir(parents=True, exist_ok=True)
    (Config.TOKENS_DIR / "google.json").write_text("{}", encoding="utf-8")
    brain.save()
    with pytest.raises(ValueError):
        brain.forget({})
    out = brain.forget({"confirm": "forget everything"})
    assert not Config.PROFILE_PATH.exists() and not Config.TOKENS_DIR.exists() and not server.RUN_PATH.exists()
    assert "google" in out["revoke"] and brain.run is None and brain.profile == {}


def test_health_explains_a_missing_ai(brain):
    brain.narrator.client = None
    brain.client.host = "http://127.0.0.1:1"
    status = brain.health({})["ai_status"]
    assert status["state"] == "not_running" and "ollama" in status["fix"].lower()

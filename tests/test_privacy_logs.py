"""The log must never contain the player's data or raw AI output (unless debug logging is on)."""

import json
import logging

from conftest import SAMPLE_PROFILE

from llm.client import LLMError, OllamaClient
from player.data import PlayerData
from utils.logs import describe

SECRETS = ["Zephyrine", "Quillfeather Marrow", "Obsidian Lullaby", "Kestrelmoor"]


def secret_profile() -> dict:
    p = json.loads(json.dumps(SAMPLE_PROFILE))
    p["google"]["profile"] = {"name": "Zephyrine Quillfeather", "given_name": "Zephyrine"}
    p["google"]["contacts"] = [{"name": "Quillfeather Marrow", "birthday": {"month": 3, "day": 12}}]
    p["google"]["tasks"] = ["Call Kestrelmoor"]
    p["spotify"]["playlists"] = ["Obsidian Lullaby"]
    return p


class LeakyLLM:
    """A model that fails with output full of the player's data (as a real one might)."""

    def chat_json(self, system, user, schema, temperature=0.9, max_tokens=600):
        raise LLMError("Model returned invalid JSON: " + " ".join(SECRETS))


def test_describe_hides_messages_unless_debug(monkeypatch):
    exc = ValueError("Zephyrine's secret")
    monkeypatch.delenv("MAZE_DEBUG_LOGS", raising=False)
    assert describe(exc) == "ValueError"
    monkeypatch.setenv("MAZE_DEBUG_LOGS", "true")
    assert "Zephyrine" in describe(exc)


def test_invalid_model_output_is_not_logged(monkeypatch, caplog):
    monkeypatch.delenv("MAZE_DEBUG_LOGS", raising=False)

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "not json at all, Zephyrine likes Obsidian Lullaby"}}

    monkeypatch.setattr("llm.client.requests.post", lambda *a, **k: FakeResponse())
    client = OllamaClient("http://127.0.0.1:1", "x")
    with caplog.at_level(logging.DEBUG):
        try:
            client.chat_json("s", "u", {"type": "object"})
        except LLMError as exc:
            assert "Zephyrine" not in str(exc)
    info_and_up = [r.getMessage() for r in caplog.records if r.levelno >= logging.INFO]
    assert not any("Zephyrine" in m for m in info_and_up)


def test_a_whole_journey_logs_nothing_personal(tmp_path, monkeypatch, caplog):
    import server

    monkeypatch.delenv("MAZE_DEBUG_LOGS", raising=False)
    monkeypatch.setattr(server, "RUN_PATH", tmp_path / "run.json")
    brain = server.Brain(sync=False, music=False, client=LeakyLLM(), voices=False)
    brain.profile = secret_profile()
    brain.data = PlayerData.from_profile(brain.profile)
    with caplog.at_level(logging.INFO):
        brain.new_run({"interview": {"miss": "Kestrelmoor", "days": "Obsidian Lullaby"}})
        brain.talk({"character": "child", "text": "Zephyrine is my name"})
        brain.pickup({"memory": "m1"})
        brain.answer({"puzzle": "p1", "choice": 0})
        brain.finish({"leave_behind": "m1"})
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert logged  # we did log events
    for secret in SECRETS:
        assert secret not in logged

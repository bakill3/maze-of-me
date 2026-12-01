"""Phase 7: the first-run setup (model choice, model download through Ollama, voices)."""

import json
import subprocess
import threading

import pytest
from conftest import FakeLLM

import server


@pytest.fixture
def brain(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "RUN_PATH", tmp_path / "run.json")
    return server.Brain(sync=False, music=False, client=FakeLLM(), voices=False)


def test_model_fits_the_graphics_card():
    assert server.recommended_model(12.0) == "qwen3:8b"
    assert server.recommended_model(8.0) == "qwen3:8b"
    assert server.recommended_model(6.0) == "gemma3:4b"
    assert server.recommended_model(None) == "gemma3:4b"  # unknown card: the safe choice


def test_unknown_gpu_is_none(monkeypatch):
    def missing(*a, **k):
        raise OSError("no nvidia-smi")

    monkeypatch.setattr(subprocess, "run", missing)
    assert server.gpu_memory_gb() is None

    class Done:
        stdout = "12282\n"

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Done())
    assert server.gpu_memory_gb() == 12.0


def test_setup_status(brain, monkeypatch):
    monkeypatch.setattr(server, "gpu_memory_gb", lambda: 6.0)
    s = brain.setup_status({})
    assert s["ai"]["state"] == "ready" and s["recommended"] == "gemma3:4b" and s["vram_gb"] == 6.0
    assert s["voices"]["state"] == "off" and s["pull"] == {"state": "idle"}
    assert ("GET", "/setup") in server.ROUTES and ("POST", "/setup/pull") in server.ROUTES


def test_only_known_models_can_be_pulled(brain):
    with pytest.raises(ValueError):
        brain.setup_pull({"model": "anything:70b"})


class FakeStream:
    def __init__(self, lines):
        self.lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        pass

    def iter_lines(self):
        yield from (json.dumps(x).encode() for x in self.lines)


class FakeClient:
    def __init__(self, host, model, timeout):
        self.host, self.model = host, model

    def status(self):
        return True, "ok"


def wait_for(brain, state):
    for _ in range(200):
        if brain._pull["state"] == state:
            return
        threading.Event().wait(0.01)
    raise AssertionError(brain._pull)


def test_model_download_reports_progress_and_switches_model(brain, monkeypatch, tmp_path):
    lines = [{"status": "pulling manifest"}, {"status": "downloading", "total": 100, "completed": 40},
             {"status": "success", "total": 100, "completed": 100}]
    monkeypatch.setattr(server.requests, "post", lambda *a, **k: FakeStream(lines))
    monkeypatch.setattr(server, "OllamaClient", FakeClient)
    out = brain.setup_pull({"model": "gemma3:4b"})
    assert out["state"] == "pulling"
    wait_for(brain, "done")
    assert brain.client.model == "gemma3:4b" and brain.settings["model"] == "gemma3:4b"
    assert json.loads(server.SETTINGS_PATH.read_text(encoding="utf-8"))["model"] == "gemma3:4b"


def test_model_download_failure_is_explained(brain, monkeypatch):
    def offline(*a, **k):
        raise server.requests.ConnectionError("offline")

    monkeypatch.setattr(server.requests, "post", offline)
    brain.setup_pull({"model": "qwen3:8b"})
    wait_for(brain, "failed")
    assert brain._pull["status"]


def test_voices_off_means_nothing_to_download(brain):
    assert brain.setup_voices({})["state"] == "off"


def test_a_second_brain_steps_aside(monkeypatch):
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        port = s.getsockname()[1]
        assert server.port_taken(port)
    assert not server.port_taken(port)


def test_starting_brain_answers_wait():
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer

    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.StartingHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/health", timeout=5)
        raise AssertionError("should be 503")
    except urllib.error.HTTPError as e:
        assert e.code == 503 and json.loads(e.read())["starting"] is True
    finally:
        srv.shutdown()


def test_brain_moves_past_a_port_another_program_uses(monkeypatch):
    import socket

    # another program on the first port, nothing on the second
    with socket.socket() as foreign, socket.socket() as probe:
        foreign.bind(("127.0.0.1", 0))
        foreign.listen(1)
        busy = foreign.getsockname()[1]
        probe.bind(("127.0.0.1", 0))
        free = probe.getsockname()[1]
        probe.close()
        assert server.choose_port([busy, free]) == free


def test_a_running_brain_is_recognised(monkeypatch):
    monkeypatch.setattr(server, "port_taken", lambda port: True)
    monkeypatch.setattr(server, "is_brain", lambda port: port == 2)
    assert server.choose_port([1, 2, 3]) is None  # port 1 is foreign, port 2 already has a brain

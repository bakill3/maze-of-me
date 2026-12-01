from conftest import FakeLLM

from llm.narrator import MAX_FAILURES, Narrator, _clean


def test_model_junk_and_markdown_are_stripped():
    assert _clean("**Hello** <start_of_image> there <END>", 400) == "Hello there"


def test_leaked_json_tail_is_cut():
    leaked = "Do you feel it, the way it bends toward your sorrow?” } সৌতা :"
    assert _clean(leaked, 400) == "Do you feel it, the way it bends toward your sorrow?"


def test_paragraphs_are_kept_when_asked():
    text = ("word " * 30) + "\n\n" + ("<start_of_image> more " * 10)
    out = _clean(text, 2000, paragraphs=True)
    assert "\n\n" in out and "<start_of_image>" not in out


def test_non_text_becomes_empty():
    assert _clean(None, 50) == "" and _clean(5, 50) == ""


def test_goes_offline_after_repeated_failures():
    narrator = Narrator(FakeLLM(fail=True))
    for _ in range(MAX_FAILURES):
        assert narrator._ask("s", "u", {"type": "object"}) is None
    assert not narrator.online


def test_a_success_resets_the_failure_count():
    llm = FakeLLM(fail=True)
    narrator = Narrator(llm)
    narrator._ask("s", "u", {"type": "object"})
    llm.fail = False
    assert narrator._ask("s", "u", {"type": "object", "properties": {"reply": {}}}) == {"reply": "I remember you."}
    llm.fail = True
    for _ in range(MAX_FAILURES - 1):
        narrator._ask("s", "u", {"type": "object"})
    assert narrator.online


def test_classify_tracks():
    narrator = Narrator(FakeLLM(replies=[{"moods": ["happy", "weird"]}]))
    assert narrator.classify_tracks(["a", "b"]) == ["happy", "neutral"]
    assert Narrator(FakeLLM(replies=[{"moods": ["happy"]}])).classify_tracks(["a", "b"]) is None
    assert Narrator(None).classify_tracks(["a"]) is None

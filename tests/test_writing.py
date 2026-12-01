"""Phase 5: the quality gate, character voices and secrets, the story arc, narrator remarks, and
the emotional-safety layer."""

import random

from conftest import SAMPLE_PROFILE, FakeLLM

from llm import fallback
from llm.narrator import Narrator
from llm.quality import scrub, sentence_issue
from player.data import PlayerData
from story.plan import PLAN_SCHEMA, fallback_plan, merge_plan
from story.run import REMARKS, Run
from story.safety import SUPPORT_LINE, harms_real_person, is_distressed, is_tender


def new_run(interview=None, seed=4) -> Run:
    return Run.new(PlayerData.from_profile(SAMPLE_PROFILE), Narrator(FakeLLM(replies=[{}])), random.Random(seed),
                   interview=interview)


def prompt(run: Run, cid: str = "child", text: str = "hello") -> tuple[str, str]:
    info = run.character_info(cid)
    act = ["child", "archivist", "shadow"].index(cid) + 1
    return run._talk_prompt(cid, info, run.characters[cid], act, text)


# ---------------------------------------------------------------------- quality gate
def test_quality_gate_rejects_generated_sounding_lines():
    assert sentence_issue("As an AI, I can't feel the walls.") == "assistant"
    assert sentence_issue("I'm here to help you find your way.") == "assistant"
    assert sentence_issue("The room is a tapestry of forgotten songs.") == "cliche"
    assert sentence_issue("Some doors only open when you stop pushing.") == "cliche"
    assert sentence_issue("no no no no") == "stutter"
    assert sentence_issue("word " * 50) == "too long"
    assert sentence_issue("...") == "empty"
    assert sentence_issue("You used to hum that song on the bus. Do you remember that?") is None


def test_rejected_sentences_never_reach_the_player():
    run = new_run()
    ctx = run.talk_prepare("child", "hi")
    assert run.accept_sentence(ctx, "As an AI language model, I must say hello.") == ""
    assert run.accept_sentence(ctx, "You kept the blue notebook, didn't you?")
    assert ctx["rejected"] == 1


def test_everything_rejected_falls_back_to_the_characters_own_voice():
    run = new_run()
    llm = FakeLLM(replies=[{"reply": "I'm here to help. A tapestry of feelings.", "tone": "kind"}])
    out = run.talk(Narrator(llm), "shadow", "hello there friend")
    assert out["reply"] in fallback.REPLIES["shadow"] + fallback.REPLIES["child"] + fallback.REPLIES["archivist"]


def test_hand_written_lines_pass_their_own_quality_gate():
    for pool in list(fallback.REPLIES.values()) + [fallback.GENTLE]:
        assert len(pool) == len(set(pool)) >= 4
        for line in pool:
            assert sentence_issue(line) is None, line


def test_scrub_keeps_something():
    assert scrub("A tapestry of light. A real door.") == "A real door."
    assert scrub("A tapestry of light.") == "A tapestry of light."


# ---------------------------------------------------------------------- story arc and characters
def test_plan_has_an_arc_and_characters_have_voices_and_secrets():
    assert "arc" in PLAN_SCHEMA["required"]
    item = PLAN_SCHEMA["properties"]["characters"]["items"]
    assert {"voice", "secret"} <= set(item["required"])
    base = fallback_plan("Sam", [], random.Random(1))
    assert all(c["voice"] and c["secret"] for c in base["characters"])
    assert set(base["arc"]) == {"setup", "turn", "revelation"}
    merged = merge_plan(base, {"arc": {"turn": "The walls are yours."},
                               "characters": [{"voice": "whispers only", "secret": "It was never lost."}]})
    assert merged["arc"]["turn"] == "The walls are yours." and merged["arc"]["setup"] == base["arc"]["setup"]
    assert merged["characters"][0]["voice"] == "whispers only"


def test_characters_keep_their_secret_until_trusted():
    run = new_run()
    secret = run.character_info("child")["secret"]
    _, user = prompt(run)
    assert "Don't tell it yet" in user and "Where the story is now" in user
    run.characters["child"]["trust"] = 2
    _, user = prompt(run)
    assert "may now let slip" in user and secret in user


def test_old_plans_without_voices_still_work():
    run = new_run()
    for c in run.plan["characters"]:
        c.pop("voice")
        c.pop("secret")
    run.plan.pop("arc")
    system, user = prompt(run)
    assert "How you talk" not in system and "secret" not in user.lower()


# ---------------------------------------------------------------------- narrator remarks
def test_narrator_notices_rushing_lingering_kindness_and_cruelty():
    run = new_run()
    t = 1000.0
    for room in ["r1", "r0", "r2", "r0"]:  # four rooms, two seconds apart
        t += 2.0
        out = run.enter(room, now=t)
    assert out["remark"] == REMARKS["rushing"]

    run = new_run()
    run.enter("r1", now=0.0)
    for room, when in [("r0", 1.0), ("r2", 2.0)]:
        run.enter(room, now=when)
    assert run.enter("r0", now=200.0)["remark"] in (REMARKS["lingering"], REMARKS["rushing"])

    cruel = new_run()
    cruel.tones = ["hostile", "hostile"]
    remarks = [cruel.enter(r, now=i * 30.0)["remark"] for i, r in enumerate(["r1", "r0", "r2", "r0"])]
    assert REMARKS["cruel"] in remarks

    kind = new_run()
    kind.tones = ["kind", "honest"]
    remarks = [kind.enter(r, now=i * 30.0)["remark"] for i, r in enumerate(["r1", "r0", "r2", "r0"])]
    assert REMARKS["kind"] in remarks


def test_each_remark_only_once_and_not_too_often():
    run = new_run()
    run.tones = ["hostile", "hostile"]
    remarks = [run.enter(r, now=i * 30.0)["remark"] for i, r in enumerate(["r1", "r0", "r2", "r0"] * 4)]
    said = [r for r in remarks if r]
    assert len(said) == len(set(said))
    gaps = [i for i, r in enumerate(remarks) if r]
    assert all(b - a >= 3 for a, b in zip(gaps, gaps[1:], strict=False))


# ---------------------------------------------------------------------- emotional safety
def test_distress_detection():
    for text in ["I want to die", "honestly I feel worthless", "nobody would miss me", "I hate myself",
                 "quero morrer"]:
        assert is_distressed(text), text
    for text in ["this game is killing me lol", "I'd die for a coffee", "the Shadow wants me dead?",
                 "I hate this maze"]:
        assert not is_distressed(text), text


def test_distress_in_the_interview_makes_the_whole_journey_gentle():
    run = new_run(interview={"days": "nothing", "miss": "my dad", "avoid": "everything, I feel hopeless"})
    assert run.gentle and run.state()["gentle"]
    system, user = prompt(run, "shadow")
    assert "GENTLE" in system and "ACT III" not in system
    assert "No riddles, no tests" in user
    assert "GENTLE" in run._ending_system()


def test_distress_in_conversation_turns_gentle_and_offers_support_once():
    run = new_run()
    assert not run.gentle
    llm = FakeLLM(replies=[{"reply": "I'm here. Sit with me.", "tone": "sad"},
                           {"reply": "Still here.", "tone": "sad"}])
    first = run.talk(Narrator(llm), "child", "I don't know, I just want to die sometimes")
    assert run.gentle and first["support"] == SUPPORT_LINE and first["gentle"]
    assert first["tone"] == "sad" and first["trust_change"] >= 0  # "die" here is pain, not cruelty
    second = run.talk(Narrator(llm), "child", "I can't go on")
    assert "support" not in second  # said once, not on every line
    assert run.characters["child"]["trust"] >= 0  # sadness never costs trust


def test_gentle_fallbacks_are_soft():
    run = new_run()
    run.gentle = True
    line = run._fallback_reply(Narrator(None), "shadow", run.characters["shadow"])
    assert line in fallback.GENTLE


def test_real_people_are_never_made_villains():
    assert harms_real_person("Charles never loved you.", ["Charles Dickens"])
    assert harms_real_person("charles laughed at you", ["Charles"])
    assert not harms_real_person("Charles saved you a seat.", ["Charles"])
    assert not harms_real_person("Someone never loved you.", ["Charles"])
    run = new_run()
    run.people = ["Charles"]
    ctx = run.talk_prepare("shadow", "who is Charles?")
    assert run.accept_sentence(ctx, "Charles betrayed you, and you know it.") == ""
    assert run.accept_sentence(ctx, "Charles remembers your birthday too.")


def test_tender_interview_answers_are_flagged_for_care():
    assert is_tender("my grandmother, she passed away last year")
    run = new_run(interview={"miss": "my grandmother, she passed away last year"})
    assert not run.gentle  # grief is tender, not an emergency
    system, user = prompt(run, "shadow")
    assert "Tender (handle with great care" in user and "Care rules" in system


def test_care_rules_reach_every_prompt():
    run = new_run()
    for cid in ("child", "archivist", "shadow"):
        assert "never mock them, blame them or make them sinister" in prompt(run, cid)[0]
    assert "Care rules" in run._ending_system()


def test_safety_fields_survive_a_save(tmp_path):
    run = new_run()
    run.gentle, run.support_shown, run.remarks = True, True, ["kind"]
    run.save(tmp_path / "run.json")
    loaded = Run.load(tmp_path / "run.json")
    assert loaded.gentle and loaded.support_shown and loaded.remarks == ["kind"]


def test_pain_is_never_read_as_cruelty_in_the_prompt():
    run = new_run()
    _, user = prompt(run, "shadow", "sometimes I just want to die")
    assert "real pain" in user and "cruel" not in user.split("Player:")[-2]


def test_a_distressed_interview_softens_the_story_plan_too():
    llm = FakeLLM(replies=[{}])
    Run.new(PlayerData.from_profile(SAMPLE_PROFILE), Narrator(llm), random.Random(1),
            interview={"avoid": "honestly everything, I feel worthless"})
    assert "GENTLE" in llm.calls[0]["system"]
    calm = FakeLLM(replies=[{}])
    Run.new(PlayerData.from_profile(SAMPLE_PROFILE), Narrator(calm), random.Random(1), interview={"days": "work"})
    assert "GENTLE" not in calm.calls[0]["system"]

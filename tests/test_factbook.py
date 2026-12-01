"""Phase 8: the fact book. The player's real data, put into the world by code."""

import random
from datetime import datetime

from conftest import SAMPLE_PROFILE, FakeLLM

from llm.narrator import Narrator
from player.data import Game, PlayerData, Site, Track, Watched
from story import factbook
from story.run import Run, migrate

NOW = datetime(2026, 11, 10, 20, 32)


def rich() -> PlayerData:
    return PlayerData(
        busiest_hour=3, night_share=0.32, recent_hours=[1, 2, 3, 14, 2],
        night_searches=["cheat engine online games", "depression symptoms", "https://x.com/"],
        searches=["how to market steam game", "hubuddies.com"],
        games=[Game("Counter-Strike 2", 1027.2, "2026-09-30"), Game("AION 2", 119.7, "2026-11-10")],
        artists_long=["Bárbara Tinoco", "Daft Punk"], artists_short=["Daft Punk", "Caamp", "X"],
        tracks_short=[Track("t", "99 Luftballons", ("Nena",))], playlists=["Algarve 2026"],
        sites=[Site("chessigma.com", 400)], tasks=["Relógio"],
        youtube_watched=[Watched("James Charles OSPIE?, Ariana Grandeyy FAIL TATTOO 📰 PEW NEWS📰", 3),
                         Watched("A calm video about chess", 2)],
        contacts=["Ana Silva", "Pedro Costa", "Rita", "Joao", "Marta", "Luis"],
    )


def build():
    return factbook.build(rich(), {"miss": "No one", "avoid": "Exercise", "days": "Gaming and Coding"}, NOW,
                          machine=("Gabriel", "DESKTOP-1"))


def test_the_fact_book_uses_everything_real():
    facts = {f.kind: f for f in build()}
    assert {"busiest_hour", "night_share", "late_listening", "night_search", "search", "game", "faded_artist",
            "song", "playlist", "site", "video", "task", "contacts", "said_miss", "said_avoid", "said_days",
            "machine"} <= set(facts)
    assert "03:00" in facts["busiest_hour"].line
    assert "1,027" in facts["game"].line or "1,027" in [f for f in build() if f.subject == "Counter-Strike 2"][0].line
    assert "you were here today" in [f for f in build() if f.subject == "AION 2"][0].line
    assert facts["faded_artist"].subject == "Bárbara Tinoco"
    assert facts["machine"].subject == "Gabriel@DESKTOP-1"


def test_sensitive_junk_and_urls_never_reach_the_walls():
    text = " ".join(f.line + f.wall + f.whisper + f.label for f in build())
    assert "depression" not in text and "https://" not in text and "hubuddies" not in text
    assert "OSPIE" not in text  # clickbait shouting is junk
    assert "A calm video about chess" in text


def test_real_people_appear_only_as_names_on_a_door():
    contacts = [f for f in build() if f.kind == "contacts"][0]
    assert "Ana" in contacts.line and "carved into the door frame" in contacts.line


def test_the_maze_is_haunted_without_repeating_itself():
    h = factbook.haunt(build(), random.Random(1))
    anchors = [r["anchor"]["subject"] for r in h["rooms"] if r["anchor"]]
    secrets = [s["subject"] for s in h["secrets"]]
    chars = [f["subject"] for fs in h["characters"].values() for f in fs]
    everything = anchors + secrets + chars
    assert len(everything) == len(set(everything))  # every room, secret and character gets its own fact
    assert h["rooms"][9]["anchor"]["kind"] in ("said_miss", "said_avoid", "machine")
    assert all(len(r["writings"]) >= 2 and r["labels"] for r in h["rooms"] if r["anchor"])
    assert len(h["whispers"]) >= 10


def test_the_welcome_knows_the_time():
    line = factbook.welcome(rich(), build(), NOW)
    assert line.startswith("Tuesday, 20:32.")


def test_rooms_name_their_fact_even_when_the_ai_is_vague():
    llm = FakeLLM(replies=[{"rooms": [{"title": "The Central Hall", "description": "Scribbles of code.",
                                       "mood": "sad"}] * 10}])
    run = Run.new(PlayerData.from_profile(SAMPLE_PROFILE), Narrator(llm), random.Random(2),
                  interview={"miss": "No one"})
    pub = run.public()
    for room, h in zip(pub["rooms"], run.haunting["rooms"], strict=True):
        if h["anchor"]:
            assert h["anchor"]["subject"].lower() in room["description"].lower()
            assert room["writings"] and room["theme"] == h["theme"]
    titles = [r["title"] for r in pub["rooms"]]
    assert titles.count("The Central Hall") == 1  # repeats get their fact's own title
    assert pub["whispers"] and pub["welcome"]
    assert "BUILT AROUND THIS REAL FACT" in llm.calls[0]["user"]


def test_characters_are_given_their_own_facts():
    run = Run.new(PlayerData.from_profile(SAMPLE_PROFILE), Narrator(FakeLLM(replies=[{}])), random.Random(2),
                  interview={"miss": "No one", "avoid": "Exercise"})
    _, user = run._talk_prompt("shadow", run.character_info("shadow"), run.characters["shadow"], 3, "hi")
    for fact in run.haunting["characters"]["shadow"]:
        assert fact["line"] in user


def test_v4_saves_migrate():
    assert migrate({"version": 4})["haunting"] == {}

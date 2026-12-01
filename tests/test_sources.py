"""Local data sources (browser history, Steam/Epic, portrait) and what the story makes of them.

Everything runs on fixture files in tmp_path: never the real machine's data.
"""

import io
import json
import random
import sqlite3
from datetime import UTC, date, datetime, timedelta

import pytest

from oauth.sync import refresh_local, sync_profile
from player.data import PlayerData
from sources import browser, portrait, steam
from story.insights import find_insights
from story.puzzles import candidate_puzzles, choose_puzzles

NOW = datetime(2026, 3, 10, 12, tzinfo=UTC)
LOCAL = NOW.astimezone().tzinfo


def at(hour: int, days_ago: int = 1, minute: int = 0) -> datetime:
    """A local time `days_ago` days before NOW, at the given local hour."""
    day = (NOW - timedelta(days=days_ago)).astimezone().date()
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=LOCAL)


# Visits as (url, title, local time). Two of the six are at night (00:00-05:00).
VISITS = [
    ("https://www.github.com/me/repo?tab=1", "repo", at(14)),
    ("https://github.com/other", "other", at(15)),
    ("https://www.youtube.com/watch?v=abc&t=10", "(2) Lofi Beats - YouTube", at(2)),
    ("https://www.youtube.com/watch?v=abc", "Lofi Beats - YouTube", at(3, days_ago=2)),
    ("https://www.google.com/search?q=how+to+bake+bread&oq=x", "how to bake bread - Google", at(1, days_ago=3)),
    ("https://www.pornhub.com/view?x=1", "something", at(16)),
]
SENSITIVE_VISITS = [
    ("https://www.google.com/search?q=depression+symptoms", "", at(10)),
    ("https://www.bing.com/search?q=call+me+on+912+345+678", "", at(10)),
    ("https://duckduckgo.com/?q=ada%40example.com", "", at(10)),
    ("https://www.google.com/search?q=best+bank+loan", "", at(10)),
    ("https://www.youtube.com/watch?v=zz", "Bible study live - YouTube", at(10)),
    ("https://www.millenniumbcp.pt/login?user=ada", "Login", at(11)),
]


def chromium_db(path, visits):
    epoch = datetime(1601, 1, 1, tzinfo=UTC)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT)")
    conn.execute("CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER)")
    for i, (url, title, when) in enumerate(visits, 1):
        conn.execute("INSERT INTO urls VALUES (?, ?, ?)", (i, url, title))
        conn.execute("INSERT INTO visits (url, visit_time) VALUES (?, ?)",
                     (i, int((when - epoch).total_seconds() * 1_000_000)))
    conn.commit()
    conn.close()
    return path


def firefox_db(path, visits):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE moz_places (id INTEGER PRIMARY KEY, url TEXT, title TEXT)")
    conn.execute("CREATE TABLE moz_historyvisits (id INTEGER PRIMARY KEY, place_id INTEGER, visit_date INTEGER)")
    for i, (url, title, when) in enumerate(visits, 1):
        conn.execute("INSERT INTO moz_places VALUES (?, ?, ?)", (i, url, title))
        conn.execute("INSERT INTO moz_historyvisits (place_id, visit_date) VALUES (?, ?)",
                     (i, int(when.timestamp() * 1_000_000)))
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def history(tmp_path, monkeypatch):
    """Chromium gets the normal visits, Firefox the sensitive ones plus a very old one."""
    chrome = chromium_db(tmp_path / "History", VISITS)
    old = ("https://ancient.example.org/", "old", NOW - timedelta(days=45))
    fox = firefox_db(tmp_path / "places.sqlite", SENSITIVE_VISITS + [old])
    monkeypatch.setattr(browser, "find_databases", lambda: [("chromium", chrome), ("firefox", fox)])
    return browser.collect(NOW)


def test_browser_summary_shape(history):
    sites = {s["domain"]: s["visits"] for s in history["top_sites"]}
    assert sites["github.com"] == 2  # "www." stripped and merged
    assert sites["youtube.com"] == 3  # the filtered Bible video still counts as a youtube.com visit
    assert "ancient.example.org" not in sites  # older than 30 days
    assert history["youtube_watched"] == [{"title": "Lofi Beats", "count": 2}]
    assert history["searches"] == ["how to bake bread"]
    assert history["total_visits"] == len(VISITS) + len(SENSITIVE_VISITS)


def test_browser_drops_sensitive_things(history):
    text = json.dumps(history).lower()
    for word in ("pornhub", "depression", "912", "example.com", "bank", "bible", "millenniumbcp"):
        assert word not in text


def test_browser_never_stores_full_urls(history):
    text = json.dumps(history)
    assert "://" not in text and "?" not in text and "/watch" not in text


def test_night_share_math():
    visits = [("https://a.com/", "", at(h)) for h in (0, 1, 4, 5, 12, 23, 13, 14)]
    summary = browser.summarize(visits, NOW)
    assert summary["night_share"] == 3 / 8  # hours 0, 1 and 4; 05:00 and 23:00 don't count
    assert summary["total_visits"] == 8


def test_busiest_hour_and_rewatch_gap():
    visits = [("https://www.youtube.com/watch?v=x", "Song - YouTube", at(20, minute=m)) for m in (0, 2, 30)]
    summary = browser.summarize(visits, NOW)
    assert summary["busiest_hour"] == 20
    assert summary["youtube_watched"] == [{"title": "Song", "count": 2}]  # reload 2 min later counts once


def test_is_sensitive_avoids_obvious_false_alarms():
    assert not browser.is_sensitive("std::vector push_back")
    assert not browser.is_sensitive("Essex weather")
    assert not browser.is_sensitive("python release 2024-10-07")
    assert browser.is_sensitive("STD testing near me")
    assert browser.is_sensitive("contact me at +351 912 345 678")


def test_browser_survives_a_broken_database(tmp_path, monkeypatch):
    bad = tmp_path / "History"
    bad.write_text("not a database")
    monkeypatch.setattr(browser, "find_databases", lambda: [("chromium", bad)])
    assert browser.collect(NOW) == {}


# ------------------------------------------------------------------------------- Steam
LOCALCONFIG = """
"UserLocalConfigStore"
{
    // a comment
    "Software"
    {
        "valve"
        {
            "Steam"
            {
                "apps"
                {
                    "10" { "LastPlayed" "1772000000" "Playtime" "6000" }
                    "20" { "Playtime" "90" }
                    "30" { "Playtime" "30" "LastPlayed" "0" }
                    "228980" { "Playtime" "999999" }
                }
            }
        }
    }
}
"""


def steam_tree(tmp_path):
    root = tmp_path / "Steam"
    lib2 = tmp_path / "Library2"
    (root / "steamapps").mkdir(parents=True)
    (lib2 / "steamapps").mkdir(parents=True)
    escaped = str(lib2).replace("\\", "\\\\")
    (root / "steamapps" / "libraryfolders.vdf").write_text(
        f'"libraryfolders"\n{{\n "0" {{ "path" "{str(root).replace(chr(92), chr(92) * 2)}" }}\n'
        f' "1" {{ "path" "{escaped}" "apps" {{ "20" "1" }} }}\n}}\n', encoding="utf-8")

    def manifest(lib, appid, name):
        (lib / "steamapps" / f"appmanifest_{appid}.acf").write_text(
            f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{name}"\n}}\n', encoding="utf-8")

    manifest(root, 10, "Deep Rock Galactic")
    manifest(lib2, 20, "Portal 2")
    manifest(lib2, 30, "Celeste")
    manifest(root, 40, "Hades")
    manifest(root, 228980, "Steamworks Common Redistributables")
    cfg = root / "userdata" / "12345" / "config"
    cfg.mkdir(parents=True)
    (cfg / "localconfig.vdf").write_text(LOCALCONFIG, encoding="utf-8")
    return root


def test_vdf_parser_is_tolerant():
    data = steam.parse_vdf('"a" { "b" "1" "c" { "d" "x\\"y" } [$WIN32] } "broken" { "e" "2"')
    assert data["a"]["b"] == "1"
    assert data["a"]["c"]["d"] == 'x"y'
    assert data["broken"]["e"] == "2"
    assert steam.vdf_get(data, "A", "C", "D") == 'x"y'
    assert steam.parse_vdf("") == {} and steam.parse_vdf("}}}{") == {}


def test_steam_library(tmp_path, monkeypatch):
    root = steam_tree(tmp_path)
    epic = tmp_path / "Manifests"
    epic.mkdir()
    (epic / "a.item").write_text(json.dumps({"DisplayName": "Alan Wake 2"}), encoding="utf-8")
    (epic / "b.item").write_text("{broken json", encoding="utf-8")
    monkeypatch.setattr(steam, "find_steam", lambda: root)
    monkeypatch.setattr(steam, "EPIC_MANIFESTS", epic)

    result = steam.collect(NOW)
    games = result["games"]
    assert [g["name"] for g in games] == ["Deep Rock Galactic", "Portal 2", "Celeste", "Hades"]
    assert games[0]["hours"] == 100.0 and games[1]["hours"] == 1.5
    assert games[0]["last_played"].startswith("2026-")
    assert games[2]["last_played"] == "" and games[3]["hours"] == 0
    assert result["epic_installed"] == ["Alan Wake 2"]


def test_no_steam_no_epic(tmp_path, monkeypatch):
    monkeypatch.setattr(steam, "find_steam", lambda: None)
    monkeypatch.setattr(steam, "EPIC_MANIFESTS", tmp_path / "nope")
    assert steam.collect(NOW) == {}


# ------------------------------------------------------------------------------- sync
class FakeSource:
    def __init__(self, on, data=None, boom=False):
        self.on, self.data, self.boom = on, data or {}, boom

    def enabled(self):
        return self.on

    def collect(self):
        if self.boom:
            raise RuntimeError("disk on fire")
        return dict(self.data)


def test_disabled_source_removes_its_section():
    profile = {"browser": {"top_sites": [1]}, "games": {"games": [1]}}
    changed = refresh_local(profile, [("browser", FakeSource(False)),
                                      ("games", FakeSource(True, {"games": [2]}))])
    assert changed and "browser" not in profile and profile["games"] == {"games": [2]}


def test_failing_source_keeps_old_data():
    profile = {"games": {"games": [1]}}
    assert not refresh_local(profile, [("games", FakeSource(True, boom=True))])
    assert profile == {"games": {"games": [1]}}


def test_sync_profile_refreshes_local_sources(tmp_path, monkeypatch):
    import oauth.sync

    path = tmp_path / "p.json"
    path.write_text(json.dumps({"browser": {"old": True}}), encoding="utf-8")
    monkeypatch.setattr(oauth.sync, "LOCAL_SOURCES", [("browser", FakeSource(False)),
                                                       ("games", FakeSource(True, {"games": ["x"]}))])
    profile = sync_profile(say=lambda m: None, confirm=lambda q: False, path=path, providers=[])
    assert profile == {"games": {"games": ["x"]}}
    assert json.loads(path.read_text(encoding="utf-8")) == profile


def test_env_flags(monkeypatch):
    monkeypatch.delenv("BROWSER_HISTORY")
    monkeypatch.delenv("LOCAL_GAMES")
    assert not browser.enabled() and steam.enabled()  # defaults
    monkeypatch.setenv("BROWSER_HISTORY", "Yes")
    monkeypatch.setenv("LOCAL_GAMES", "0")
    assert browser.enabled() and not steam.enabled()


# ------------------------------------------------------------------------------- portrait
class FakeResponse:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        pass


def test_portrait_is_pixelated_and_cached(tmp_path):
    from PIL import Image

    buf = io.BytesIO()
    Image.radial_gradient("L").convert("RGB").save(buf, format="PNG")
    calls = []

    def get(url, timeout):
        calls.append(url)
        return FakeResponse(buf.getvalue())

    out = tmp_path / "portrait.png"
    url = "https://lh3.googleusercontent.com/a/xyz=s96-c"
    assert portrait.update_portrait(url, out, get=get) == out
    assert calls == ["https://lh3.googleusercontent.com/a/xyz=s256-c"]
    with Image.open(out) as img:
        assert img.size == (128, 128)
        assert len(img.convert("RGB").getcolors(1000)) <= 6
    portrait.update_portrait(url, out, get=get)
    assert len(calls) == 1  # same URL: no new download
    assert portrait.update_portrait("", out, get=get) is None


def test_portrait_failure_is_harmless(tmp_path):
    def get(url, timeout):
        raise OSError("offline")

    assert portrait.update_portrait("https://x/y", tmp_path / "p.png", get=get) is None


# ------------------------------------------------------------------------------- story
TODAY = date(2026, 3, 10)
LOCAL_PROFILE = {
    "google": {
        "profile": {"given_name": "Ada", "picture": "https://pic"},
        "calendar_past": [{"summary": "Old dinner", "start": "2026-03-01"},
                          {"summary": "Concert", "start": "2026-03-07T21:00:00Z"}, {"bad": 1}],
    },
    "spotify": {"recent_tracks": ["A - b"] * 6, "recent_hours": [1, 2, 3, 23, 0, 15, 99, "x"]},
    "browser": {
        "top_sites": [{"domain": "github.com", "visits": 120}, {"domain": "youtube.com", "visits": 80},
                      {"domain": None}],
        "youtube_watched": [{"title": "Lofi Beats", "count": 5}, {"title": "Cats", "count": 2},
                            {"title": "Rain", "count": 1}, {"title": "Space", "count": 1}],
        "searches": ["depression symptoms", "how to bake bread"],
        "night_share": 0.3, "busiest_hour": 23, "total_visits": 400,
    },
    "games": {"games": [{"name": "Hades", "hours": 3.0}, {"name": "Deep Rock Galactic", "hours": 120.5},
                        {"name": "Celeste", "hours": 0}],
              "epic_installed": ["Alan Wake 2"]},
}


@pytest.fixture
def local():
    return PlayerData.from_profile(LOCAL_PROFILE)


def test_player_data_parses_local_sources(local):
    assert local.picture_url == "https://pic"
    assert [e.summary for e in local.past_events] == ["Old dinner", "Concert"]
    assert local.recent_hours == [1, 2, 3, 23, 0, 15]
    assert [s.domain for s in local.sites] == ["github.com", "youtube.com"]
    assert local.games[0].name == "Deep Rock Galactic"  # re-sorted by hours
    assert local.night_share == 0.3 and local.busiest_hour == 23 and local.browse_visits == 400
    assert not local.is_empty
    garbage = PlayerData.from_profile({"browser": {"top_sites": "nope", "night_share": "lots"}, "games": []})
    assert garbage.sites == [] and garbage.night_share == 0.0 and garbage.games == []


def test_local_insights(local):
    found = {i.kind: i for i in find_insights(local, TODAY, datetime(2026, 3, 10, 14))}
    assert "30%" in found["night_owl"].text and found["night_owl"].weight == 8
    assert "Lofi Beats" in found["watch_loop"].text and "5 times" in found["watch_loop"].text
    assert found["searches"].subject == "how to bake bread"  # the sensitive one is skipped
    assert "github.com" in found["top_site"].text
    assert "120 hours in Deep Rock Galactic" in found["game_hours"].text
    assert "late_listening" in found
    assert "Concert" in found["past_event"].text and "3 days ago" in found["past_event"].text
    for i in found.values():
        assert "you" in i.text.lower()  # second person, always


def test_quiet_browsing_makes_no_night_owl():
    quiet = PlayerData.from_profile({"browser": {"night_share": 0.5, "total_visits": 10}})
    assert "night_owl" not in {i.kind for i in find_insights(quiet, TODAY, datetime(2026, 3, 10, 14))}


def test_local_puzzles_use_real_answers(local):
    by_kind = {p.kind: p for p in candidate_puzzles(local, random.Random(3), TODAY)}
    site = by_kind["top_site"]
    assert site.options[site.answer] == "github.com"
    assert "youtube.com" not in site.options  # decoys never come from the player's own top sites
    game = by_kind["most_played_game"]
    assert game.options[game.answer] == "Deep Rock Galactic"
    assert {"Hades", "Celeste", "Alan Wake 2"} <= set(game.options)  # own games first
    video = by_kind["watched_video"]
    assert video.options[video.answer] == "Lofi Beats"
    assert set(video.options) == {"Lofi Beats", "Cats", "Rain", "Space"}
    for p in by_kind.values():
        assert len(set(p.options)) == 4


def test_game_puzzle_falls_back_to_popular_games():
    one = PlayerData.from_profile({"games": {"games": [{"name": "Hades", "hours": 9}]}})
    puzzle = next(p for p in candidate_puzzles(one, random.Random(1), TODAY) if p.kind == "most_played_game")
    assert puzzle.options[puzzle.answer] == "Hades"


def test_choose_puzzles_puts_most_personal_last(local):
    puzzles = choose_puzzles(local, random.Random(4), today=TODAY)
    assert [p.kind for p in puzzles] == ["top_site", "most_played_game", "watched_video"]

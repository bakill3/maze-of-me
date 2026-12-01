from conftest import TODAY

from player.data import PlayerData


def test_profile_parsing(data):
    assert data.name == "Ada"
    assert data.contacts == ["Charles", "Mary"]
    assert data.videos == ["How engines think"]
    assert "Babbage TV" in data.channels and "Poetry Hour" in data.channels
    assert [t.label for t in data.tracks] == ["Joy Band - Happy Song", "Blue Band - Sad Song"]


def test_upcoming_only_includes_future_events(data):
    upcoming = data.upcoming_events(TODAY)
    assert [(e.summary, n) for e, n in upcoming] == [("Dentist", 2)]


def test_birthdays(data):
    assert [(b.name, n) for b, n in data.upcoming_birthdays(TODAY)] == [("Charles", 5)]


def test_old_profile_format_still_loads():
    old = {
        "full_name": "Grace Hopper",
        "google": {"youtube_history": [{"title": "COBOL", "channelTitle": "Navy"}]},
        "spotify": {
            "top_tracks": [{"id": "x", "name": "Song", "artists": ["A"]}],
            "top_artist": "A",
            "audio_features": {"x": {"valence": 0.9, "energy": 0.5}},
        },
    }
    data = PlayerData.from_profile(old)
    assert data.name == "Grace"
    assert data.videos == ["COBOL"] and data.channels == ["Navy"]
    assert data.artists == ["A"]
    assert data.track_moods == {"x": "happy"}


def test_empty_profile():
    data = PlayerData.from_profile(None)
    assert data.is_empty and data.name == ""

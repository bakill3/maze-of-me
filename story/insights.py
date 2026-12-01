"""Insights: observations about the player's life, computed from their data.

Raw data is trivia ("you follow MrBeast"). An insight is a pattern that means
something ("you used to live on X, and you've stopped"). The story is built
around the strongest few.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime

from player.data import PlayerData
from sources.browser import is_sensitive

MIN_VISITS_FOR_HABITS = 50  # below this, browsing-time percentages are just noise


@dataclass(frozen=True)
class Insight:
    kind: str
    text: str  # written for the AI, second person, factual
    weight: int  # how emotionally loaded it is (higher = better story material)
    subject: str = ""  # the real name/title involved, if any


def _night(now: datetime) -> bool:
    return now.hour >= 23 or now.hour < 5


def find_insights(d: PlayerData, today: date | None = None, now: datetime | None = None) -> list[Insight]:
    today = today or date.today()
    now = now or datetime.now()
    out: list[Insight] = []

    long = [a.lower() for a in d.artists_long]

    # Music drifting away: an old favourite you no longer play.
    artist = d.faded_artist()
    if artist:
        out.append(Insight("faded_artist", f"For years {artist} was one of your most played artists, "
                           "but lately you've barely played them.", 9, artist))

    # Something new took over.
    if d.artists_short and long:
        for artist in d.artists_short[:3]:
            if artist.lower() not in long:
                out.append(Insight("new_obsession", f"Recently you can't stop playing {artist}, who wasn't part "
                                   "of your life until now.", 7, artist))
                break

    # One song on repeat.
    if d.tracks_short:
        top = d.tracks_short[0]
        out.append(Insight("song_of_now", f'The song that follows you most this month is "{top.label}".', 6,
                           top.label))
    loops = Counter(d.recent_tracks).most_common(1)
    if loops and loops[0][1] >= 3:
        song, n = loops[0]
        out.append(Insight("on_repeat", f'In your last listening sessions you played "{song}" {n} times.', 8, song))

    for b, days in d.upcoming_birthdays(today, within_days=14)[:1]:
        when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
        out.append(Insight("birthday", f"{b.name}'s birthday is {when}.", 8, b.name))

    for ev, days in d.upcoming_events(today, within_days=14)[:2]:
        when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
        out.append(Insight("event", f'"{ev.summary}" is on your calendar {when}.', 6, ev.summary))

    for task in d.tasks[:2]:
        out.append(Insight("unfinished", f'"{task}" is still on your to-do list, unfinished.', 7, task))

    if d.playlists:
        out.append(Insight("playlist", f'You made a playlist called "{d.playlists[0]}".', 4, d.playlists[0]))

    if d.channels:
        out.append(Insight("watching", f"You spend time watching {d.channels[0]}.", 3, d.channels[0]))

    if d.videos:
        out.append(Insight("liked_video", f'You liked a video called "{d.videos[0]}".', 3, d.videos[0]))

    if len(d.contacts) >= 10:
        out.append(Insight("contacts", f"There are {len(d.contacts)} names in your contacts. "
                           "Most of them you haven't spoken to in a long time.", 5))

    if d.genres:
        out.append(Insight("genres", f"Your music lives in {', '.join(d.genres[:3])}.", 2))

    # --- Browser history (opt-in) ---
    if d.browse_visits >= MIN_VISITS_FOR_HABITS and d.night_share >= 0.15:
        out.append(Insight("night_owl", "A lot of your browsing happens after midnight: about "
                           f"{round(d.night_share * 100)}% of it this past month.", 8))

    video = max(d.youtube_watched, key=lambda w: w.count, default=None)
    if video and video.count >= 3:
        out.append(Insight("watch_loop", f'You watched "{video.title}" {video.count} times this past month.', 8,
                           video.title))

    search = next((q for q in d.searches if 3 <= len(q) <= 60 and not is_sensitive(q)), "")
    if search:
        out.append(Insight("searches", f"Not long ago you searched for '{search}'.", 7, search))

    if d.sites:
        site = d.sites[0]
        out.append(Insight("top_site", f"The site you open most is {site.domain}: {site.visits} visits "
                           "this past month.", 4, site.domain))

    # --- Games ---
    if d.games and d.games[0].hours >= 1:
        game = d.games[0]
        hours = f"{game.hours:.0f}" if game.hours >= 10 else f"{game.hours:g}"
        out.append(Insight("game_hours", f"You've spent {hours} hours in {game.name}.", 7, game.name))

    # --- When you listen ---
    if len(d.recent_hours) >= 5:
        late = sum(1 for h in d.recent_hours if h < 5)
        if late * 2 > len(d.recent_hours):
            out.append(Insight("late_listening", "Most of the songs you played recently, you played after "
                               "midnight.", 6))

    if d.past_events:
        ev = d.past_events[-1]
        days = (today - ev.day).days
        when = "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"
        out.append(Insight("past_event", f'"{ev.summary}" was on your calendar {when}.', 5, ev.summary))

    if _night(now):
        out.append(Insight("night", "It's the middle of the night, and you're here instead of asleep.", 6))

    return sorted(out, key=lambda i: -i.weight)

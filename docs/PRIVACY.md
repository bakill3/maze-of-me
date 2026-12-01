# Privacy

Maze of Me is built from your personal data, so this page lists exactly what it reads, where that goes, and how to remove it.

## The short version

- Everything stays on your computer. The AI (Ollama) and the voices (Kokoro) run locally.
- There's no telemetry, no analytics and no account with us.
- You see what the game will know before the first journey, and you can switch any source off.
- **Forget everything** deletes it all with one button.

## What is read

| Source | What | How it's stored |
|---|---|---|
| The door's three questions | Your answers | `user_profile.json` |
| Google (login) | First name, profile photo (turned into a small pixel-art portrait), calendar (30 days back and forward), liked YouTube videos and subscriptions, contact names and birthdays, open tasks. Gmail subjects only if you turn on `GOOGLE_ENABLE_GMAIL`. | `user_profile.json`, `portrait.png` |
| Spotify (login) | Top songs and artists (recent and all-time), genres, playlist names, liked and recently played songs, the hours you listen | `user_profile.json` |
| Browser history (off unless `BROWSER_HISTORY=true`) | Most-visited **domains** (never full URLs), YouTube watch history, recent searches and which were made after midnight, when you browse. Sensitive topics are filtered out before anything is stored. | `user_profile.json` |
| Steam (on by default, `LOCAL_GAMES`) | Hours per game, last played | `user_profile.json` |
| Your computer | Your user name and computer name, shown on the in-game "desktop" | inside your saved journey (`run_save.json`) |

**Filtered out everywhere**: health, grief, money, religion, sexuality, legal matters, adult content, email addresses and phone numbers. The word list is in `sources/browser.py`.

## Network use

Only these, and only when you or a setting you chose start them:

- logging in to Google and Spotify, and refreshing that data once a day
- with music on and ffmpeg installed, searching YouTube for your song titles ("artist - song") to fetch the audio
- on the setup screen, when you press its buttons: Ollama downloading its model, and the game downloading the voice model

## Files on disk

| File | What |
|---|---|
| `user_profile.json` | What the game knows |
| `portrait.png` | Your pixel portrait |
| `.tokens/` | Google and Spotify logins |
| `run_save.json` | Your current journey |
| `journal.json` | Finished journeys |
| `settings.json` | Brain settings (model, Story mode, sources) |
| `audio_cache/` | Fetched songs and rendered voice lines |
| `mazeofme.log` | Events, timings and error types only: never names, data or AI text (unless you set `MAZE_DEBUG_LOGS=true`) |

All of these are git-ignored. Memory cards are saved to `Pictures/Maze of Me` only when you press the button, and leave out personal details unless you tick "Include personal details".

## Removing everything

**Settings → AI and data → Your data → Forget everything.** It deletes everything in the table above, then shows links to remove the game's access in your Google and Spotify accounts.

## Demo mode

`MAZE_DEMO=1` reads nothing about you at all. You play as a fictional persona (`demo/persona.json`) on a separate port, with its own save folder.

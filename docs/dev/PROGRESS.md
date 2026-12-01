# Progress

*Read with [PLAN.md](PLAN.md) and [AUDIT.md](AUDIT.md). Updated after every step.*

Ground rules for this run: no commits or pushes; a backup in `../maze-of-me-backups/<phase>` before each phase (excluding `.godot/`, voice models and downloaded art); stop only for the Phase 3 art choice, or anything that touches your data, accounts or money, or needs a manual download.

## Status

| Phase | State | Backup |
|---|---|---|
| Hotfix | ✅ Done | `../maze-of-me-backups/hotfix` |
| 1. Foundations | ✅ Done | `../maze-of-me-backups/phase1-foundations` |
| 2. Menus and UI | ✅ Done | `../maze-of-me-backups/phase2-menus-ui` |
| 3. Graphics and atmosphere | ✅ Done | `../maze-of-me-backups/phase3-graphics` |
| 4. Objectives and gameplay | ✅ Done | `../maze-of-me-backups/phase4-gameplay` |
| 5. Characters and AI writing | ✅ Done | `../maze-of-me-backups/phase5-characters` |
| 6. Sound and music | ✅ Done | `../maze-of-me-backups/phase6-sound` |
| 7. Ending, polish and release | ✅ Done (Windows build prepared, needs two downloads to produce) | `../maze-of-me-backups/phase7-release` |

## ⚠️ Incident during the hotfix (resolved)

A new privacy test called the brain's "new journey" code, which saves door-question answers into the profile. The test didn't redirect that save, so it **overwrote the real `user_profile.json` with fake test data** for about 15 minutes. One autotest ran on the fake data in that window.

- **Restored** from `../maze-of-me-backups/hotfix/user_profile.json` (taken 17:49, just before the hotfix), and verified to contain no test values. Logins (`.tokens/`) were never touched.
- **Prevented**: every test now runs with all real-data paths (profile, run save, logins, log, portrait, audio cache) pointed at a temp folder (`tests/conftest.py: isolate_real_files`). A session-wide check also fails the run if any real file changes (`real_files_untouched`).
- The journey created during the incident (`run_save.json`) was deleted.

## Hotfix: done

**What changed**
- **B1 door bug fixed** (`world.gd`): doors ignore triggers for 0.4 s after you enter a room. Root cause: mirror-image door positions plus one stale physics frame.
- **Walking test** (permanent): `godot/tests/walk_test.gd` walks every door by holding keys, headless. `tests/test_godot_walk.py` runs it from `uv run pytest`, finding Godot via `GODOT_BIN`, PATH, or Desktop/Downloads, and skips if none is found. Verified it **fails without the fix** and passes with it.
- **Privacy logging** (`utils/logs.py`): logs hold events, timings and error *types* only; noisy libraries are quieted (Google's library was logging the login URL with its one-time code); `MAZE_DEBUG_LOGS=true` gives full detail and stays off by default. The old `mazeofme.log` was deleted (also from the hotfix backup). Tests: `tests/test_privacy_logs.py`.
- **Legacy text game removed**: `game/`, `maze/`, `ui/`, `cli.py`, `player/hooks.py`, their tests, the unused narrator, prompt and fallback code, `colorama`, `MAZE_SIZE`/`SAVE_PATH`. About 1,300 lines gone.
- **Robustness**: starting a world removes any previous one; menu buttons fire once; the autotest window doesn't take keyboard focus.
- **README**: new tagline and overview, no `cli.py`, logging and walking-test notes.

**Decisions (for review)**
- D-H1: door grace period of 400 ms. Long enough for a slow first physics frame, too short to notice.
- D-H2: `godot/assets/dungeon/` and art zips are git-ignored. The art is downloaded, not committed; the README tells you how to install it.
- D-H3: the brain port can be overridden with `MAZE_PORT` (the walking test uses a dead port, so it can never touch a real journey).
- D-H4: voice status text (shown in-game) keeps the error reason; only the *log* strips it.

**Verification**: 91 tests pass (including the walking test), ruff is clean, the autotest completes, screenshots were reviewed, and a log scan after a real AI session found 0 personal values and 0 login codes.

**Known issues carried into Phase 1**: B2–B5 (waits and the room-entry race), plus `mazeme_save.json` (the old text game's save) still sits in your project folder. It's your data, so I haven't deleted it; it's git-ignored and unused.

## Phase 1 (Foundations): done

**Measured result** (same script as the audit, real model, real data):

| Moment | Before | After |
|---|---|---|
| Reply right after a journey starts | 27.5 s | 0.84 s |
| Reply, system idle | 3.0 s | 1.3 s |
| Ending | 59 s | 4.1 s without the early draft, instant with it |
| In game: first streamed sentence on screen (including its voice) | n/a | 3.0 s |

**What changed**
- **Priority** (`llm/client.py: PRIORITY`): everything the player waits on runs in the foreground. Voice pre-rendering and the ending draft wait for idle moments; the draft *streams* and aborts mid-way if the player needs the AI.
- **Voice engine** limited to a quarter of CPU cores (`VOICE_THREADS`; it used every core and starved the AI's sampling).
- **Streaming conversations**: `/talk/start` + `/talk/poll`. A reader thread turns the AI's text into clean, de-duplicated sentences; a voice thread speaks them in order. Godot types each sentence over its own voice clip (`ui.dialogue_append`, `sfx.queue_voice`). A "how do I move on" question gets its plain answer as the first sentence, instantly.
- **Tone without AI** (`story/run.py: classify_tone`) so trust works while text streams.
- **Never frozen**: dialogues open at once and the greeting's voice joins when ready.
- **Ending drafted early**: once the third lock opens, the brain writes the ending in the background; at the heart only the "what you left behind" line is added.
- **One guarded room entry** (`world._enter_room` queues requests made mid-transition), fixing B5.
- **Recovery**: in-game "AI isn't ready" / "brain didn't wake up" screens with the exact fix and a "Play without the AI" option; Godot restarts the brain if it dies and retries the request.
- **Explicit flow state** (`main.gd: Flow`): TITLE → PROBLEM → QUESTIONS → GENERATING → INTRO → PLAYING → ENDING.
- **Saves**: run save v3 with v2 migration; unreadable or older saves are moved to `run_save.archived-<time>.json` (never deleted) and the title screen says so. New `settings.json` (brain settings) and `journal.json` (finished journeys), both sandboxed in tests and git-ignored.
- **Autotest** now sends a real message and screenshots the streamed reply.

**Decisions (for review)**
- D-1.1: streaming uses polling (every 120 ms) instead of an open HTTP stream. Godot's HTTPRequest can't read partial responses, and polling is simpler and robust.
- D-1.2: a sentence's text appears when its voice is ready, so words and speech stay in sync (about 1 s later than text-only).
- D-1.3: tone comes from word lists in code, not a second AI call. It's instant and predictable, and the AI's JSON tone label is still used on the non-streaming path.
- D-1.4: the background ending draft retries up to 6 times when interrupted, then gives up (the finish falls back to a normal call, now ~4 s).
- D-1.5: brain settings live in `settings.json` (model, Story mode); player-facing settings (volume, text speed, graphics) will live in Godot's `user://settings.cfg` (Phase 2).

**Verification**: 103 tests pass (the walking test included), ruff is clean, the autotest completes (10 screenshots reviewed, including the streamed reply), and the latency script results are above.

**Known issues**: the first streamed sentence (3 s) includes rendering its voice. Pre-voicing each character's common guidance lines could bring this near 1 s (planned for Phase 6 voice polish). There's no warning yet when another program hogs the GPU.

## Phase 2 (Menus and UI): done

**What changed**
- **Visual language** (`godot/scripts/style.gd`): three OFL fonts. Cormorant Garamond is "the maze's voice" (titles, act cards, captions, names), Nunito is the interface, and Caveat is the handwritten objective. One night-and-candle palette with a colorblind-safe variant, and one theme for buttons, tabs, toggles, sliders, inputs and panels, with clear amber focus rings for keyboard and controller.
- **Title**: a maze that draws itself outward from the centre, lit by a lantern glow that drifts and flickers, with two fog layers. The menu: Continue / New journey / Journal / Settings / Credits / Leave. The status line greets you by name.
- **Settings** (Sound, Text, Display, Controls, AI and data): master/music/voice/SFX volumes (real audio buses), spoken lines on/off, text size, typing speed, room captions, colorblind colours, fullscreen, window size, graphics quality (Low: no fog, fewer particles; High: more), shake and flash toggles, key rebinding, the AI model, Story mode, and a link to "Your data". Saved in `user://settings.cfg` (Prefs), separate from journeys.
- **"What the maze knows"**: every source with what it reads in plain words, connected or not, and a switch; shown automatically before the first journey. **Forget everything** (with a confirmation dialog) deletes the profile, logins, portrait, journeys, journal, settings and music cache, then offers links to remove the game's access in your Google and Spotify accounts.
- **HUD**: a drawn lantern whose flame shrinks and reddens with your light (it *is* your health); a handwritten objective that fades after 7 s and returns when it changes or on pause; an inked parchment minimap.
- **Dialogue**: serif name, the light behind the portrait warms (amber) or cools (blue) with trust, and the box fits the screen.
- **Journal** (portrait cover, every finished journey, ending count) and **Credits** (read live from CREDITS.md).
- **Controller**: d-pad, left stick, A (interact), B/Start (back), plus focus navigation in every menu.
- **Characters can't be real people**: no names starting like yours ("Gabe" happened) and no names from your contacts.
- **CREDITS.md** started; every asset is listed with source and license.
- **Tests**: the walking test re-imports the Godot project first (new named scripts were invisible to it otherwise); the autotest screenshots Settings, data, Journal and Credits; Godot "ERROR:" lines now count as failures (that caught the title maze bug).

**Decisions (for review)**
- D-2.1: fonts Cormorant Garamond / Nunito / Caveat, all OFL, downloaded from the official Google Fonts repository.
- D-2.2: rebinding changes an action's main key; arrows, Space, Esc and controller always keep working, so you can't lock yourself out.
- D-2.3: Story mode means the Shadow passes through you (your light steadies) instead of dragging you back. The lantern still matters for atmosphere.
- D-2.4: the data screen is shown once before the first journey (`consent_seen` in the brain's settings), then from Settings → AI and data.
- D-2.5: "Forget everything" also deletes `settings.json`, but not Godot's own `user://settings.cfg` (volumes and display: not personal data).
- D-2.6: `main_music.mp3` is listed in CREDITS.md as "license to confirm". It was already in the repo and I can't verify where it came from. **Please confirm its source.**

**Verification**: 107 tests (walking test included), ruff clean, autotest with the strict error check, 14 screenshots reviewed (title, settings, data, journal, credits, every game moment).

**Known issues**: rebinding and controller play aren't covered by automated tests (no device here); fullscreen and resolution changes aren't screenshot-tested; the six-button title menu (with a saved journey) was fixed by measurement and gets a screenshot in Phase 3.

## Phase 3 (Graphics and atmosphere): done

**Direction chosen by you: C, "light and silhouette", plus glowing life objects.** The mockups are in `../maze-of-me-backups/art-direction/`.

**What changed**
- **Art style C is the default** (`painters/abstract_painter.gd`). There are no tiles: a quiet floor-plan floor, dark walls with glowing rims, monoliths that catch the lantern and throw long shadows, floating shards, and characters as black silhouettes outlined in their colour. Their dialogue portraits are silhouettes too, while the Shadow still wears your photo. Settings → Display → "Art style" switches to the other two styles from the next room on.
- **Glowing life objects** (`painters/glow_objects.gd`): each room gets a theme from its own title and description (`story/run.py: room_theme`, keyword lists, no AI call). Themes: cinema (a flickering screen and seats), records (a record player and spinning vinyls), calendar (drifting pages, some with a date circled in red), arcade (cabinets), library (shelves), bedroom (a bed and a star), mirror (frames), and hall (standing lamps). Objects are line art drawn in light, and they brighten as you walk past.
- **Locked doors** are glowing gates. Memories are light shards, and the heart is a glowing heart.
- **Real shadows**: the lantern casts them (Medium+), candles too (High). Monoliths are solid now, and you walk around them.
- **The Shadow** (`shadow_stalker.gd`) is a moving body: a smoke shader (wavering shape, ragged edges crawling upward, flicker, glowing rim), dark smoke particles, and an aura that subtracts light. It slides along walls and monoliths and sidesteps when blocked, instead of passing through them (fixes B6). It starts one step inside a doorway and can't catch you while fading away.
- **Post-processing** (Medium and High, one shader pass): colour grading per mood (warm for happy, cold and desaturated for sad, hot and contrasty for angry), film grain, chromatic aberration as the Shadow gets close, and the vignette. Low keeps only the cheap vignette.
- **Mood weather**: rain in sad rooms, embers in angry ones, fireflies in happy ones, rising sparks in the heart. Particle counts follow the quality setting.
- **Camera**: it breathes slowly, and leans in and zooms a little while someone talks to you. Both are part of the "Screen shake" setting, for motion-sensitive players.
- **Transitions**: rooms dissolve in blocks, as if the maze rearranges itself. Act cards have the title rising into place, a line of light opening, and then the subtitle.
- **Fixes found on the way**: candle flames were all stuck to the top wall (their float animation started before they were placed). The "carrying" line overlapped a two-line objective. Long settings tabs spilled over the buttons and now scroll. The six-button title menu was checked on screen and fits.
- **Autotest** now also photographs the Display settings tab.

**Decisions (for review)**
- D-3.1: room themes come from keyword lists over the room's title and description, not an extra AI request. This is instant, predictable and offline, and an unmatched room becomes a "hall" with lamps.
- D-3.2: monoliths never stand on the cross of paths between the four doors. The walking test caught one blocking the north door, so this is now a rule in the painter.
- D-3.3: chromatic aberration, grain and grading only exist on Medium and High. Low skips the screen read entirely.
- D-3.4: camera breathing and the dialogue zoom are switched off with "Screen shake", rather than adding another setting.
- D-3.5: the dungeon and interior styles stay as options. They cost nothing to keep and make good fallbacks.
- D-3.6: no new downloaded assets. Everything new is drawn in code or shaders, so CREDITS.md is unchanged.

**Verification**: 108 tests (walking test included), ruff clean, autotest with the strict error check, and 15 screenshots reviewed. These include the Shadow up close (smoke and colour fringing visible), the dialogue zoom with a silhouette portrait, the heart, and every menu.

**Known issues**: graphics quality changes apply to the next journey or world load, not instantly mid-room. Low quality isn't screenshot-tested (the autotest uses your Medium setting). The theme keyword lists are English only.

## Phase 4 (Objectives and gameplay): done

**What changed**
- **New locks** (`story/puzzles.py`), all built from your real data and never from the AI:
  - "the artist you stopped playing": with you for years, gone from this month
  - "put this month's songs in order": an **ordering lock**
  - "put these days of yours in order": your calendar, an **ordering lock**
  - "in which month was X born"
  - "which of these did you search after midnight": hidden among your daytime searches. The browser source now keeps night searches separately, still filtered.
  - Riddles remain as the fallback.
  - A journey takes its three locks from different parts of your life (music, days, browsing, video, games) before repeating one.
- **Ordering UI**: choose options in order; each shows its place; choose one again to take it back.
- **Lantern-only writing**: words on the hall floor that only your lantern reveals (candles don't, by light mask). In halls it rules out one wrong answer to the lock. In secret rooms it says "Three cold flames. Wake them with your light."
- **Secrets**: each act hides a side memory behind three cold flames. Bring your lantern to each one; waking a flame costs a little light, and it becomes a candle. When all three burn, a blue memory shard appears. Secrets are smaller true facts about you, or gentle generic ones when data is thin, and they reach the ending.
- **The Shadow thinks**: wander → stalk (follows at a distance, circling) → hunt (fast, direct) → flee (from candles, or once your light is back above 40). Each step is announced: a whisper, a "hunting you" warning with a small shake, a heartbeat, and a cold blue shift of the whole picture that grows with the danger. It only catches you while it isn't fleeing. Story mode still means it can't take you.
- **Kindness and cruelty change the maze**:
  - When the characters' total trust reaches 3 or more, rooms get warmer and lighter and gain an extra candle.
  - At -3 or less, rooms are colder and darker and candles refill you more slowly.
  - A character who trusts you at 2+ sends their light along: a wisp in their colour follows you and slows your lantern's drain by 25% each.
  - Characters are told when they're cold (short answers, no help with the lock, but still plain directions) or fond of you.
- **Six named endings**: Everything Remembered, The Shadow Keeps the Key, A Stranger Who Knows Your Name, Lighter Than Before, The Door Opens Outward, The Long Way Home. They depend on secrets, truths known, warmth, cruelty and what you leave behind. The ending screen names yours, and the Journal shows "Endings found: n of 6" (unfound ones read "? ? ?") plus secrets per journey.
- **Memory between journeys**: the journal entry now keeps the ending, your dominant tone and the warmth. The next journey gets "last time you..." as a story fact and in every character's prompt, so they may notice if you've changed. It's also in the ending.
- **Save version 4** with migration from v3 (older journeys simply have no secrets). Old puzzles load as single-choice.
- **Fixes on the way**:
  - Unlock flashes got their own overlay (the new block-dissolve made them blocky).
  - Dialogue portraits are silhouettes in the light style.
  - "carrying" now sits under a two-line objective.
  - Grief and appointment words (funeral, cemetery, dentist...) join the sensitive filter, so they never become locks.

**Decisions (for review)**
- D-4.1: the hall's lantern writing rules out one wrong option rather than giving a letter. "It begins with G" gave the answer away when only one option started with G.
- D-4.2: secrets sit in act 1's and act 3's memory rooms and act 2's character room: never in a hall, and never on the path between doors.
- D-4.3: warm and cold rooms change lighting, candles and refill speed, but never the layout, so a door is never blocked. The walking test now runs four variants: plain, kind, cruel, and Story mode with the lantern low and the Shadow out.
- D-4.4: the companion bonus stacks to at most 60% slower drain, so the lantern still matters.
- D-4.5: "rooms that rearrange when dark" and "mirrors that redirect light" from the plan are not built. Both risk blocking doors, and the cold flames and lantern writing give light a gameplay role already. Candidates for later.
- D-4.6: the autotest now plays a fresh journey to show the new features. Your current journey save is copied aside before and restored byte-for-byte after (verified), and the brain is shut down so it can't keep the test journey in memory.

**Verification**: 131 tests (20 new gameplay tests, plus the 4 walking-test variants), ruff clean. The autotest ran twice (once fresh, once on your saved journey) with the strict error check. Screenshots reviewed: the secret revealed after waking three flames, the lantern-only writing, the new "stopped listening" lock, the journal's endings row, the Shadow with the cold shift and rain, and your own journey showing a companion light and a warm room's extra candle.

**Known issues**: ordering locks and the named ending screen weren't on screen in the autotest (your data produced a single-choice lock, and the autotest doesn't finish journeys). Both are covered by unit tests. Shadow behaviour is tuned by feel and not measured.

## Phase 5 (Characters and AI writing): done

**What changed**
- **Portraits: option 2, large silhouettes lit by mood.** It's the natural fit for the light-and-silhouette direction you chose, so I decided without stopping. The portrait is the character's silhouette outlined in their colour. Its rim warms toward amber as they trust you and cools toward blue as they don't, and it breathes slowly. The Shadow still wears your photo.
- **Story arc**: the plan now asks for setup (Act I), turn (Act II) and revelation (Act III), and each character gets a **voice** (how they talk) and a **secret**. A character keeps their secret (at most hinting) until they trust you at 2+ or you've talked four times, then lets it slip in their own words. Each character's prompt carries the arc beat of their act. With the real model, all of these came back filled in, not fallbacks.
- **Quality gate** (`llm/quality.py`): every sentence is checked before it reaches you. Assistant-speak ("as an AI", "I'm here to help"), stock phrases ("tapestry", "the maze listens", "delve"...), stutters, empty lines and over-long lines are dropped. If nothing survives, the character falls back to hand-written lines in their own voice. The same check cleans the story plan.
- **Hand-written fallbacks per character** (6 each), plus a gentle set. The old ones contained the very clichés the prompt bans.
- **The narrator notices how you play**: rushing through rooms, lingering in one, being kind, being cruel. Each remark comes once a journey, at most every three rooms, spoken and captioned after the room's own line, with no AI call.
- **Emotional safety layer** (`story/safety.py`):
  - **Distress** ("I want to die", "worthless", "nobody would miss me", including Portuguese) in the interview or in conversation turns the journey **gentle**: soft tone in the plan, every character and the ending; no riddles or tests; gentle fallback lines; the Shadow leaves and won't return; the lantern lasts twice as long.
  - The first time distress appears in conversation, a short line suggests talking to someone you trust or a local helpline. It shows once, even with captions off.
  - Words like "die" from someone hurting are read as sadness, never as cruelty. They used to cost trust as "hostile"; a test caught it.
  - **Real people**: any line that names someone from your data and speaks ill of them is rejected. Every prompt carries the care rules (real people only with warmth or neutrality; grief, illness, loneliness and money never used for scares).
  - **Tender interview answers** (grief, illness, money) are flagged to the characters as "handle with great care", without switching the whole journey to gentle.

**Decisions (for review)**
- D-5.1: portraits are option 2 (silhouettes). Drawn or commissioned art (option 3) can replace them later through `Art.character`.
- D-5.2: distress detection is a word list in code, not an AI judgement: instant, testable, and it works when the AI is down. It errs toward caring: "I feel hopeless" counts. Jokes like "this game is killing me" don't.
- D-5.3: gentle mode can't be switched off within a journey. A new journey starts fresh unless the interview answers show distress again.
- D-5.4: the support line is generic (no phone numbers): the game is fully offline and doesn't know your country.
- D-5.5: the run save keeps the names of people the story was told about (already present in its facts and locks), so the real-person check works after resuming. No new personal data is stored.
- D-5.6: narrator remarks are hand-written, not AI-written. They're needed instantly on entering a room, and four strong lines beat a slow generic one.

**Verification**: 152 tests (19 new writing and safety tests, and a fifth walking variant: a gentle journey with the lantern low), ruff clean. A fresh-journey autotest with the real model ran with the strict error check: its plan had AI-written arc, voices and secrets, and its locks included the new "searched after midnight". Your journey save was restored byte-for-byte afterwards. Screenshots reviewed.

**Known issues**: the quality gate can only drop lines, not rewrite them, so a heavily filtered reply may come out short. Remarks depend on timing, so the autotest doesn't always trigger one (unit tests cover each).

## Phase 6 (Sound and music): done

**What changed**
- **Your songs now play inside the game.** The brain only downloads them (yt-dlp, in the background, as before) and reports the file at `GET /music`; Godot polls every 2.5 s and crossfades to the new song. Songs follow the Music volume slider and dip under voices.
  - Everywhere but the heart they're heard **"as remembered"**: through a low-pass filter and reverb, as if leaking through a wall.
  - At the heart they come through clearly.
  - pygame is gone (the dependency was removed offline; no network).
- **Adaptive music**: under each room's mood drone are two synthesized layers. A low pulse rises as your lantern fails, and a high, trembling layer rises as the Shadow closes in (stalking, then hunting). Both fade out when you're safe.
- **Sound placed in the room** (positional): flames crackle, each character has a soft hum in their own register (the Child high, the Archivist warm, the Shadow low and breathy), and the Shadow breathes as it moves. You hear where things are.
- **Footsteps per floor**: soft and muffled in the light style, hollow wood in the interior style, stone in the dungeon style.
- **Menu sounds**: a tick when focus moves, and a soft chime on select (descending for Back and Leave), in every screen.
- **Voice polish**:
  - Every new voice line is levelled to the same loudness (about -20 dBFS over the spoken parts).
  - Voices get a room reverb sized to the room (small side rooms, larger halls, a vast heart).
  - A character who has turned cold (trust -2 or less) sounds slightly broken (lo-fi distortion), only while you talk to them.
- **Faster first spoken sentence**: the plain "how to move on" line is voiced ahead of time whenever it changes (on entering a room, picking up a memory, opening a lock). The narrator's remarks are voiced ahead too.
- All new sounds are synthesized by `tools/make_sfx.py` (no samples, no licences). The existing sounds were regenerated byte-for-byte identical.

**Decisions (for review)**
- D-6.1: the game polls `/music` instead of the brain pushing. It's simple and robust, and a 2.5 s delay is invisible next to a download.
- D-6.2: songs are muffled everywhere except the heart. Hearing your own song clearly for the first time at the end is the payoff.
- D-6.3: voice levelling applies to newly rendered lines. Already cached lines keep their old level rather than all being re-rendered; caches turn over with each journey.
- D-6.4: removing pygame changes `pyproject.toml`, `uv.lock` and `requirements.txt`. Nothing else used it.
- D-6.5: footsteps per floor follow the art style, not each room's theme, since floors look the same within a style.

**Verification**: 160 tests (7 new: song fetching, stale-download protection, failures, music off, the `/music` route, the new sounds existing and looping without a click), ruff clean, all five walking variants. Two autotests with the strict error check. The second confirmed that the song file is loaded and playing inside Godot, on the clear bus at the heart. Your journey save was restored byte-for-byte after each run.

**Known issues**: I can't listen to the result here, so the mix levels (song -9 dB, layers, hums -21 dB) are set by reasoning, not by ear. They're easy to adjust in `sfx.gd` if anything sits too loud or quiet. Positional panning is relative to the fixed room camera.

## Phase 7 (Ending, polish and release): done, except producing the Windows build (needs two downloads)

**What changed**
- **Cinematic ending**:
  - The journey's title, then the named ending, then the ending text typed in time with the narrator.
  - Meanwhile the three characters fade in along the bottom, each lit warm or cold by how you treated them.
  - Afterwards: **Save memory card**, an "Include personal details" switch (off by default), and Return to the title.
- **Memory card** (`screens/memory_card.gd`): an 800×450 PNG saved to `Pictures/Maze of Me/`.
  - By default it shows nothing personal: the named ending, truths known, secrets found, endings found, and three trust symbols.
  - With details on, it adds the journey's name, the characters' names, what you carried out and left behind, and your portrait.
  - Rendered off-screen and never uploaded.
- **Game feel**:
  - Hit-stop (a heartbeat of frozen time) when a lock opens or the Shadow catches you.
  - Controller rumble on those moments and when the Shadow starts hunting, with a new Settings → Controls switch.
  - Panels open with a small eased settle instead of a flat fade.
- **Performance** (the autotest now measures every preset with vsync off, in a busy moment with the Shadow out):

  | Preset | Average | Worst frame |
  |---|---|---|
  | Low | ~1150 fps | 1.6 ms |
  | Medium | ~1065 fps | 1.9 ms |
  | High | ~1020 fps | 1.8 ms |

  On this PC. The first run found a **108 ms stutter** the first time the Shadow appeared (its shader compiling mid-game). The world now pre-draws every custom shader invisibly at start, and the stutter is gone.
- **First-run setup screen** (`screens/setup_screen.gd`, brain `/setup`, `/setup/pull`, `/setup/voices`). It replaces the old "AI isn't ready" text screen:
  - If Ollama is missing, it says so and offers a button to ollama.com, then notices by itself once Ollama runs.
  - It recommends a model for your graphics card (8 GB+ → qwen3:8b, otherwise gemma3:4b) and downloads it through Ollama with a progress bar. The brain switches to the model without a restart.
  - It downloads the voices (about 350 MB) with a progress bar.
  - "Play without the AI" stays available.
- **Windows build, prepared**:
  - `godot/export_presets.cfg` ("Windows Desktop").
  - `tools/build_windows.py`: PyInstaller brain plus Godot export into `build/MazeOfMe/`, with a `data/` folder.
  - `config.py` honours `MAZE_HOME`, and the game launches `brain/brain.exe` when packaged.
  - The script checks prerequisites and lists what's missing. Right now that's the export templates and PyInstaller.
- **Docs**: README rewritten to match the code (journey, features, data, setup, controls, testing tools, building, privacy), CREDITS updated, `build/` git-ignored.
- **Fixes**:
  - The Display settings tab fits again.
  - Scrollbars are visible.
  - The setup screen focuses Continue once everything is ready.

**Decisions (for review)**
- D-7.1: **not downloading the export templates (~1 GB) or installing PyInstaller myself.** Your rule was to stop for downloads, so the build is ready to produce but not produced. To build: install the templates from the Godot editor, run `uv add --dev pyinstaller`, then `uv run tools/build_windows.py`.
- D-7.2: the build script never copies `google_client_secret.json` into the build folder, so a shared folder can't leak your Google client. You copy it into `data/` yourself.
- D-7.3: memory cards go to your Pictures folder (where people look for images), only when you press the button.
- D-7.4: hit-stop is tied to the "Screen shake" setting, and rumble has its own switch.
- D-7.5: the autotest checks the ending with a stand-in ending instead of finishing your journey, so nothing is written to your journal.

**Verification**: 167 tests (7 new for the setup endpoints, with Ollama faked), ruff clean, all five walking variants. The final autotest ran with the strict error check, the frame-rate measurement and memory-card saving. Screenshots reviewed: ending, both memory cards, setup screen, settings, and every game moment. Your journey save was restored byte-for-byte after each run.

**Known issues**:
- The packaged build is untested until it can be produced.
- PyInstaller may need extra hidden imports for kokoro/onnxruntime on the first try.
- Rumble isn't tested (no controller here).
- Frame rates were measured on your PC only.

---

## Final status

All phases are done (hotfix, then 1–7). The only open item is producing the Windows build, which needs the two downloads above.

**Still waiting on you**:
1. `main_music.mp3`: please confirm where it comes from (D-2.6). It's listed in CREDITS as "to confirm".
2. The Windows build: install Godot's export templates and PyInstaller, then run `uv run tools/build_windows.py`.
3. `mazeme_save.json` (the old text game's save) is still in the project folder. It's your data, so I haven't deleted it.

**Decisions most worth a look**: D-3.1 (room themes from keywords), D-4.1 (the lantern rules out a wrong answer), D-4.5 (two light puzzles not built), D-5.2 (distress word list), D-6.2 (songs muffled until the heart), D-7.1 (build not produced).

## After release: feedback fixes

- **The light style looked unfinished** ("everything black"). It's now brighter and fuller:
  - more ambient light
  - flagstone floors
  - walls and monoliths with lit faces
  - soft fills and a warm glow behind every life object
  - silhouettes that show the figure's own shading in their colour, instead of solid black

  The mood is kept. Before and after mockups were compared on the same four rooms.
- **Incident**: I ran the mockup tool while you were playing. It used your live brain, shut it down, and restored a save copy from a minute earlier, so your game thought you carried a memory the brain didn't know about, and the lock refused. Fixes:
  - If a lock says "no memory" while the game knows you hold it, the game now re-sends the pickup and retries by itself.
  - From now on, no autotest or mockup runs while you play.

## Phase 8 (Personal and spooky): built, visual check pending

Backup: `../maze-of-me-backups/phase8-spooky`.

**Why**: after playing, the game felt empty and impersonal. In that journey:
- The rooms said "scribbles of code" eight times, and all three halls had the same description.
- The characters spoke in vague riddles and ignored what was said to them.
- The locks were trivia, and the "artist you stopped playing" lock contradicted the story.
- The secrets repeated earlier facts.

**What changed**
- **Fact book** (`story/factbook.py`) turns all your data into wall writing, whispers, object labels and room sentences, filtered for sensitive topics, junk, clickbait and URLs. Real people only appear as names on a door frame. Sources:
  - hours and habits: your busiest hour, the share of browsing after midnight, music played at night
  - your night and day searches
  - games with their hours (and "you were here today")
  - music: the artist you stopped playing, songs, playlists
  - screens: top sites, rewatched videos, channels
  - your tasks, contact names and door answers
  - your computer's user and machine name
- **Every room is built around one real fact**, one of each kind before any repeats, growing more personal as you go deeper. The heart shows what you told the door. The AI's room text is kept only if it names the fact; otherwise the fact's own sentence replaces it. Repeated titles are renamed.
- **The objects carry your things**: real song titles on the vinyls, game hours on the arcade cabinets, your searches on the screens.
- **The walls carry more**: four scrawls per room. Two are faint but always visible, and two appear only in lantern light.
- **Whispers**: every 30–50 s (twice as often in the dark), a whispered voice reads one of your things from the farthest corner. There's a new "whisper" voice, and a caption when captions are on.
- **The maze knows the time**: the journey opens with the day, the time, and something it shouldn't know ("Tuesday, 21:00. You're usually online at 03:00. Tonight you came here.").
- **Fourth wall**: the window title changes as you go deeper ("Maze of Me - Gabriel is still inside", then "it knows you're here"). In Act II and III rooms, and when the Shadow starts hunting, one of your searches flashes on screen for a tenth of a second (only with Flashes on, never in gentle mode).
- **Characters get three facts each** and must say them exactly, answer what you actually said, and avoid vague phrases. The vague phrases are also dropped by the quality gate.
- **Secrets** are facts not used anywhere else.
- **One rule for "the artist you stopped playing"**, shared by the story, the lock and the walls.
- Save version 5, migrating from v4.

**Decisions**
- D-8.1: searches about piracy or cheating ("pirate bay proxy", "cheat engine online games") are kept. They're unsettling, not about grief, health, money or real people.
- D-8.2: your computer's user and machine name are read locally and never sent anywhere.

**Verification**: 170 Python tests (8 new fact book tests) and the five walking variants pass with no script errors, ruff is clean. **Not yet done**: the screenshot autotest on a fresh journey. Your game was open, and then you started AION 2, so it waits until you're not playing.

## Phase 9 (Scenes: personal horror + survival + choices): done

Backup: `../maze-of-me-backups/phase9-scenes`.

**Why**: after Phase 8 the rooms were personal, but the game was still "walk, read, pick up, quiz" three times. You asked for all three directions together: personal horror scenes, survival gameplay and meaningful choices.

**What changed**
- **Scripted scenes** (`story/scenes.py` decides and fills them; `godot/scripts/scenes/` plays them). Each appears only if there's real data for it; otherwise the room takes another scene or stays plain. Nothing is invented.

  | Room | Scene | What happens |
  |---|---|---|
  | Act I, the Child's room | **The Search Bar** | Type anything; it autocompletes with your real searches, night ones first. On the second try it types by itself. Then: "Should I delete them?" |
  | Act I, memory room | **The Desktop** | A fake version of your computer: your sites as icons, your user@machine on the taskbar, windows that open by themselves and type your searches. Close 8; then "I'm still here." The memory follows. |
  | Act II, the Archivist's room | **The Door of Names** | Your contacts carved and whispered one by one (never yours; never a word about them). "Should I keep carving?" |
  | Act II, memory room | **The Playlist Corridor** | Doors labelled with your songs, whispering as you pass. Open the one that followed you most this month. Wrong doors cost light. The faded artist's door is locked. |
  | Act III, the Shadow's room | **1,027 Hours** | An arcade mini-game in your most played game; the score is "hours", and it jumps to your real number. "Was it worth it?" |
  | Act III, memory room | **03:00** | Clocks count to your busiest hour; the lights die, candles stop helping, the Shadow comes, and your memory waits in the far corner. |
  | Act III hall | **The Chase** | After the last lock, the gate takes 7 s to open while a Shadow that never flees hunts you (slower than you: you can outrun it, not outwait it). Then run. |
  | The Heart | **The Mirror** | Your face, wavering; then everything you told the door and the three figures comes back, before the last choice. |

- **Choices matter**: each character's question moves their trust and goes into the ending's facts. The Mirror replays them.
- **Opening**: a terminal "reading your life" (subject, machine, 48 contacts, hours per game, searches after midnight, your busiest hour) before the journey.
- **Credits**: a roll that "stars" your life (your name, your game, Bárbara Tinoco, 03:00...).
- **Hall scares**: coming back into a hall in Act II or III may bring a blackout with your own red silhouette behind you, footsteps that aren't yours, or your name whispered. Never in gentle mode.
- Scenes don't replay; save version 6 (migrates from 5). Esc steps out of a scene, which stays to be played later.
- **Fixes**:
  - Characters invented "eleven times on Tuesday night" by copying a prompt example. The example is gone, replaced by a hard "never invent" rule.
  - Your own name no longer appears among your contacts.

**Verification**: 184 tests (9 new scene tests), all five walking variants, ruff clean. Two autotests photographed every scene with the strict error check (your save and journal restored byte-for-byte; brain shut down after).

**Known issues**:
- Scenes were checked by screenshot, not played through by hand. The chase's difficulty and the arcade's feel need your judgement.
- Scenes are in English.

## Phase 10 (GitHub showcase): done

Backup: `../maze-of-me-backups/phase10-showcase`.

**Goal**: make the repository show, in the first few seconds, what the game is, and let anyone try it without any of your data or accounts.

**What changed**
- **Demo mode** (`MAZE_DEMO=1`): play as Alex Rivera, a fictional person (`demo/persona.json`, plus a drawn pixel-art portrait from `tools/make_demo_portrait.py`).
  - No logins, and local sources are never read; even the desktop's `user@machine` is fictional.
  - Its own data folder (`demo/home/`, git-ignored) and its own port (8766), so it can never reach a real brain.
  - The title screen says DEMO MODE.
  - The persona triggers all eight scenes.
- **Showcase recorder** (`MAZE_SHOWCASE=<folder>`, demo mode only): a scripted tour that records the title, the dossier, a room and every scene (playing the arcade, walking the chase). It refuses to run unless the brain confirms demo mode.
- **Media builder** (`tools/make_media.py`) outputs to `docs/media/`, 8.7 MB in total:
  - a trailer GIF, plus an MP4 copy to drag into GitHub's README editor for a sharper inline video
  - four scene GIFs and stills
  - a banner, a scene grid, a memory card
  - GitHub's 1280×640 social preview image
- **README** rewritten around the trailer, the scenes, the engineering highlights, demo-mode quick start, privacy and developer tools. Recognition and license kept.
- **Docs**: `docs/ARCHITECTURE.md` (a technical deep-dive with diagram) and `docs/PRIVACY.md` (exactly what is read, stored and sent). The dev logs moved to `docs/dev/`.
- **CI** (`.github/workflows/ci.yml`): uv, ruff and the full pytest suite, with headless Godot 4.7.2 downloaded so the walking test runs too. The README carries its badge.
- **Fixes found on the way**:
  - With logins off, the brain never loaded the profile from disk.
  - The arcade spammed "lambda capture freed" errors when you hit a target.
  - Another program on port 8765 (a PHP test server from another session) made the game unable to start. The brain now moves to the next free port (8775, 8785), every answer carries `"app": "maze-of-me"`, and the game looks for it on each port. Probing a foreign server no longer prints JSON errors.

**Verification**: 192 tests, ruff clean, all walking variants. The demo showcase recorded every scene with no errors (after the arcade fix). A normal-mode autotest on your setup ran with the foreign server still on 8765: the brain moved to 8775 and the run completed. Your journey and journal were restored byte-for-byte.

**For you to do on GitHub**:
1. Settings → General → Social preview → upload `docs/media/social_preview.png`.
2. Optional: drag `docs/media/trailer.mp4` into the README editor and replace the trailer GIF with the generated link, for a sharper video.
3. Add topics, for example `godot`, `horror-game`, `local-llm`, `ollama`, `procedural-generation`, `tts`, `privacy`.

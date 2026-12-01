# Maze of Me: Overhaul Plan

*Based on [AUDIT.md](AUDIT.md). Each phase ends with tests, lint, a walking autotest plus a screenshot review, a summary, and a stop for your go-ahead.*

## Decisions I need from you first

| # | Question | Options | My recommendation |
|---|---|---|---|
| D1 | Commits | (a) one baseline commit "state before overhaul" with everything currently uncommitted, then one commit per step; (b) split the existing work into ~6 logical commits first | **(a)**: honest and fast. Earlier you asked me not to commit; the brief now asks for commits, so please confirm. |
| D2 | B1 door bug | (a) hotfix now, before Phase 1; (b) as step 1.1 | **(a)**: it blocks playing. |
| D3 | Legacy text game (`game/`, `maze/`, `ui/cli.py`, ~900 lines) | (a) remove; (b) keep | **(a)**: it doubles maintenance, and the README calls it legacy. It stays in git history. |
| D4 | Art direction (decided in Phase 3, with mockups) | see Phase 3 | |

## Things in the brief I'd change

1. **Normal-mapped tiles.** The 0x72 pixel art has no normal maps, and auto-generated ones make pixel art look muddy. **Instead:** light occluders on walls and props, so the lantern casts real 2D shadows. These work in the Compatibility renderer. Generated normal maps could be a High-quality experiment, not a goal.
2. **Hand-drawn portraits with expressions.** No CC0 set will match our characters. Options are in Phase 5; none of them is "hand-drawn" unless you commission an artist.
3. **One-click Windows build with Ollama bundled.** A 5–6 GB model can't sensibly go in an installer. **Instead:** bundle the Python brain (PyInstaller), and give the game a first-run setup screen that detects Ollama, offers to download the right model for your GPU (gemma3:4b if under 8 GB), and downloads the voices with a progress bar.
4. **Streaming and voice sync pull in opposite directions** (text wants to appear early, voice needs whole sentences). **Instead:** stream the reply sentence by sentence. Each sentence appears and is voiced as soon as it's complete, so the first words show up in about 1 s.
5. **"Pre-generate the next act."** The whole run is already planned up front, so the real waits are replies, voices and the ending. I'll pre-generate those instead: the ending is drafted while you play Act III, and character greetings are voiced before you meet them.

---

## Phase 1: Foundations (game flow, speed, robustness)

| Step | Task | Files | Verify |
|---|---|---|---|
| 1.1 | **B1 door fix** plus a **walking autotest** that plays the real route by holding keys (doors, pickup, lock, all acts, heart, ending) | world.gd, main.gd → new `autotest.gd` | Walking test reaches the ending |
| 1.2 | **One room-entry path** (queue/guard), fixing B5; doors, catch and resume all go through it | world.gd | Walking test, stress (caught while transitioning) |
| 1.3 | **Speed**: voice priority queue (player-facing lines jump ahead of pre-voicing; pre-voicing pauses while the AI is generating); onnxruntime limited to 2 threads; open dialogue immediately and voice when ready (B2, B3) | voice/tts.py, server.py, world.gd | Latency script: reply under 4 s right after start |
| 1.4 | **Streaming replies**: new `/talk/stream` endpoint. Tone is judged in code plus a cheap second pass, so the reply streams as plain text, sentence by sentence, each sentence voiced | llm/client.py, story/run.py, server.py, brain.gd, ui.gd | First words under 1.5 s |
| 1.5 | **Ending ready early**: drafted in the background when Act III starts and refined at the choice; the narrator voice starts while the rest renders (B4) | story/run.py, server.py | The choice shows the ending in under 5 s |
| 1.6 | **Health and recovery**: an in-game "something's missing" screen (Ollama off, model missing, GPU busy, voices downloading, uv missing) with how to fix each; the brain auto-restarts if it crashes; requests retry | brain.gd, main.gd, server.py | Kill the brain mid-game → it recovers |
| 1.7 | **Explicit game state machine** (title → consent → door questions → generation → acts → heart → ending → journal) | new `flow.gd`, main.gd | Autotest covers every state |
| 1.8 | **Saves**: run_save v3 with migration from v2 (v1 gets an in-game "old journey archived" note); `settings.json` separate; journal store `journal.json` | story/run.py, server.py, new story/journal.py | Migration tests |
| 1.9 | **Privacy**: no names or AI output in logs, only ids, timings and errors (B11) | llm/*, server.py | Test that greps the log for profile values |
| 1.10 | Remove the legacy text game (if D3 = a) | game/, maze/, ui/, tests | Tests pass |

**Risks:** streaming with schema-constrained output (mitigation: stream plain text and classify tone separately); Windows process restarts (mitigation: health ping with backoff).

## Phase 2: Menus and UI

- **Visual language**: two CC0/OFL fonts (e.g. a clean UI sans and a hand-written font for "the maze's voice"; I'll propose 2–3 pairs), one palette with a colorblind-safe variant, one icon style, panel art drawn as 9-slices that match the game.
- **Title**: the maze slowly assembling in the dark, a flickering lantern, parallax fog, music. Continue / New Journey / Journal / Settings / Credits / Quit.
- **Consent and data screen**: each source with its status, what it reads in plain words, a toggle, "refresh now", and **Forget everything** (deletes profile, tokens, portrait, saves and caches, with confirmation).
- **Settings**: volumes (master/music/voice/SFX), text speed, voice on/off, subtitles, font size, colorblind palette, shake and flash toggles, Graphics Quality (Low/Medium/High), AI model, window mode and resolution, key rebinding, controller support with focus states.
- **HUD**: the lantern carried by the character *is* the health meter (flame size and colour), plus a small corner lantern icon. The objective appears as a hand-written line that fades out after a few seconds and returns when it changes or when you pause. The minimap is redrawn as an inked parchment map.
- **Dialogue**: portrait with expressions, name plate, streamed text synced to voice, trust shown as the warmth of the portrait's light, a cleaner input line, conversation history on scroll.
- **Journal**: past runs (title, ending, date), endings found, memories collected, characters met, with your portrait on the cover.
- Verify: screenshots of every menu at 1280×720 and 1920×1080; full controller-only run in the walking test.

## Phase 3: Graphics and atmosphere

- **Art direction (D4).** I'll build a mockup room in each direction and screenshot them:
  - **A. Dark dungeon (current 0x72)** plus custom-drawn pixel props for life objects (screens, records, beds, calendars). Most coherent with what exists, but it stays "fantasy".
  - **B. Liminal "rooms of your life"**: a modern-interior tileset (bedrooms, hallways, offices, arcades) in a dark, lit style. It fits the theme best; CC0 options are limited, so I'll verify licenses (e.g. Kenney packs) or draw a small custom set.
  - **C. Abstract light-and-silhouette**: procedural architecture, silhouettes and shaders, no tilesets. Very moody and license-free, and characters would become silhouettes.
  - **Recommendation:** decide after seeing the mockups. I lean B or C, because the "dungeon" reading fights the premise.
- Light occluders and 2D shadows; per-room colour grading; vignette; film grain; chromatic aberration near the Shadow. All behind Graphics Quality.
- Living rooms: animated tiles, dust in light beams, fog, mood weather (embers/rain), props that react as you pass.
- Room transitions (fade through darkness, "rearranging" dissolve), better act cards, a breathing camera, zoom-in during dialogue.
- **Shadow** as a shader presence (smoke edges, distortion, flicker) with collision and pathing (fixes B6).
- **Data-themed rooms**: the plan picks a room theme from a fixed set (cinema, record room, calendar room, arcade, bedroom, library, mirror room) and props come from that theme's kit.
- The pixel portrait in the Heart mirror, the journal and the ending.

## Phase 4: Objectives and gameplay

- **Lock types** (each with fallback data): order calendar events; rebuild a playlist's order; match a contact to their birthday month; "which of these did you search after midnight"; "the artist you stopped playing"; plus classic riddles when data is thin.
- **Light puzzles**: writing visible only in lantern light, mirrors that redirect light, rooms that rearrange when dark.
- **Shadow AI**: wander → stalk → hunt → flee from bright light, with clear warnings (cold colour shift, sound, heartbeat). Story mode turns danger off.
- **Secrets and side memories** that change the ending; kindness or cruelty changes rooms (lighter or darker variants) and character behaviour (a cold character won't hint; a warm one may walk you to the lock).
- **Multiple named endings** tracked in the journal.
- **Memory between runs**: a run summary is stored locally; the next run's plan gets "last time you…"; characters comment on change.
- Verify: a unit test for every puzzle generator, plus walking-test variants (kind run, cruel run, Story mode).

## Phase 5: Characters and AI writing

- **Portraits.** Options, pick one:
  1. Pixel portraits drawn in code at 64×64, with expressions as overlays. License-free and consistent, but stylised.
  2. Large silhouette portraits lit by mood light. Moody, simple, very consistent.
  3. You commission or draw art and I integrate it (the highest quality).
- **Story arc**: the plan prompt gets an explicit setup → turn → revelation structure; each character gets personality, voice, secret and want, revealed across acts.
- **Quality gate**: a second pass rejects generic, repetitive or "AI-sounding" lines (cliché list, repeat check, length and specificity heuristics) before they reach the player, with fallback on failure.
- **Better hand-written fallbacks** per character and act.
- **Narrator reacts** to behaviour (lingering, rushing, kindness, cruelty).
- **Emotional safety layer**: distress cues in interview answers or chat switch everything to the gentle tone; real contact names are only ever spoken of with warmth or neutrality; topics like grief, health and money are never used for scares. Tested with fixtures.

## Phase 6: Sound and music

- **Move Spotify playback into Godot**: the brain only downloads and returns the file path, so music joins the mix (volumes, ducking, positional, filtered as "remembered").
- **Layered adaptive music**: synthesized stems (drone, pulse, high tension) mixed by light level and Shadow distance; crossfades between rooms.
- **Positional audio** for characters, wisps, fountains and the Shadow.
- **Richer SFX**: footsteps per surface, UI set, ambience per mood.
- **Voice polish**: loudness normalisation, room reverb by room size, slight distortion at low trust.

## Phase 7: Ending, polish and release

- A cinematic ending (narrated, built from the run) and a shareable "memory card" PNG with private details hidden unless you choose to show them.
- Game feel: hit-stop, eased UI animations, controller rumble.
- Performance: stable 60 FPS on Medium on modest hardware (I'll test with the Low/Medium/High presets and the Godot profiler).
- Windows build: bundled brain plus the first-run setup screen (see "Things in the brief I'd change", point 3).
- README, CREDITS.md and the privacy section rewritten to match the code exactly.

---

## Rough size

| Phase | Size | Notes |
|---|---|---|
| 1 | Large | Most risk; makes everything after it faster |
| 2 | Large | Needs font and palette choices |
| 3 | Large | Blocked on D4 mockups |
| 4 | Large | |
| 5 | Medium | Portraits blocked on a choice |
| 6 | Medium | |
| 7 | Medium | |

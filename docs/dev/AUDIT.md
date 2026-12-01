# Maze of Me: Audit (Phase 0)

*Date: 2026-11-10. Branch `foundation-rework`. No code was changed for this audit.*

## 1. Summary

The core is sound: real data becomes insights, those insights become a story, and the game's locks are questions only the player can answer. The pipeline works end to end, and the brain is well tested (121 tests, lint clean).

What holds the game back is mostly **flow and feel**, not missing features:

1. **A game-breaking door bug** (P0, reproduced): coming back from a side room bounces you straight through the hub into the other side room, so you can never reach the hub's locked door after exploring.
2. **Waiting.** The player waits up to 27 s for a reply right after a journey starts, and 59 s for the ending.
3. **Presentation.** The game uses Godot's default font and has no menus, settings or audio mix. The art pack's dungeon theme doesn't fit "rooms of your life".
4. **Thin gameplay.** One loop repeated three times, one puzzle format, and choices that only change the final text.

## 2. Architecture as it really is

```
Godot (godot/, ~2,860 lines GDScript, all UI built in code, 1 scene)
  main.gd    screens: title → interview → loading → intro → world → ending; also the autotest
  world.gd   room building, lighting, lantern + Shadow loop, interactions, guiding thread (~1,000 lines)
  ui.gd      HUD, dialogue, puzzle, memory card, choice, pause, cinematic overlay
  art.gd / tiles.gd   0x72 dungeon art when installed, Kenney 1-bit fallback
  sfx.gd     effects, ambient loops, heartbeat, voice playback
  brain.gd   HTTP client; starts `uv run server.py` and stops it on quit
        │  HTTP JSON on 127.0.0.1:8765
Python brain (~4,800 lines)
  server.py          endpoints: health, interview, run/new, enter, talk, answer, pickup, finish, voice
  story/insights.py  data → weighted observations
  story/puzzles.py   multiple-choice questions with answers from real data
  story/plan.py      one LLM call writes the whole run (title, 3 characters, 10 rooms, 3 memories)
  story/run.py       state, rules, trust, objectives, guidance, endings, save (run_save.json, version 2)
  llm/               Ollama client (one call at a time, retry), prompts, fallback text
  voice/tts.py       Kokoro TTS, cached WAVs, one synthesis at a time
  sources/           browser history, Steam/Epic, pixel portrait
  oauth/             Google + Spotify logins, daily refresh
  audio/player.py    downloads Spotify songs via yt-dlp and plays them with pygame (outside Godot)
Legacy text game: game/, maze/, ui/cli.py, llm/narrator.create_room…  (~900 lines, still tested, no longer the product)
```

## 3. What works well

- **Insights → plan → puzzles.** Puzzle answers come from data, never from the AI, so they're always correct.
- **Robust AI handling**: schema-constrained JSON, retries, fallback per field, cliché scrubbing, hostility detection in code, a repeat filter, and plain guidance when the player asks for help.
- **Privacy-minded sources**: browser history is opt-in, URLs are never stored, sensitive topics are filtered, and tests are blocked from reading real data.
- **The lighting base**: darkness, the lantern, wisps and fog already create mood.
- **Tests** for every brain module, including a full journey through the HTTP server.

## 4. Bugs

| # | Severity | Bug | Evidence / cause |
|---|---|---|---|
| B1 | **P0** | Returning from a side room bounces you into the other side room; the hub is unreachable | Reproduced with a walking test. The W and E doors sit at mirror-image positions. On arrival, the new room's door area overlaps the player's last physics position for one frame and fires `body_entered`. **Fix:** ignore door triggers for ~0.4 s after entering a room. |
| B2 | P1 | Talking right after a journey starts takes ~27 s | Pre-voicing ~15 narrator lines saturates the CPU (onnxruntime uses every core) and starves Ollama's sampling. |
| B3 | P1 | The player is frozen until the first voice line is ready (up to 20 s) when greeting a character | `world._interact` awaits `/voice` before opening the dialogue; the voice request waits behind the pre-voice queue. |
| B4 | P1 | The ending takes ~59 s | One 700-token call, plus a retry when the JSON fails. No progress feedback beyond one line of text. |
| B5 | P2 | An act title card was seen over the Heart room in an autotest | Likely a race between `_on_caught` and `debug_goto`, since both run `_enter_room` concurrently. Room entry needs a single guarded path. |
| B6 | P2 | The Shadow walks through walls | `ShadowStalker` moves directly toward the player with no collision or pathing. |
| B7 | P2 | Hostility regex false positives | "die", "dumb", "ugly" in harmless sentences ("I'd die for a coffee") count as cruelty. |
| B8 | P2 | Help detection is broad | Any message with "where", "next" or "door" gets mechanical directions prepended. |
| B9 | P2 | Puzzle ambiguity | Decoys like "popular channels" or "playlist names" can be things the player also watches or made, but that aren't in the fetched data. |
| B10 | P2 | Old saves are dropped silently | `Run.load` returns None on version mismatch and only logs a warning. |
| B11 | P2 | **Personal data in the log** | `mazeofme.log` contains the player's name (13 times) and raw model output when JSON fails (3 times), which can include personal references. |
| B12 | P3 | Spotify song download fails for unavailable videos | No retry with the next search result. |

## 5. Performance and waiting (measured)

| Moment | Wait | Notes |
|---|---|---|
| Story generation (loading screen) | 18–37 s | One 2,200-token call. Acceptable with a good loading scene; could stream. |
| Reply right after the journey starts | **27.5 s** | B2 |
| Reply, system idle | 3.0 s | Plus 2.1 s for the voice before text appears (B3 pattern) |
| Voice line, cached | ~0 s | Pre-voicing works for known lines |
| Ending | **59 s** | B4 |
| GPU contention | 25–50 s per room when a game uses the GPU | qwen3:8b needs about 6 GB; there's no warning to the player |

Godot rendering: fine on an RTX 4060. Each room is about 250 sprites plus one collision shape per wall tile; no concern. The minimap redraws every frame, which is wasteful but harmless.

## 6. Game feel, UI, art, audio, objectives

- **Objectives**: the goal text and guiding thread now exist. The loop is identical in all three acts, the lock question is always multiple choice, and trust only gates hints.
- **Choices**: only "what to leave behind" changes anything, and only the ending text. No rooms or characters react to kindness or cruelty.
- **Characters**: each is one sprite with no expressions; personality comes only from text. The voices are good but flat (no room reverb, no trust-based processing).
- **UI**: Godot's default font, no menus besides title buttons, no settings, no controller support, no journal, and panels are plain dark boxes.
- **Art**: the 0x72 dungeon pack looks coherent but says "fantasy dungeon", not "your life" (there are no screens, records, beds or desks). The player is a knight and the Child an elf, which works against the theme.
- **Audio**: Spotify music plays through pygame, outside Godot, so it can't be mixed, ducked, placed in space or controlled by settings. Synthesized SFX are decent; there's no adaptive music.
- **Onboarding**: no consent screen. Logins open a browser silently on first start, and missing Ollama only shows one small line on the title screen.
- **Testing blind spot**: the autotest *teleports* between rooms (`debug_goto`), which is why it never caught B1. It needs a walking test.

## 7. Emotional safety and privacy gaps

- The interview asks who you miss; the answer may be someone who died. There's no distress detection and no rule for softening the tone.
- Contact names can appear in any character's lines, including the Shadow's. Nothing prevents a real person being cast as a threat.
- B11: the log holds personal data.
- `portrait.png` sits in the repo root (git-ignored), and the README lists it correctly.

## 8. README vs. code

| README says | Reality |
|---|---|
| Tagline: "built entirely in Python" | Godot + Python |
| Overview: "a psychological text adventure" | 2D game; the text version is legacy |
| "There's also an older text version" | True, but it's ~900 lines of maintained-but-unused code |
| Everything else (data table, setup, controls, privacy) | Matches the code |

## 9. Other notes

- **Nothing is committed.** The branch has 91 changed files on top of `a2fac73`, including all work from this conversation. This matters for the brief's "one commit per step" rule (see PLAN, decision D1).
- The Google client secret file sits in `Downloads/` as well as the project folder. Fine locally, just noting it.

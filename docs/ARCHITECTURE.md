# How Maze of Me works

Maze of Me is two programs on one computer: a **Godot 4** game that draws, plays sound and handles input, and a **Python "brain"** that reads your data, talks to a local language model and decides what everything means. They talk over HTTP on `127.0.0.1` only. Nothing in this document involves a server you don't run yourself.

```mermaid
flowchart LR
  subgraph You["Your computer"]
    direction LR
    subgraph Sources["Your data"]
      G["Google<br/>calendar · contacts · YouTube · tasks"]
      S["Spotify<br/>top songs · artists · listening hours"]
      B["Browser history<br/>sites · searches (filtered)"]
      St["Steam<br/>hours per game"]
    end
    Sources --> P[(user_profile.json)]
    P --> FB["Fact book<br/>story/factbook.py"]
    FB --> Plan["Story plan<br/>one LLM call"]
    FB --> Sc["Scenes<br/>story/scenes.py"]
    FB --> Pz["Locks<br/>story/puzzles.py"]
    Plan --> Run["Journey rules<br/>story/run.py"]
    Sc --> Run
    Pz --> Run
    O[("Ollama<br/>qwen3:8b / gemma3:4b")] <--> Run
    K[("Kokoro TTS<br/>CPU")] --> Srv
    Run --> Srv["server.py<br/>127.0.0.1:8765"]
    Srv <--> Godot["Godot 4 game<br/>godot/"]
  end
```

## The brain (Python)

| Module | What it does |
|---|---|
| `oauth/`, `sources/` | Logs in to Google and Spotify, reads browser history and Steam locally, and boils everything down to a compact profile. Full URLs are never stored, and sensitive topics (health, grief, money, religion, sexuality, legal, adult) are filtered out at the source. |
| `player/data.py` | Turns the raw profile into typed data (`PlayerData`) with one rule per question. For example, `faded_artist()` decides "who you stopped listening to" for the story, the locks and the walls alike, so they never disagree. |
| `story/factbook.py` | **The fact book.** Every usable true thing becomes a `Fact` in the forms the game needs: a room sentence, a wall scrawl, a whisper and an object label. It filters junk (clickbait, bare URLs, emoji) and keeps real people neutral (a name on a door frame, never a villain). `haunt()` spreads the facts over the maze: one anchor per room (one of each kind before any repeats, growing more personal deeper in), wall writing, object labels, three facts per character, secrets no one has seen yet, and whispers. |
| `story/scenes.py` | Picks the scripted scenes a journey gets and fills them with data. A scene only exists if its data does; nothing is invented. Also judges the choices made inside scenes. |
| `story/puzzles.py` | The locks. Answers always come from your data, never from the AI. Wrong options come from your own data too, so "which of these did you search after midnight?" is hidden among your daytime searches. Includes ordering locks. |
| `story/plan.py` | **One** LLM call per journey writes the title, premise, three-act arc, three characters (each with a voice and a secret) and ten rooms. Each room's prompt carries its real fact; `apply_haunting()` replaces any description that doesn't name its fact. |
| `story/run.py` | The rules of a journey: trust, tone, secrets, named endings, memory of the last journey, narrator remarks, and versioned saves with migrations (v2 to v6). |
| `story/safety.py` | The emotional-safety layer (below). |
| `llm/` | The Ollama client with a **priority scheduler**, streaming, the narrator, prompts and the **quality gate**. |
| `voice/tts.py` | Kokoro TTS on the CPU (limited to a quarter of the cores, so the AI keeps the GPU and enough CPU), pitch and echo per character, loudness levelling, and a cache. |
| `audio/player.py` | Fetches your songs (yt-dlp) in the background; the game plays them. |
| `server.py` | A small threaded JSON API. It holds its port from the first second and answers "still waking up" while it loads, so the game never starts a second copy. If another program already uses 8765, it moves to 8775 or 8785, and every answer carries `"app": "maze-of-me"` so the game never mistakes another server for the brain. |

### A conversation, in real time

Typing to a character returns the first spoken sentence in about a second on a mid-range GPU, even with a voice:

1. `/talk/start` builds the prompt: the character's personality and voice, the act's story beat, their three facts, what you said to the others, trust, and the safety rules. Then it starts a `TalkJob`.
2. A **reader thread** streams tokens from Ollama and cuts them into sentences. Each sentence passes the **quality gate**, which drops assistant-speak, stock phrases, stutters, repeats and anything unkind about a real person.
3. A **voice thread** renders each accepted sentence with Kokoro, in order.
4. Godot polls `/talk/poll` every 120 ms and types each sentence over its own voice clip.
5. If you asked how to move on, the first sentence is a plain, pre-voiced answer, so you're never stuck behind a riddle.

All of this sits on a **priority scheduler** (`llm/client.py: PRIORITY`). Anything the player is waiting for runs in the foreground. Background work (pre-voicing room descriptions, drafting the ending during Act III) waits for idle moments and aborts mid-stream when the player needs the model. That took the first reply after a journey starts from 27.5 s to 0.84 s, and the ending from 59 s to instant.

### Emotional safety

The game is allowed to be unsettling. It is never allowed to be cruel. All of this runs in code, before and after the AI, so it doesn't depend on a small model behaving:

- **Distress** in the door's questions or in conversation ("I want to die", "nobody would miss me", in English or Portuguese) turns the whole journey **gentle**: soft tone in the plan, every character and the ending; the Shadow leaves; the lantern lasts longer; and once, a short note suggests talking to someone you trust. Words like "die" from someone hurting are read as pain, never as hostility.
- **Real people** are spoken of with warmth or neutrality only. Any line that names someone from your data and speaks ill of them is rejected.
- **Tender topics** (grief, illness, money) are never used for scares, and they're filtered out of searches, calendar events and locks.

## The game (Godot 4, GDScript)

- **Compatibility renderer** throughout, so it runs on modest hardware. All UI is built in code.
- **Light and silhouette art style**, drawn in code and shaders with no tile art: flagstone floor shader, walls and monoliths with lit faces, glowing line-art objects with halos, and characters as silhouettes whose fill shows their own shading. `LightOccluder2D` everywhere, so the lantern casts real shadows.
- **Lantern-only writing**: a `LIGHT_ONLY` material plus a light mask that only the player's lantern reaches, so candles don't reveal it.
- **Post-processing in one pass** (Medium and High): colour grading per mood, film grain, chromatic aberration as the Shadow nears, a cold "dread" shift and the vignette. Low skips the screen read entirely. Every custom shader is pre-drawn invisibly when the world loads, which removed a 108 ms stutter the first time the Shadow appeared.
- **The Shadow** is a `CharacterBody2D` with a small state machine (wander, stalk, hunt, flee), a smoke shader, a light-subtracting aura and a positional breathing loop. It slides around obstacles and sidesteps when blocked.
- **Scenes** (`godot/scripts/scenes/`) share one base class, `MazeScene`. Overlay scenes pause the world's dangers; in-room scenes add their own doors, clocks or gates to it.
- **Audio**:
  - buses for Music, Voice, SFX and "Remembered" (a low-pass filter and reverb, so your songs sound like they come through a wall until the heart)
  - adaptive layers (a pulse driven by low light, a tremble driven by the Shadow's distance)
  - positional loops, footsteps per floor type, menu sounds
  - every sound synthesized by `tools/make_sfx.py`

## Testing

192 tests run offline in about three minutes:

- **Python**: a `FakeLLM` stands in for Ollama. Fixtures sandbox every file the brain writes, and a hash guard fails the run if a real save or profile is touched.
- **The walking test** (`godot/tests/walk_test.gd`): the real game world, headless, walking through every door by holding keys, in five variants (plain, kind, cruel, Story mode with the Shadow out, and gentle). It fails on any script error.
- **Autotest** (`MAZE_AUTOTEST=<folder>`): plays a journey by itself and photographs every screen and scene, measures the frame rate at each quality preset, and renders sample memory cards.
- **Showcase** (`MAZE_DEMO=1 MAZE_SHOWCASE=<folder>`): records the README clips as the fictional demo persona. `tools/make_media.py` turns them into animated WebP clips, framed stills, the press card, the banner and the social preview.

## Demo mode

`MAZE_DEMO=1` plays as **Alex**, a fictional person (`demo/persona.json`):

- no logins, no browser history, no game library
- even the "machine name" on the fake desktop is fictional
- everything is kept in `demo/home/`, on its own port (8766), so a demo can never reach a real brain or real data

Every image in the README was recorded this way.

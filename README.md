<p align="center">
  <img src="docs/media/banner.jpg" alt="Maze of Me" width="100%"/>
</p>

<h3 align="center">A psychological horror game built from your own data.</h3>

<p align="center">
  It reads your songs, your searches, your games and the hours you keep, then builds a maze out of them.<br/>
  A local AI writes one story just for you. Nothing leaves your computer.
</p>

<p align="center">
  <a href="https://www.reddit.com/r/learnmachinelearning/comments/1m9yl2p/built_a_cli_game_that_uses_your_googlespotify/"><img src="https://img.shields.io/badge/Praised%20by-Meta%20for%20Developers-0866FF?style=for-the-badge&logo=meta&logoColor=white" alt="Praised by Meta for Developers"/></a>
  <a href="https://www.reddit.com/r/learnmachinelearning/comments/1m9yl2p/built_a_cli_game_that_uses_your_googlespotify/"><img src="https://img.shields.io/badge/Reddit-50k%2B%20views%20in%207%20days-FF4500?style=for-the-badge&logo=reddit&logoColor=white" alt="50k+ views on Reddit"/></a>
</p>

<p align="center">
  <a href="https://github.com/bakill3/maze-of-me/actions/workflows/ci.yml"><img src="https://github.com/bakill3/maze-of-me/actions/workflows/ci.yml/badge.svg" alt="CI"/></a>
  <img src="https://img.shields.io/badge/tests-192%20passing-3fb950" alt="192 tests"/>
  <img src="https://img.shields.io/badge/Godot-4.7-478cbf?logo=godotengine&logoColor=white" alt="Godot 4.7"/>
  <img src="https://img.shields.io/badge/Python-3.12-3776ab?logo=python&logoColor=white" alt="Python 3.12"/>
  <img src="https://img.shields.io/badge/AI-100%25%20local%20(Ollama)-000000?logo=ollama&logoColor=white" alt="Local AI"/>
  <img src="https://img.shields.io/badge/telemetry-none-8250df" alt="No telemetry"/>
</p>

<p align="center">
  <a href="https://www.reddit.com/r/learnmachinelearning/comments/1m9yl2p/built_a_cli_game_that_uses_your_googlespotify/">
    <img src="docs/media/press.jpg" alt="Meta for Developers on Reddit: Our only feedback here is how amazing this sounds. Please keep us updated on your progress." width="860"/>
  </a>
</p>

<p align="center">
  <b>"Our only feedback here is how amazing this sounds 💙"</b><br/>
  <sub>The official <b>Meta for Developers</b> account, on the <a href="https://www.reddit.com/r/learnmachinelearning/comments/1m9yl2p/built_a_cli_game_that_uses_your_googlespotify/">original Reddit post</a>, which reached 50,000+ views in a week across r/Python, r/MachineLearning and r/gamedev.</sub>
</p>

<br/>

<p align="center">
  <img src="docs/media/trailer.webp" alt="Maze of Me trailer" width="900"/>
  <br/>
  <sub>Recorded in <a href="#try-it-in-two-minutes">demo mode</a> as Alex, a fictional person. Nobody's real data appears anywhere on this page.</sub>
</p>

<p align="center">
  <a href="#try-it-in-two-minutes"><b>Try it</b></a> &nbsp;·&nbsp;
  <a href="#a-tour-of-the-maze"><b>Tour</b></a> &nbsp;·&nbsp;
  <a href="#under-the-hood"><b>Under the hood</b></a> &nbsp;·&nbsp;
  <a href="docs/ARCHITECTURE.md"><b>Architecture</b></a> &nbsp;·&nbsp;
  <a href="docs/PRIVACY.md"><b>Privacy</b></a>
</p>

---

## What it does

Before you step inside, a terminal reads your life back to you: how many contacts, how many hours in which game, how many searches after midnight, the hour you're most often awake. Then the maze opens, and it's made of you.

<table>
  <tr>
    <td width="33%" valign="top"><b>🕯️ Every room is about something real</b><br/><sub>A clock stuck at your busiest hour online. An arcade cabinet counting your real hours. An artist you stopped listening to, playing from another room, quieter every year.</sub></td>
    <td width="33%" valign="top"><b>👁️ The walls know things</b><br/><sub>Your searches are scratched into them, some visible only when your lantern gets close. Records carry your songs; screens show your sites. The dark whispers them back to you.</sub></td>
    <td width="33%" valign="top"><b>🎭 Three figures remember you</b><br/><sub>The Child, the Archivist and the Shadow each have a voice, a secret and a few of your facts. Kindness warms the rooms; cruelty makes everything colder. They ask questions, and your answers change the ending.</sub></td>
  </tr>
  <tr>
    <td valign="top"><b>🔒 Locks only you can open</b><br/><sub>"Which of these did you search after midnight?" "Put this month's songs in order." The answers come from your data, never from the AI.</sub></td>
    <td valign="top"><b>🌑 The Shadow hunts in the dark</b><br/><sub>Your lantern burns down. Let it run low and something wanders, stalks, then hunts you, and shrinks from candlelight.</sub></td>
    <td valign="top"><b>🫂 Unsettling, never cruel</b><br/><sub>It never invents facts about you. Real people are only spoken of kindly. If what you write suggests you're really struggling, the whole journey turns gentle.</sub></td>
  </tr>
</table>

Every journey is different. It ends in one of six named endings, the Journal keeps track of them, and the next journey remembers the last one.

## A tour of the maze

Each scene appears only if your data supports it. Nothing is invented.

<table>
  <tr>
    <td width="50%"><img src="docs/media/scene_dossier.webp" alt="The opening"/></td>
    <td width="50%"><img src="docs/media/scene_room.webp" alt="A room"/></td>
  </tr>
  <tr>
    <td valign="top"><b>The opening.</b> A terminal reads your life back to you, line by line, before the maze is built.</td>
    <td valign="top"><b>The rooms.</b> Each one is built around one real fact: your song on repeat, your old playlists on the records, your searches on the walls.</td>
  </tr>
  <tr>
    <td><img src="docs/media/scene_desktop.webp" alt="The Desktop"/></td>
    <td><img src="docs/media/scene_search_bar.webp" alt="The Search Bar"/></td>
  </tr>
  <tr>
    <td valign="top"><b>The Desktop.</b> A fake copy of your computer, with your sites as icons and your user name on the taskbar. Windows open by themselves and type your searches. Close them, and they come back faster.</td>
    <td valign="top"><b>The Search Bar.</b> Type anything. It autocompletes with your real searches, the night ones first. On the second try it starts typing by itself.</td>
  </tr>
  <tr>
    <td><img src="docs/media/scene_names.webp" alt="The Door of Names"/></td>
    <td><img src="docs/media/scene_playlist.webp" alt="The Playlist Corridor"/></td>
  </tr>
  <tr>
    <td valign="top"><b>The Door of Names.</b> Your contacts, carved into a door frame and whispered one by one. "I carve every name you stop saying."</td>
    <td valign="top"><b>The Playlist Corridor.</b> Doors labelled with your songs, each whispering its title as you pass. Open the one that followed you most this month. The artist you stopped playing has a door too. It's locked.</td>
  </tr>
  <tr>
    <td><img src="docs/media/scene_clock.webp" alt="The hour"/></td>
    <td><img src="docs/media/scene_chase.webp" alt="The Chase"/></td>
  </tr>
  <tr>
    <td valign="top"><b>02:00.</b> Every clock counts to the hour you're most often awake. Then the lights die, the candles stop helping, and the Shadow comes.</td>
    <td valign="top"><b>The Chase.</b> The last gate takes seven seconds to open. The Shadow doesn't wait, and your night searches flare up on the walls.</td>
  </tr>
  <tr>
    <td><img src="docs/media/scene_arcade.webp" alt="Hours"/></td>
    <td><img src="docs/media/scene_mirror.webp" alt="The Mirror"/></td>
  </tr>
  <tr>
    <td valign="top"><b>412 Hours.</b> A shooting round inside your most played game. The score is counted in hours, and it jumps to your real number. Then the Shadow asks: "Was it worth it?"</td>
    <td valign="top"><b>The Mirror.</b> At the heart of the maze your own face wavers, and everything you told the door and the three figures comes back to you. Then you choose what to leave behind.</td>
  </tr>
</table>

<p align="center">
  <img src="docs/media/memory_card.webp" alt="A memory card" width="560"/>
  <br/>
  <sub>At the end, the credits star your own life, and you can save a memory card. Personal details are left out unless you choose to include them.</sub>
</p>

## Under the hood

Two programs on one computer: a **Godot 4** game and a **Python brain** that reads your data, runs a **local LLM through Ollama** and speaks with **Kokoro TTS** voices. The full write-up is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

| | |
|---|---|
| ⚡ **Streaming dialogue with voices** | Replies stream from the model, get cut into sentences, pass a quality gate, and are voiced one by one while the game types them over the audio. The first spoken sentence arrives in about a second. |
| 🧵 **A priority scheduler for one GPU** | Anything the player waits for runs first. Background work (pre-voicing, drafting the ending) yields and aborts mid-stream. The first reply went from **27.5 s to 0.84 s**, and the ending from **59 s to instant**. |
| 📖 **The fact book** | Every true fact becomes a room sentence, a wall scrawl, a whisper and an object label, spread over the maze without repeats. The AI's text is rejected if it doesn't name its room's fact, which stops the vague filler small models love. |
| 🛡️ **Emotional safety, in code** | Distress detection, real-people protection, and grief, health and money kept out of scares. It runs before and after the model, so it doesn't depend on the model behaving. |
| ✍️ **A quality gate** | Assistant-speak, stock phrases, stutters, repeats and anything unkind about a real person are dropped before you see them. If nothing survives, the character falls back to hand-written lines in their own voice. |
| 🎨 **Light and silhouette, in shaders** | No tile art. The floor, the monoliths, the glowing objects, the Shadow's smoke, writing only your lantern can reveal, and a one-pass post chain (per-mood grading, grain, aberration as the Shadow nears, a cold dread shift). Everything scales with the Low, Medium and High settings. |
| 🎧 **Sound that adapts** | Your songs play muffled, "as remembered", until the heart. A pulse rises as your light fails and a tremble as the Shadow closes in. Every sound effect is synthesized by a script. |
| 🧪 **Tests that walk the maze** | 192 tests: a fake LLM, a guard that fails the run if a real save is touched, and a headless Godot test that walks through every door by holding keys, in five variants. |

## Try it in two minutes

Play as **Alex**, a fictional person. No Google, no Spotify, nothing of yours.

1. Install [uv](https://docs.astral.sh/uv/), [Godot 4.7+](https://godotengine.org/download) and, for the AI-written story, [Ollama](https://ollama.com). Without Ollama the game falls back to hand-written text.
2. Get the code:
   ```bash
   git clone https://github.com/bakill3/maze-of-me.git
   cd maze-of-me
   uv sync
   ```
3. Start it in demo mode:
   ```powershell
   # Windows (PowerShell)
   $env:MAZE_DEMO=1; & "C:\path\to\Godot.exe" --path godot
   ```
   ```bash
   # macOS / Linux
   MAZE_DEMO=1 godot --path godot
   ```

The game starts its Python brain by itself. On first launch, a setup screen offers to download the right model for your graphics card and the voices (about 350 MB), with progress bars. Demo mode keeps everything in `demo/home/` and runs on its own port, so it never touches a real profile.

<details>
<summary><b>Play with your own data</b></summary>

<br/>

Copy `.env.example` to `.env`, then connect what you like. Everything is optional, and every source can be switched off in-game (Settings → AI and data → Your data).

- **Spotify**: create an app in the [Spotify dashboard](https://developer.spotify.com/dashboard) with the redirect URI `http://127.0.0.1:8888/spotify_callback`, and put the client ID and secret in `.env`. While the app is in development mode, add each player under **User Management**.
- **Google**: in the [Google Cloud Console](https://console.cloud.google.com/):
  1. Enable the Calendar, YouTube Data, People and Tasks APIs.
  2. Create an OAuth client with the redirect URI `http://127.0.0.1:8888/`.
  3. Save its JSON as `google_client_secret.json` in the project folder.
  4. Add each player as a test user under **Google Auth Platform → Audience**.
- **Browser history**: set `BROWSER_HISTORY=true` (Chrome, Edge, Brave and Firefox, read locally and filtered).
- **Steam** is read by default (`LOCAL_GAMES`).
- **Your songs** need [ffmpeg](https://ffmpeg.org/) on your PATH.

Then run the game without `MAZE_DEMO`. It opens your browser once to log in, and before the first journey it shows you exactly what it will know.

</details>

<details>
<summary><b>Controls</b></summary>

<br/>

| Key (controller) | Action |
|---|---|
| WASD / arrows (left stick, d-pad) | Walk |
| E or Space (A) | Talk, pick up, wake a flame, open a door, answer |
| Type, then Enter | Speak to a character |
| 1–4 or click | Answer a lock (ordering locks: choose in order; choose again to take back) |
| Esc (B / Start) | Step out of a conversation or scene, or pause (then Q for the title screen) |

Keys can be rebound in Settings → Controls. Settings also cover volumes, text size, colorblind colours, graphics quality, screen shake, flashes, controller rumble and Story mode (the Shadow can't catch you).

</details>

## Privacy

Everything runs locally: the AI, the voices and every file the game writes. There's no telemetry and no account. Browser history keeps domains only, never full URLs, and anything about health, grief, money, religion, sexuality or legal matters is filtered out before it's stored. **Forget everything** in Settings deletes it all. The details are in [docs/PRIVACY.md](docs/PRIVACY.md).

## For developers

```bash
uv run pytest        # 192 tests, offline (walks the maze headless if Godot is found)
uv run ruff check .
```

| Tool | What it does |
|---|---|
| `MAZE_DEMO=1` | Play as the fictional persona in `demo/persona.json` |
| `MAZE_AUTOTEST=<folder>` | The game plays a journey by itself and photographs every screen and scene, measures the frame rate at each quality preset, and saves sample memory cards |
| `MAZE_DEMO=1 MAZE_SHOWCASE=<folder>` then `uv run tools/make_media.py <folder>` | Records and builds every image on this page |
| `MAZE_QUALITY=low\|medium\|high` | Force a graphics preset |
| `uv run tools/make_sfx.py` | Regenerates every sound effect from scratch |
| `uv run tools/build_windows.py` | Builds a standalone Windows folder (needs Godot export templates and PyInstaller) |

## Recognition

- 🏆 **Praised by the official Meta for Developers account** on Reddit:
  > *"Our only feedback here is how amazing this sounds 💙 Please keep us updated on your progress u/bakill717!"*
- 🌍 Featured across **r/Python**, **r/MachineLearning** and **r/gamedev**, reaching **50,000+ views** in 7 days. [Read the original post](https://www.reddit.com/r/learnmachinelearning/comments/1m9yl2p/built_a_cli_game_that_uses_your_googlespotify/).

<table>
  <tr>
    <td><img src="docs/meta_1.jpeg" alt="Meta for Developers feedback" width="400"/></td>
    <td><img src="docs/meta_2.jpeg" alt="Meta for Developers profile" width="400"/></td>
  </tr>
</table>

## Credits

Fonts: Cormorant Garamond, Nunito and Caveat (SIL OFL). Voices: [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0). Optional art packs: [0x72 Dungeon Tileset II](https://0x72.itch.io/dungeontileset-ii) and [Kenney's 1-Bit Pack](https://kenney.nl/assets/1-bit-pack) (CC0). Everything else, including the art style, the shaders and every sound effect, is made in code. The full list is in [CREDITS.md](CREDITS.md).

## License

This project is licensed under a **Proprietary License**.  
All rights reserved © 2025 Gabriel Deodato Leite Brandão.

This protection extends beyond the current codebase to encompass the entire concept and planned innovations—including emotion-driven room and music systems, data integrations (Spotify, Google, YouTube, Gmail, Tasks, Contacts), memory-enabled AI NPCs, personalized narrative mechanics, and envisioned extensions such as NPCs modeled on real people, multiplayer, 2D/3D/VR/AR versions, Web UI, plus both local and cloud-based AI processing.

For full terms, refer to the [LICENSE](./LICENSE) file.

---

<p align="center"><i>Dive deeper into the labyrinth of your mind. Your journey within Maze of Me awaits.</i></p>

# Credits

Every asset in Maze of Me, where it comes from, and its license.

## Art

| Asset | Author | License | Where | Notes |
|---|---|---|---|---|
| 16x16 DungeonTileset II (v1.7) | [0x72](https://0x72.itch.io/dungeontileset-ii) | CC0 1.0 | `godot/assets/dungeon/` | Downloaded by each player (not in the repo); installed with `tools/install_art.py` |
| 1-Bit Pack | [Kenney](https://kenney.nl/assets/1-bit-pack) (via [OpenGameArt](https://opengameart.org/content/1-bit-pack)) | CC0 1.0 | `godot/assets/tiles.png` | Fallback art; license in `godot/assets/KENNEY_LICENSE.txt` |
| Player pixel portrait | Generated on your computer from your Google photo | Yours | `portrait.png` (git-ignored) | Never leaves your computer |
| Demo persona and portrait | Maze of Me (fictional; portrait drawn by `tools/make_demo_portrait.py`) | Project license | `demo/` | Alex Rivera is invented; any resemblance is accidental |
| README media | Recorded from the game in demo mode by `tools/make_media.py` | Project license | `docs/media/` | Fictional data only |
| Light-and-silhouette art: architecture, monoliths, glowing life objects, gates, memory shards, the Shadow's smoke, weather, post-processing, memory cards | Maze of Me (procedural) | Project license | `godot/scripts/` | Made in code and shaders |

## Fonts

| Font | Author | License | Use |
|---|---|---|---|
| [Cormorant Garamond](https://github.com/CatharsisFonts/Cormorant) | Christian Thalmann | SIL Open Font License 1.1 | Titles, act cards, "the maze's voice" |
| [Nunito](https://github.com/googlefonts/nunito) | Vernon Adams, Cyreal | SIL Open Font License 1.1 | Interface text |
| [Caveat](https://github.com/googlefonts/caveat) | Impallari Type | SIL Open Font License 1.1 | Handwritten objective line |

Files and license texts: `godot/assets/fonts/`. Downloaded from the [Google Fonts repository](https://github.com/google/fonts).

## Sound and music

| Asset | Author | License | Notes |
|---|---|---|---|
| Sound effects, ambient loops, adaptive music layers, flame/hum/breath loops, footsteps, interface sounds | Maze of Me (synthesized by `tools/make_sfx.py`) | Project license | Generated from scratch, no samples |
| Title theme (`main_music.mp3`) | Provided by the project owner | **To confirm** | Was already in the repository; its source and license aren't recorded |
| Your songs | Your Spotify listening, fetched from YouTube on your computer | Not redistributed | Played only on your machine, never stored in the repo |

## Voices

| Asset | Author | License | Notes |
|---|---|---|---|
| Kokoro-82M voice model | [hexgrad](https://huggingface.co/hexgrad/Kokoro-82M) | Apache 2.0 | Downloaded on first start into `models/kokoro/` |
| kokoro-onnx | [thewh1teagle](https://github.com/thewh1teagle/kokoro-onnx) | MIT | ONNX runtime wrapper and model files |

## AI models (not distributed with the game)

| Model | License | Notes |
|---|---|---|
| qwen3:8b (via Ollama) | Apache 2.0 | Recommended story model |
| gemma3:4b (via Ollama) | Gemma Terms of Use | For smaller GPUs |

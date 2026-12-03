# Third-party software and assets

AexoEdits itself: © AexoLabs. This file lists what it uses and under which licence. Nothing here asks for credit in
the videos you make.

## Shipped with the app (starter pack, `tools/starter.py pack`)

| What | Licence | Notes |
|---|---|---|
| Starter sound effects (`Assets/sfx/starter`, 24 sounds) | CC0 1.0 | Synthesised by AexoEdits (`tools/starter.py`) |
| Starter music beds (`Assets/music/starter`, 5 tracks) | CC0 1.0 | Synthesised by AexoEdits; no attribution, no Content ID |
| CC0 packs added with `starter.py cc0` (`Assets/sfx/cc0/<pack>`) | CC0 1.0 | e.g. Kenney (kenney.nl), credit optional; each folder keeps its `LICENSE.txt` |
| Archivo, Nunito, Playfair Display fonts | SIL Open Font License 1.1 | Licence file in each font folder |
| Permanent Marker font | Apache 2.0 | Licence file in its folder |
| General profile (`Styles/profiles/General`: guide, settings, learned defaults) | © AexoLabs | Pacing numbers generalised from approved shorts; no client content |

Your own library (anything you import in Settings -> Assets) never goes into the starter pack: only catalog rows
marked `ships` do.

## Installed by `setup.ps1` (not bundled)

| What | Licence |
|---|---|
| ffmpeg (winget `Gyan.FFmpeg`, a GPL build) | GPL 3 / LGPL 2.1; run as a separate program |
| Ollama | MIT |
| Node.js | MIT |
| uv | MIT / Apache 2.0 |
| Python packages: faster-whisper, ctranslate2, fastapi | MIT |
| numpy, psutil, uvicorn | BSD 3-Clause |
| auto-editor | Unlicense |
| nvidia-cublas-cu12, nvidia-cudnn-cu12 (NVIDIA GPUs only) | NVIDIA proprietary licence (free; installed from PyPI on your PC) |

## App (`app/`)

React, React DOM, Electron, Vite: MIT. lucide-react: ISC. Manrope and JetBrains Mono (UI fonts): OFL 1.1.

## Local AI models (downloaded on your PC, never bundled)

| Model | Licence | Used for |
|---|---|---|
| Whisper large-v3-turbo (via faster-whisper) | MIT | Speech to text, word timestamps |
| qwen3.5:4b (Ollama) | Apache 2.0 (check the model card) | Titles, hooks, the instruction box |
| gemma3:4b (Ollama) | Gemma Terms of Use | Frame descriptions for the planner |

Everything runs on your PC. No footage, audio or frames are sent anywhere.

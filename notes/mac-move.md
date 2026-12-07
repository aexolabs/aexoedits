# Moving AexoEdits to a Mac (written 2026-11-19, stage 9)

Everything that matters is files in this folder, so the move is: copy the folder, install the free tools, rebuild two
environments. Nothing to export or convert.

## 1. Copy
Copy the whole project folder (e.g. to `~/AexoEdits`). It carries the pipeline, the app, the knowledge (Styles,
studies, tags, LESSONS, notes, plans), the asset library and the alerts topic. You can skip `venv\`, `app\node_modules\`,
`app\dist\` and `.pipeline\previews\` (they are rebuilt below) to save space.

## 2. Install (all free)
- Homebrew, then `brew install ffmpeg uv node`
- Ollama (ollama.com app), then `ollama pull gemma3:4b` and `ollama pull qwen3.5:4b` (about 3.3 + 3.4 GB)
- Tailscale (App Store), signed in with the same account
- Adobe apps as you have them

## 3. Rebuild
```
cd ~/AexoEdits
uv venv venv --python 3.11
uv pip install -r requirements.txt          # the NVIDIA lines are skipped on a Mac
cd app && npm install && npm run build && cd ..
venv/bin/python tools/pipeline.py test
venv/bin/python tools/study.py test
venv/bin/python tools/luts.py               # LUTs are regenerated (same files)
```
Start the app with `app/node_modules/.bin/electron app` (or make an Automator/Dock shortcut to it).

## 4. Phone again
```
tailscale serve --bg http://127.0.0.1:8766
venv/bin/python tools/pipeline.py phone setup     # keeps your alerts topic, updates the private address
venv/bin/python tools/pipeline.py phone test
```
On the iPhone, remove the old Home Screen icon and add the new address the same way.

## What changes on a Mac (handled in code)
| | Windows PC | Mac |
|---|---|---|
| video encoding | NVENC (NVIDIA GPU) | VideoToolbox (Apple GPU) |
| whisper | CUDA, float16 | CPU, int8 (slower, same words) |
| local models | CUDA | Metal (Ollama does this itself) |
| deleted renders | Recycle Bin | Trash |
| "Show in folder" | Explorer | Finder |
| Adobe check | .exe names | app names |
| GPU readouts | nvidia-smi | not shown (no NVIDIA tool) |

## Paths
Plans store footage relative to the project; project files inside plans use `@/...` (e.g. the end card), so nothing
points at `D:\`. CLAUDE.md and older notes mention a `D:\` code folder and `venv\Scripts\python.exe`: read those as
`~/AexoEdits` and `venv/bin/python` on the Mac.

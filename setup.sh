#!/usr/bin/env bash
# AexoEdits setup for macOS (run from source; there is no Mac installer). Free tools only, via Homebrew.
#   bash setup.sh            # everything
#   bash setup.sh --no-models  # skip the local AI models for now
# It asks before every large download. Safe to run again: finished steps are skipped.
set -euo pipefail
cd "$(dirname "$0")"
root=$(pwd)
repo="aexolabs/aexoedits"  # GitHub repo whose Releases hold the starter pack
ask() { read -r -p "$1 [y/N] " a; [[ "$a" =~ ^(y|yes)$ ]]; }
step() { printf '\n== %s\n' "$1"; }

step "Tools (ffmpeg, uv, Node.js, Ollama)"
command -v brew >/dev/null || { echo "Homebrew is needed: https://brew.sh"; exit 1; }
for t in ffmpeg uv node; do command -v "$t" >/dev/null || { ask "Install $t with Homebrew?" && brew install "$t"; }; done
command -v ollama >/dev/null || { ask "Install Ollama (runs the local AI models)?" && brew install --cask ollama; }

step "Python environment"
[ -x venv/bin/python ] || uv venv venv --python 3.11
uv pip install --python venv/bin/python -r requirements.txt
echo "Speech-to-text runs on the CPU (int8) on a Mac."

step "Local models"
if [[ "${1:-}" == "--no-models" ]]; then echo "skipped: run this again later for the models"
else
  have=$(ollama list 2>/dev/null || true)
  for m in "qwen3.5:4b|3.4 GB|titles, hooks, the instruction box" "gemma3:4b|3.3 GB|describes footage frames for the planner"; do
    IFS='|' read -r n s w <<<"$m"
    if grep -q "$n" <<<"$have"; then echo "ok: $n"; continue; fi
    [[ "$n" == gemma* ]] && echo "Gemma models come with Google's Gemma Terms of Use: https://ai.google.dev/gemma/terms"
    ask "Download $n ($s, $w)?" && ollama pull "$n"
  done
  echo "Speech-to-text (whisper large-v3-turbo, about 1.6 GB) downloads on the first transcription."
fi

step "Starter pack (sounds, music, fonts: all free, no attribution)"
work=$(venv/bin/python -c "import sys; sys.path.insert(0, 'tools'); import paths; print(paths.WORK)")
echo "work folder: $work"
pack=$(ls AexoEdits-starter-pack*.zip 2>/dev/null | head -1 || true)
if [ -z "$pack" ] && [ ! -d "$work/Assets/fonts/Archivo" ] && ask "Download the starter pack (about 30 MB) from GitHub?"; then
  pack="${TMPDIR:-/tmp}/AexoEdits-starter-pack.zip"
  curl -fL "https://github.com/$repo/releases/latest/download/AexoEdits-starter-pack.zip" -o "$pack"
fi
if [ -n "$pack" ]; then
  venv/bin/python -I -c "import sys, zipfile, pathlib; d = pathlib.Path(sys.argv[2]).resolve(); z = zipfile.ZipFile(sys.argv[1]); bad = [n for n in z.namelist() if not (d / n).resolve().is_relative_to(d)]; assert not bad, bad; z.extractall(d)" "$pack" "$work"
  echo "unpacked $pack"
fi
[ -d "$work/Assets/sfx/starter" ] || venv/bin/python tools/starter.py build
venv/bin/python tools/catalog.py

step "App"
(cd app && npm install && npm run build)

step "Check"
venv/bin/python tools/pipeline.py test
printf '\nDone. Start AexoEdits with:  cd app && npx electron .\n'

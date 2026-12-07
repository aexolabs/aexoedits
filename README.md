# AexoEdits

A free, local clipping studio by Aexo Labs: drop a video or footage in, get captioned 9:16 shorts out.

Free local tools do the heavy lifting: ffmpeg, Whisper and small local models. Claude (or any coordinator agent) only
directs, reading text only (transcripts, measurements, notes). The editor is the quality assessor: reviews, leaves notes,
approves, edits in the app's editor or by hand in Premiere / After Effects. Client footage, frames and audio never leave the PC.

Free and open source (MIT). Guides for users (install, getting started, updating, uninstall, troubleshooting):
[`docs/`](docs/README.md). What changed in each version: [`CHANGELOG.md`](CHANGELOG.md). Want to help:
[`CONTRIBUTING.md`](CONTRIBUTING.md). How to
version and publish it: [Releases](#releases) below.

---

## What it does

| Area | What you get |
|---|---|
| **Pipeline** | Footage folder → Whisper transcripts with word timings + concept map → the local planner writes `edit.json` from what you approved before → the **cut** renders (4:3 picture on a 9:16 canvas, voice levelled) → you approve it → the **finish** adds captions and titles in the black bars, transitions, sound hits, music, ambience, swear bleeps → you approve → final file + YouTube text. |
| **Profiles + guide** | One profile per type of work (a client, a channel, a format) with its look, licence rule and a guide log (`style/guide.md`): your rules per section plus lines learned from approvals and hand edits. The planner, the local model and any coordinator agent follow it. A **General** profile ships with the app. |
| **Learning** | `learn` keeps the numbers of every approved short (length, holds, talk share, sounds, music, titles) and your habits from the editor (a choice made on 2+ videos); new plans start from both, and the guide gets them as plain lines. |
| **Drop zone** | Drop one long video (up to 7 moment shorts), one short video (opens in the editor with captions) or a folder of clips and photos (one planned short). |
| **Starter pack** | 24 sound effects and 5 music beds made by the app itself (CC0, no attribution), open-licence fonts; add your own sounds, music and fonts with a licence each. |
| **Long videos** | Up to 7 moments per long video, rated 0-100 on hook, payoff, energy, emotion, standalone and pace (reasons in words); each becomes its own short with jump cuts. |
| **Editor** | Upload a video and say what to do ("bounce captions, a watermark top right, clip it to 30 s, swap the sound at 0:12 for a cash register"); or edit the layers by hand: Video, Captions, Titles, VFX, SFX, Music, with cut / copy / duplicate / delete, keyframes, a sound picker, live proxy preview, undo. |
| **Queue** | One GPU job at a time, reorder / pause / schedule overnight / retry; waits while Premiere or After Effects is open; size-based time estimates. |
| **Desktop app** | Electron window + tray: Home (what needs you, what's next, what's done), Work (video cards, long videos), video review, Editor, Queue, Library, System. Scales from 11" laptops to 32" screens; on very wide screens any page can be pinned beside the open tab. |
| **Review** | Single / flip / side-by-side player, J/K/L and frame steps, in/out, timestamped notes, draw on a frame (the local vision model turns the drawing into text), footage viewer to ask for a clip in or out, approved versions lock. |
| **Phone** | The same app as an installable web app on the iPhone, over Tailscale (private, encrypted). Push alerts (ntfy) with Watch / Approve / Retry buttons. |
| **Library** | Asset catalog with two licence modes (client-safe / personal), sound previews, fonts with live previews, import with a licence, approve-first downloader with a data counter. |
| **Adobe** | Each version exports a Premiere XML timeline, an SRT and an After Effects titles script; a hand edit comes back as a measured new version. |

---

## How it fits together

```
 iPhone (web app) ──Tailscale HTTPS, owner only──┐
                                                  ▼
 Electron app ───────────────► engine  tools/engine.py   FastAPI on 127.0.0.1:8766, serves app/dist
                                  │       tools/core.py     videos, notes, queue, jobs, system
                                  ▼
                       queue worker  tools/pipeline.py   prep · map · plan · render · cut · finalize · clip · ingest · phone
                                  │       tools/planner.py  learn + plan (no Claude needed)
                                  │       tools/clipper.py  long video -> rated moments
                                  │       tools/editops.py  editor ops + plain-word instructions
                                  │       tools/adobe.py    Premiere XML / SRT / AE script
                                  ▼
              ffmpeg (NVENC) · faster-whisper (CUDA) · Ollama: gemma3:4b (vision), qwen3.5:4b (text)

 Claude (Claude app) ── reads text files, directs; the user approves
```

Files are the source of truth (JSON, JSONL, Markdown). The app and the index are views over them, so the whole project
moves to another machine by copying the folder.

---

## Folders

```
tools/            pipeline.py (CLI + queue), engine.py (API), core.py (shared data), planner.py, clipper.py, editops.py,
                  adobe.py, catalog.py, sectest.py (security checks), digest.py, words.py
app/              React 19 + TypeScript + Vite screens (src/), Electron shell (electron/), scripts/ (icons, screenshots)
Styles/           techniques/*.md (technique notes), profiles/General (the shipped profile)
notes/            app spec, design rules, Mac move guide, research
<Profile>/        per profile (a type of work): edits/<video>/edit.json, renders/, notes/<video>.jsonl, style/ (profile.json, guide.md, learned.json)
Assets/           every editing asset (music, sfx, vfx, templates, LUTs, fonts, brand) + catalog.csv, licenses.json,
                  README.md (not in git); Assets.zip = the same tree in one file
LESSONS.md        every mistake made so far, its rule and whether render enforces it
CLAUDE.md         the coordinator's handbook (rules, formats, decisions)
CHANGELOG.md      what changed in each version
.pipeline/        local state: queue, jobs, phone settings, logs (not in git)
```

---

## Requirements

- Windows 10 or 11, 16 GB RAM (32 GB for long videos), about 20 GB free.
- An NVIDIA GPU with 6 GB is recommended (speech-to-text and encoding on the GPU); without one it runs on the CPU, slower.
- Everything else is free and installed by `setup.ps1`: ffmpeg, uv (Python 3.11), Node.js, Ollama, the local models
  (qwen3.5:4b 3.4 GB, gemma3:4b 3.3 GB, Whisper large-v3-turbo 1.6 GB). Licences: [`THIRD_PARTY.md`](THIRD_PARTY.md).

## Install (Windows)

Download `AexoEdits-Setup-<version>.exe` from [Releases](https://github.com/aexolabs/aexoedits/releases). It is not
code-signed (this is a free project), so Windows SmartScreen warns: **More info -> Run anyway**, after checking the
file against `SHA256SUMS.txt`. On first start a setup window installs the free tools and models (it asks before each
download), then the app opens.

## Setup from source (Windows)

Free tools only. Nothing is installed as admin. One step:

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

It asks before each large download, skips what is already there, puts the starter pack zip next to it in place
(or makes the sounds and music itself), makes a General profile and runs the self-tests. By hand:

1. Install ffmpeg (`winget install Gyan.FFmpeg`), Node.js, [uv](https://docs.astral.sh/uv/), Ollama, git.
2. Python environment:
   ```powershell
   uv venv venv --python 3.11
   uv pip install -r requirements.txt
   ```
3. Local models: `ollama pull gemma3:4b` and `ollama pull qwen3.5:4b` (about 3.3 + 3.4 GB). Whisper `large-v3-turbo`
   downloads on first use.
4. App:
   ```powershell
   cd app; npm install; npm run build; cd ..
   ```
5. Start: the "AexoEdits" desktop shortcut, or `app\node_modules\electron\dist\electron.exe app`. The app starts the
   engine itself.
6. Phone (optional): install Tailscale on the PC and the iPhone (same account), then
   `venv\Scripts\python.exe tools\pipeline.py phone setup` and `... phone test`. Open the private address on the iPhone
   and add it to the Home Screen. The app switches the phone address on at start and off when you quit.

## Setup from source (Mac)

No installer: run `bash setup.sh` (Homebrew installs ffmpeg, uv, Node.js and Ollama; it asks first), then
`cd app && npx electron .`. Encoding uses VideoToolbox, Whisper runs on the CPU, deleted files go to the Trash.

---

## Everyday commands

Run from the project folder with `venv\Scripts\python.exe tools\pipeline.py …`:

| Command | Does |
|---|---|
| `prep "<footage folder>" <Client>` | transcribe every clip, build the concept map, write `clips.md` |
| `render <Client>\edits\<video>` | validate and render the plan as the next version |
| `queue render <dir> [<dir>…]` | the same through the queue (use this for batches; `queue --at 02:00 …` schedules) |
| `finalize <dir> <N>` | approved version → final upload file, titles, source folder marked done |
| `clip <video> <Client>` | long video -> up to 7 rated moment shorts, their cuts queued |
| `plan <dir>` / `learn` | the local planner writes edit.json / learns from approved edits |
| `ingest <video> <Client>` | a video into the editor (normally from the app's Editor upload) |
| `stems <dir>` | level of every mix input on the timeline (first stop when audio sounds off) |
| `phone setup` / `phone test` | alerts and the private phone address |
| `test` | self-checks (also `tools\adobe.py test`); `tools\sectest.py` = security checks against the running engine |

A note that starts with "approved" finalizes that version. Approved versions are locked until a newer note reopens them.

---

## Security and privacy

- **Local only.** The engine and Ollama listen on `127.0.0.1`; nothing is reachable from the Wi-Fi or the internet.
- **Phone access** goes through `tailscale serve` (WireGuard-encrypted, HTTPS, tailnet only; Funnel is off). The engine
  accepts only this PC's own tailnet name and only the owner's Tailscale login; every other device or user gets 403.
- **Host check.** Requests under any other host name are refused (blocks DNS-rebinding pages). Requests that change
  something must come from the app's own origin.
- **Files.** `/f/` serves only files inside the project and never `.pipeline`, `.git`, `venv` or `node_modules`.
  Uploads are type-checked, size-capped and never overwrite. The downloader refuses private and local addresses.
- **Alerts** are generic ("Render done"), never client names or content; their buttons only work on your own devices.
- **Client media never leaves the PC**: not to Claude (it reads text), not to git (allowlist `.gitignore`), not to any
  cloud service. Local models do all vision work.
- **Repos:** two private GitHub repos: `aexoedits` (this code, no client media) and `aexoedits-work` (per-client plans and
  notes, no media, transcripts or frame captions). Commits are automatic per render/approval; pushes only on request.

---

## Releases

The public repo is [aexolabs/aexoedits](https://github.com/aexolabs/aexoedits). Versions follow
[semver](https://semver.org): **major** = a plan format old plans can't render; **minor** = new features; **patch** =
fixes. The version lives in `app/package.json` and the top of `CHANGELOG.md`.

To publish a version:

1. CI is green on `main` (`.github/workflows/ci.yml`: self-checks, security checks, app build).
2. Move the "Unreleased" notes in `CHANGELOG.md` under the new version and date, set `"version"` in `app/package.json`,
   commit.
3. Tag and push: `git tag -a v0.3.0 -m "v0.3.0"; git push origin main --follow-tags`. The Release workflow builds the
   unsigned Windows installer, attaches it with `SHA256SUMS.txt` and a build attestation to a GitHub release.
4. Attach the starter pack once per release (setup downloads it from the latest release):
   `venv\Scripts\python.exe tools\starter.py pack`, then
   `gh release upload v0.3.0 dist\AexoEdits-starter-pack.zip`.

Check a download: compare `Get-FileHash AexoEdits-Setup-*.exe` with `SHA256SUMS.txt`, or
`gh attestation verify AexoEdits-Setup-0.3.0.exe -R aexolabs/aexoedits`.

---

## Design

v3 "Volt": slate neutrals with one signature lime (`#D6F35A`), 60-30-10 colour, borderless large-radius cards, hatched
progress, Dieter Rams' "as little design as possible". Rules: `notes/design.md`. Screenshots of every page (PC and
phone): `app\node_modules\electron\dist\electron.exe app\scripts\shots.cjs`.

---

## Licences

- This code: © AexoLabs, all rights reserved.
- Assets keep their own licences (`Assets/README.md`, `Assets/licenses.json`); client work uses client-safe assets only.
- The starter pack (our sounds and music, CC0 packs, open fonts) and everything the app installs: [`THIRD_PARTY.md`](THIRD_PARTY.md).
- Coordinator agents working in the folder: [`AGENTS.md`](AGENTS.md).

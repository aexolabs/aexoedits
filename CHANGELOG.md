# Changelog

All notable changes to AexoEdits. Versions follow [semver](https://semver.org); dates are when the version was cut.

## Unreleased

- **Guides:** `docs/` for users: install (SmartScreen + checksum), getting started, updating, uninstall,
  troubleshooting. `CONTRIBUTING.md` and issue forms (bug, idea; security goes to private reporting).

## 0.3.0 (2026-12-02)

First public release: free and open source (MIT) under Aexo Labs.

- **Ship (audit batch 6):** Windows installer (electron-builder, per-user, unsigned) built by the Release workflow on a
  version tag, published to GitHub Releases with `SHA256SUMS.txt` and a build attestation; on first start an installed
  copy runs `setup.ps1 -Installed` in a window and opens by itself when done. `setup.ps1` puts the starter pack in the
  work folder and can fetch it from the latest release; Node.js only when run from source. `setup.sh` for running
  from source on a Mac. `PRIVACY.md` (what leaves the computer, only when you turn it on); Library -> Docs shows
  Privacy, Licences and Changes; setup shows the Gemma terms before that download. A portable ffmpeg in `<app>/bin`
  wins over the system one. The editor previews the profile's own logo. Client names removed from the shared code and
  tests (sectest aims at your newest video; the Adobe check exports into a temp folder, never next to real renders).
  `tools/export_public.py` copies the code for the public repo without private files or history.

- **Tests and hardening (audit batch 5):** GitHub Actions CI (`.github/workflows/ci.yml`): self-checks, catalog,
  Adobe export, ~75 security checks against a test engine on an empty work folder, and the app build — Linux on every
  push, Windows and macOS on pull requests. Checks that need the owner's own videos skip themselves on a fresh
  install. The video list caches each video until one of its files changes. The engine sends a Content-Security-Policy
  and nosniff; the desktop shell refuses page permission prompts (except copy and full-screen) and opens only http(s)
  links outside the app. Licences, downloads, profiles list, phone settings, plans and learned defaults are written
  atomically; the asset catalog is swapped in whole.

- **UI/UX (audit batch 4):** Approve cut / Approve final buttons and Apply notes (the local model turns notes into plan
  changes, then the next version renders) on the review page, with a sticky Add note / Approve bar on the phone;
  a first-run screen (profile, a check of this PC from `/api/health`, drop zone); one next step on every video card;
  one colour per stage ("Needs changes" replaces "Claude is on it"); faint text passes contrast; buttons follow the
  two-word rule; Docs moved from the sidebar to Library; counter tiles only on Home (counts in the filter tabs,
  hardware on Queue); errors stay until closed; disabled buttons look disabled; the status dock hides when idle;
  phone: no tab strip (Back instead), no bottom nav on review, 44 px targets, one-line greeting; Settings: phone
  Set up button, Restart engine, optional AI coordinator status (off for new installs); no client names in the UI.

- **Work folder apart from the app (audit batch 3):** `tools/paths.py` — code in the app folder, work (profiles,
  Assets, niches.json, .pipeline) in the work folder: `$AEXO_WORK`, then `<config>/AexoEdits/work.txt`
  (Settings -> Paths -> Change folder), then the app folder when it already holds a profile (older installs keep
  working unchanged), then `Documents/AexoEdits`. The desktop shell follows the same order. Profiles get
  `"language"` (whisper language or "auto") and `"mark_done"`; the default YouTube template has no channel tags;
  HEIC photos are converted to JPG on upload (or refused with how to fix it); `digest.py`/`words.py` take the
  profile; no client names in reserved names, catalog rules or the titles file.

- **Bugs (audit batch 2):** undo respects the approval lock and writes the recut note; re-approval sends old finals
  to the Recycle Bin; only a note that is just "approved" (or the Approve button, `approve: true`) approves;
  interrupted uploads leave no `.part` file and answer 400, hand edits claim their version first and are capped at
  8 GB; queue.json is written atomically (`write_json`) and its lock is only broken when its owner is gone; a job
  that runs past 6 h (`AEXO_JOB_TIMEOUT`) is stopped with its children; the downloader re-checks every redirect;
  After Effects titles are JS-escaped and use the profile's colour and font; on-screen text with `%` renders as
  typed; `/api/doc` never reads dot folders; finalize renames the footage folder only when the profile sets
  `"mark_done": true` and then fixes every plan that uses it; the phone owner is the PC's Tailscale account, never
  the first login seen; the app and the dashboard follow `AEXO_ENGINE_PORT`; only our own Ollama models are unloaded.

- **Release blockers (audit batch 1):** a clean install makes a General profile on first start (setup no longer
  skips it when niches.json lists profiles that aren't there); renders use x264 on PCs without an NVIDIA driver;
  finalize numbers footage without `IMG_` names after the other finals instead of crashing; the engine only trusts
  vite's port 5173 when `AEXO_DEV` is set; GETs from other sites (including other localhost ports) are refused,
  so no page can embed or probe your files; no Windows-only flags on Mac/Linux; Recycle Bin paths with `'` work;
  MIT licence; the taskbar button and pin use the AexoEdits icon.

- **Profiles** (were Clients): one per type of work. `<Profile>/style/profile.json` holds its look, licence rule,
  YouTube template and moment rules (`tools/profiles.py`); the client-specific code (orange captions, brewery frame
  prompt, city tags, channel name) moved into the client's profile. New profiles start from the shipped **General** profile
  (`Styles/profiles/General`: guide, settings, generalised learned defaults), so a fresh install plans its first short
  with no approvals yet.
- **Guide log** per profile (`style/guide.md`, sections pacing, captions, titles, moments, bleeps, sfx, music,
  YouTube text): the user's rules as plain lines plus learned lines that `learn` rewrites from approvals and hand
  edits. The instruction box sends the local model the sections a request touches; YouTube text follows its section;
  any coordinator agent reads it (`AGENTS.md`). Edit it in Settings -> Profiles -> Guide.
- **Starter pack** that can ship: 24 sound effects and 5 music beds synthesised by `tools/starter.py` (CC0, ours, no
  downloads), OFL/Apache fonts; `starter.py pack` zips only catalog rows marked `ships` plus licences; `starter.py cc0`
  adds a downloaded CC0 pack: Kenney interface, impact, UI, digital and music-jingle packs (431 sounds) are in. Catalog column for the client-safe flag renamed `safe`; new column `ships`.
- **Drop zone** on Home and in the Editor: one long video -> up to 7 moment shorts; one short video -> the editor;
  several clips/photos or a folder -> one planned short (`/api/footage/upload` + `/api/footage/prep`).
- `setup.ps1`: one free setup (checks the PC, installs ffmpeg/uv/Node/Ollama with winget after asking, the venv, the
  models after asking, the starter pack, a General profile, builds the app, runs the self-tests). `THIRD_PARTY.md`.
- Fix: music fades in over 0.3 s, so a track that starts on a hit no longer slips past the limiter (peak -0.3 -> -1.8 dB).
- `sectest.py`: 199 checks (footage uploads, prep, guide read/save).

## 0.2.1 (2026-11-21): security

- Electron 36.4 -> 45.2.3 (36 was out of support; `npm audit` flagged high-severity Electron and extract-zip
  advisories, now 0 vulnerabilities). Tested: the desktop shortcut starts the app, the app starts the engine, phone
  access switches on, the offscreen screenshot script renders every page; no code changes were needed.
- Catalog skips `_docs` folders (pack readmes and album art were listed as sound effects).
- Screenshot script covers the Editor and Settings pages.

## 0.2.0 (2026-11-21): clipping only

**Direction.** AexoEdits is now a clipping studio: the local tools do the work, Claude only directs, the user judges.

Added
- Every short renders as 1080x1920 with the 4:3 picture centred; finals are byte copies of the approved render.
- Two approvals: the cut (picture + voice), then the finish (captions and titles in the black bars, transitions, sound
  hits, music, ambience) on the locked cut; a "recut" note reopens it.
- The local planner (`plan`) and learning (`learn`) from approved shorts and from hand edits in the editor; `prep` plans
  and queues the cut by itself. Leave-one-out on 14 shorts: lengths 14.9 s off the approved vs 23.1 s for first versions.
- Long videos to shorts (`clip`): every good moment, at most 7, rated 0-100 on six readable signals, jump cuts.
- The editor: upload + plain-word instructions (local qwen -> checked operations), layers (Video, Captions, Titles, VFX,
  SFX, Music), cut/copy/paste/duplicate/delete, zoom/volume/music keyframes, watermarks, caption styles (pop, bounce,
  slide, karaoke, plain), sound picker by description, live proxy preview, undo/redo.
- Swearing: only the word is muted with a beep over it; captions keep the first letter.
- Editor: sound/music previews start at once (15 s snippets) with play/stop; Stop on the transport (Esc); library fonts
  for text and titles (client-safe only on client work); Quick save (Ctrl+S) and Save as (Ctrl+Shift+S); Renders and
  Project folder buttons; redo with Ctrl+Y; proxies made in the background when a project opens.
- Settings (was System): manage clients (add, rename, remove to the Recycle Bin) and assets (client-safe or not,
  remove, add with a licence); every saved path listed with Open/Copy.
- `tools/sectest.py`: 172 security checks against the running engine (refusals only; `AEXO_ENGINE_PORT` tests a
  second engine beside the app).
- Assets reorganised into one tree (`Assets/`, `Assets/README.md`), copied to the laptop folder as it is; 1,455 bundle
  sounds sorted by type.

Removed
- SaaS / motion-graphics replicas (Remotion), the reference-study style groups, deep study and its models, auto-tuning,
  style match, Knowledge + Chat, the LUT tab; torch and the deep-study Python packages (venv 6.8 -> 2.3 GB).

Fixed
- Security: `..` passed the name check, so a note could be written outside the project; names are now strict.
- Plans saved from the app can't read files outside the footage, the library or the project, nor app state.
- Vite 6.3.5 -> 6.4.6 (development-server advisories).

## 0.1.0 (2026-11-19)

The first AexoEdits app: engine + desktop shell, queue, review player with notes and drawings, phone access over
Tailscale with alerts, library, Adobe round trip, GitHub repos (stages 0-9 of `notes/aexoedits-spec.md`).

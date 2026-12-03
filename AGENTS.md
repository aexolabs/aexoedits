# Working in AexoEdits as a coordinator agent

You (Claude Code, Codex or any agent with a shell in this folder) direct; the local tools do the heavy work; the
user judges every result. Read text only: transcripts, `map.md`, plans, notes, metrics. Never send footage, frames or
audio to a cloud model.

## Read first, for the profile you work on
1. `<Profile>/style/guide.md`: the guide log. Follow it closely. Plain lines are the user's rules; lines between
   the `learned` markers come from approved videos and hand edits (`pipeline.py learn` rewrites only those).
2. `<Profile>/style/profile.json`: look (accent, fonts), licences (`free_only`), YouTube template, moment rules.
3. `LESSONS.md`: every past mistake and the rule that prevents it.
4. The video's notes: `<Profile>/notes/<video>.jsonl`. Read every note on the latest version before changing a plan.

## Do things through the same tools the app uses
- `venv\Scripts\python.exe tools\pipeline.py queue status | pause | resume | <cmd> ...` (one queue, one worker; the
  app shows your jobs). Commands: `prep <footage> <Profile>`, `clip <video> <Profile>`, `ingest <video> <Profile>`,
  `plan <edit dir> [--force]`, `render <edit dir>`, `cut <edit dir> <N>`, `finalize <edit dir> <N>`, `learn [Profile]`.
- The engine API on http://127.0.0.1:8766 (`/api/edit/<profile>/<video>/ops` takes the editor's op list, checked
  like a button press; `/api/profile/<profile>/guide` reads and saves the guide).
- Edit `edit.json` only in its documented format (`EDIT_FORMAT` at the top of `tools/pipeline.py`); `render`
  validates every plan and refuses unsafe ones.

## When the user's notes teach something new
Add the rule to the profile's `guide.md` (under the right heading, as a plain line) and, if it is a mistake that
could happen again, to `LESSONS.md` with how it is enforced. The next plan then gets it right first time.

## Never
Delete assets or work (removals go to the Recycle Bin), push to git, or download anything without the user's yes.
Put words on screen the user didn't give you.

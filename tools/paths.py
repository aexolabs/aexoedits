"""Where things live. APP = this code (tools, app, Styles, venv). WORK = the user's work: profiles (footage, plans,
renders, finals), the asset library (Assets/), niches.json and app state (.pipeline/). Kept apart so an update never
touches work and work never lands in the code folder.

WORK is, in order: $AEXO_WORK; the first line of <config>/AexoEdits/work.txt (Settings writes it); the code folder
itself when it already holds a profile (installs from before the split keep working unchanged); ~/Documents/AexoEdits.
app/electron/main.cjs resolves it the same way.
"""
import os, sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent


def config_dir():
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "AexoEdits"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "AexoEdits"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "AexoEdits"


def legacy(app=APP):
    """An install from before the split: a profile folder (one with edits/) sits next to the code."""
    try:
        return any((p / "edits").is_dir() for p in app.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))
    except OSError:
        return False


def work_dir():
    if os.environ.get("AEXO_WORK"):
        return Path(os.environ["AEXO_WORK"]).expanduser().resolve()
    try:
        line = (config_dir() / "work.txt").read_text(encoding="utf-8").strip().splitlines()[0].strip()
        if line:
            return Path(line).expanduser().resolve()
    except (OSError, IndexError):
        pass
    if legacy():
        return APP
    d = Path.home() / "Documents" / "AexoEdits"
    try:  # remember it, so the desktop shell (and a later change of Documents) agree on one folder
        set_work_dir(d)
    except OSError:
        pass
    return d


def set_work_dir(p):
    """Remember the work folder (Settings -> Paths). Takes effect when the engine restarts."""
    config_dir().mkdir(parents=True, exist_ok=True)
    (config_dir() / "work.txt").write_text(str(Path(p).expanduser().resolve()) + "\n", encoding="utf-8")


WORK = work_dir()
WORK.mkdir(parents=True, exist_ok=True)


def selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        assert not legacy(t)
        (t / "General" / "edits").mkdir(parents=True)
        assert legacy(t)


if __name__ == "__main__":
    selftest()
    print(f"app: {APP}\nwork: {WORK}")

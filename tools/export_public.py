"""Copy the code to a fresh folder for the public repo: committed files only, minus private ones, no git history.

  python tools/export_public.py <dest folder> [<words file>]

<words file>: one private word per line (client names, places); any file that still contains one is listed and the
export stops. Nothing is pushed: check the folder, then push it yourself.
"""
import re, shutil, subprocess, sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
# the owner's own notes and data: kept in the private repo only
PRIVATE = {"CLAUDE.md", "LESSONS.md", "niches.json", "notes/aexoedits-spec.md"}
PRIVATE_DIRS = ("graphify-out/",)


def public_files():
    out = subprocess.run(["git", "ls-files"], cwd=APP, capture_output=True, text=True, check=True).stdout.splitlines()
    return [f for f in out if f not in PRIVATE and not f.startswith(PRIVATE_DIRS)]


def main(dest, words_file=None):
    dest = Path(dest).resolve()
    if dest.is_relative_to(APP) or (dest.exists() and any(dest.iterdir())):
        sys.exit(f"{dest}: use an empty folder outside the app")
    files = public_files()
    if words_file:
        words = [w.strip() for w in Path(words_file).read_text(encoding="utf-8").splitlines() if w.strip()]
        pat = re.compile("|".join(map(re.escape, words)), re.I)
        hits = [f"{f}: {m.group(0)}" for f in files for m in [pat.search((APP / f).read_text(encoding="utf-8", errors="ignore"))] if m]
        if hits:
            sys.exit("private words still in:\n  " + "\n  ".join(hits))
    for f in files:
        (dest / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(APP / f, dest / f)
    print(f"{len(files)} files -> {dest}")


if __name__ == "__main__":
    assert "CLAUDE.md" not in public_files() and "tools/pipeline.py" in public_files()
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(*sys.argv[1:3])

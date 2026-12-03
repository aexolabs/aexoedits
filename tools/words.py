"""Word timings with natural pauses marked, for pacing talk and inserts (LESSONS L21).
Usage: venv\\Scripts\\python.exe tools\\words.py <Profile> <edit-slug> <clip> [from to]
Pauses >= 1.2 s are shown as  ||1.6s||  : good places to cut away to b-roll."""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import WORK as ROOT  # noqa: E402
prof, slug, clip = sys.argv[1], sys.argv[2], sys.argv[3]
a, b = (float(sys.argv[4]), float(sys.argv[5])) if len(sys.argv) > 5 else (0, 1e9)
t = json.loads((ROOT / prof / "edits" / slug / "transcripts.json").read_text(encoding="utf-8"))[clip]
words = [w for s in t["segments"] for w in s["words"] if a <= w[0] <= b]
out, prev = [], None
for w in words:
    if prev is not None and w[0] - prev >= 1.2:
        out.append(f"||{w[0] - prev:.1f}s||")
    out.append(f"{w[0]:.2f}:{w[2]}")
    prev = w[1]
print(f"{clip} ({t['sec']:.1f}s): " + " ".join(out))

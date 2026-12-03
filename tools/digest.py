"""Compact planning digest of prepped places (text only): speech with times, clip content, talking flags, photos.
Usage: venv\\Scripts\\python.exe tools\\digest.py <Profile> <edit-slug> [<edit-slug> ...]"""
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import WORK as ROOT  # noqa: E402
TALKING = re.compile(r"talk|convers|speak|chatting", re.I)


def short(s, n=16):
    w = s.split()
    return " ".join(w[:n]) + ("…" if len(w) > n else "")


for slug in sys.argv[2:]:
    ed = ROOT / sys.argv[1] / "edits" / slug
    tr = json.loads((ed / "transcripts.json").read_text(encoding="utf-8"))
    cmap = json.loads((ed / "map.json").read_text(encoding="utf-8"))
    footage = re.search(r"^footage: (.+)$", (ed / "clips.md").read_text(encoding="utf-8"), re.M).group(1)
    print(f"\n######## {slug}  ({footage})")
    for name, t in sorted(tr.items()):
        c = cmap["clips"].get(name, {})
        words = sum(len(s["words"]) for s in t["segments"])
        tag = "SILENT" if c.get("silent") else ("TALK" if t["sec"] and words / t["sec"] >= 1 else "audio")
        print(f"\n# {name} {t['sec']:.1f}s {t['res']} {tag}: {short(c.get('summary', ''), 22)}")
        for s in t["segments"]:
            print(f"  say [{s['start']:.2f}-{s['end']:.2f}] {s['text']}")
        for f in c.get("frames", []):
            flag = " <TALKING?>" if TALKING.search(f["caption"]) else ""
            print(f"  {f['t']:5.1f}s {short(f['caption'])}{flag}")
    for name, p in cmap.get("photos", {}).items():
        print(f"  PHOTO {name}: {short(p['caption'], 20)}")

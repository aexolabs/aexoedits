"""Index Assets into catalog.csv so Claude can pick music/sfx/vfx by text.

Run: venv\\Scripts\\python.exe tools\\catalog.py   (re-run after adding files)
"""
import csv, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import WORK  # noqa: E402
LIB = WORK / "Assets"
OUT = LIB / "catalog.csv"
MEDIA = {".wav", ".mp3", ".aif", ".aiff", ".flac", ".ogg", ".m4a",
         ".mp4", ".mov", ".m4v", ".webm", ".png", ".jpg", ".jpeg", ".cube"}
LICENSES = LIB / "licenses.json"  # per-file records written by imports and approved downloads (they win over the rules)
FFPROBE = shutil.which("ffprobe") or os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\ffprobe.exe")


def tags(rel: Path) -> str:
    """Lowercase words from folders + file name, minus numbers and junk."""
    words = re.split(r"[\\/_\-\s.,()\[\]+&]+", str(rel.with_suffix("")).lower())
    return " ".join(dict.fromkeys(w for w in words if len(w) > 1 and not w.isdigit()))


# First match wins. ok = free, no attribution, no subscription (client-safe). Unknown origin is not ok.
LICENSE_RULES = [
    # the starter pack that ships with the app (tools/starter.py): our own sounds + CC0 / public-domain packs
    (r"^(sfx|music)[\\/]starter", "ships with AexoEdits (own work, CC0)", True),
    (r"^(sfx|music|vfx)[\\/]cc0[\\/]", "ships with AexoEdits (CC0 / public domain)", True),
    # Kenyset pack (a fellow creator, "free everywhere"): a few files look ripped from a game or Apple's iOS, kept out of client work
    (r"^sfx[\\/]kenyset[\\/]_check", "kenyset pack, likely ripped from a game/app (check before client use)", False),
    (r"^sfx[\\/]kenyset", "kenyset pack (free everywhere, per the creator)", True),
    (r"^sfx[\\/]sonniss", "sonniss-gdc (free, no attribution)", True),
    (r"^sfx[\\/]bundles[\\/]_check", "sfx bundle, looks ripped from a game/app/video (check before client use)", False),
    (r"(^|[\\/])ES_", "epidemic sound (subscription)", False),
    (r"(^|[\\/])Artlist", "artlist (subscription)", False),
    (r"^sfx[\\/]bundles", "sfx bundles (cleared by the user, 2026-11-21)", True),
    (r"^photos[\\/]golden-hour", "unsplash (free, no attribution)", True),
    (r"^brand[\\/]", "a profile's own brand files (use only for that profile)", True),
    (r"-\d{5,6}\.mp3$", "pixabay (free, no attribution)", True),
    (r"pngwing", "pngwing (unclear)", False),
    (r"^vfx[\\/]stickers", "emoji/sticker (unclear)", False),
    (r"^music[\\/]yt-audio-library", "youtube audio library (free, no attribution, per the user)", True),
    (r"^luts[\\/]aexo", "own work (AexoEdits grades)", True),
]
# the only folders whose files may ship inside the app; everything else is the user's own library
SHIPS = re.compile(r"^((sfx|music)[\\/]starter|(sfx|music|vfx)[\\/]cc0)[\\/]", re.I)
_records = None


def license_of(rel: Path) -> tuple[str, bool]:
    global _records
    if _records is None:
        try:
            _records = json.loads(LICENSES.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _records = {}
    rec = _records.get(str(rel).replace("\\", "/"))
    if rec:
        return rec.get("license", "recorded"), bool(rec.get("ok"))
    for pattern, name, ok in LICENSE_RULES:
        if re.search(pattern, str(rel), re.I):
            return name, ok
    return "unknown origin", False


def probe(p: Path) -> dict:
    if p.suffix.lower() == ".cube":  # a LUT is text, not media
        return {"sec": "", "res": "", "audio": False, "error": ""}
    r = subprocess.run(creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), args=[FFPROBE, "-v", "error", "-show_entries",
                        "format=duration:stream=codec_type,width,height",
                        "-of", "json", str(p)], capture_output=True, text=True)
    try:
        j = json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        j = {}
    streams = j.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    dur = j.get("format", {}).get("duration")
    return {
        "sec": round(float(dur), 2) if dur not in (None, "N/A") else "",
        "res": f'{v["width"]}x{v["height"]}' if v.get("width") else "",
        "audio": any(s.get("codec_type") == "audio" for s in streams),
        "error": " ".join(r.stderr.split())[:80],  # one line, or the csv row count check breaks
    }


def main():
    LIB.mkdir(parents=True, exist_ok=True)  # a fresh install: an empty library, an empty catalog
    # fonts have their own page; _downloads holds the raw zips the tree was unpacked from
    files = sorted(p for p in LIB.rglob("*") if p.suffix.lower() in MEDIA and p.relative_to(LIB).parts[0] not in ("fonts", "_downloads")
                   and "_docs" not in p.relative_to(LIB).parts)  # _docs: pack readmes and album art, not assets
    # shortcut: no loudness/BPM column (decoding everything is slow); add ebur128 if picking by level matters
    with ThreadPoolExecutor(8) as pool:
        info = list(pool.map(probe, files))
    tmp = OUT.with_name("catalog.csv.part")  # the engine reads it while this runs: swap in whole
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["kind", "category", "tags", "sec", "res", "audio", "license", "safe", "ships", "path", "error"])
        for p, i in zip(files, info):
            rel = p.relative_to(LIB)
            w.writerow([rel.parts[0], rel.parts[1] if len(rel.parts) > 2 else "",
                        tags(rel), i["sec"], i["res"], i["audio"], *license_of(rel), bool(SHIPS.match(str(rel))), str(rel), i["error"]])
    with open(tmp, encoding="utf-8") as f:
        assert len(files) == sum(1 for _ in f) - 1, "row count mismatch"
    tmp.replace(OUT)
    bad = sum(1 for i in info if i["error"])
    print(f"{len(files)} files -> {OUT} ({bad} with probe errors)")


if __name__ == "__main__":
    assert tags(Path("sfx/user/whooshes/03 Grand Hit A.wav")) == "sfx user whooshes grand hit"
    assert license_of(Path(r"sfx\user\ambience-foley\lighting-a-fire-14421.mp3"))[1] is True
    assert license_of(Path(r"sfx\user\whooshes\ES_Whip Whoosh Coax 2 - SFX Producer.mp3"))[1] is False
    assert license_of(Path(r"sfx\user\risers\01 Riser.wav")) == ("unknown origin", False)
    assert license_of(Path(r"sfx\kenyset\pops\pop.mp3"))[1] is True
    assert license_of(Path(r"sfx\bundles\_check\Sharingan.mp3")) == license_of(Path("sfx/bundles/_check/x.mp3"))
    assert license_of(Path(r"sfx\bundles\_check\Sharingan.mp3"))[1] is False
    assert license_of(Path(r"sfx\kenyset\_check\clash-royale-king-cry-123456.mp3"))[1] is False  # beats the pixabay name rule
    assert license_of(Path("sfx/starter/pops/pop.wav"))[1] and SHIPS.match(r"sfx\starter\pops\pop.wav")
    assert SHIPS.match("music/starter/lofi-sunday.mp3") and SHIPS.match("sfx/cc0/kenney-impact/a.ogg") and not SHIPS.match("sfx/kenyset/pops/pop.mp3") and not SHIPS.match("sfx/starterx/a.wav")
    main()

"""Profiles: one per type of work (a client, a channel, a format). Each profile folder (<Profile>/) holds its videos and
  style/profile.json  the settings code reads (look, licences, text templates, moment rules); missing keys = DEFAULT
  style/guide.md      the guide log: per section, the rules people write and the lines `learn` writes from approved
                      videos and hand edits. The planner, the local model (instruction box, titles) and any
                      coordinator agent working in the folder follow it.
New profiles start from Styles/profiles/General (shipped with the app).
"""
import copy, json, re
from pathlib import Path

from paths import APP, WORK
ROOT = WORK
TEMPLATE = APP / "Styles" / "profiles" / "General"

DEFAULT = {
    "label": "",
    "free_only": True,            # only client-safe assets (catalog "safe"): the safe default for any work
    "accent": "#FFD23F",          # caption highlight word + titles
    "caption_font": "Archivo Condensed Black",
    "title_font": "Permanent Marker",
    "logo": "",                   # Assets-relative image for the "logo" watermark
    "subject": "a video",         # what the footage is, for the local frame captions
    "channel": "a short-form video channel",
    "host": "the speaker",
    "voice": "clear, specific and a little playful",
    "youtube": {"series": "", "tags": ["#Shorts"], "link": "Full video on the channel.", "sign_off": ""},
    "cities": {},                 # folder word -> "City, Region" (trip footage), e.g. {"LKT": "Lake Town, Oregon"}
    "moments": {"cap": 7, "min_score": 50},  # up to 7 moments per long video, each rated 50+ of 100
    "language": "en",             # what people speak: whisper language code ("es", "hi", ...) or "auto"; swear and
                                  # moment word lists are English, so other languages get captions but no bleeps/ratings
    "mark_done": False,           # finalize renames the footage folder to "done <name>" (opt in: it moves the user's files)
}

# guide sections and the words in a request that pull each one into the model's prompt
SECTIONS = {
    "pacing": r"cut|trim|length|long|short|pace|pacing|second|faster|slower|zoom|punch|hold|b-?roll|photo",
    "captions": r"caption|subtitle|word|karaoke|bounce",
    "titles": r"title|text|watermark|tag|logo|font|hook|overlay",
    "moments": r"moment|clip|highlight|best part|viral",
    "bleeps": r"swear|bleep|beep|censor|curse|mute",
    "sfx": r"sfx|sound|whoosh|effect|transition|hit|pop|riser",
    "music": r"music|song|track|beat|volume|duck",
    "youtube": r"youtube|description|caption text|hashtag|post",
}
HEAD = {"pacing": "Pacing", "captions": "Captions", "titles": "Titles and on-screen text", "moments": "Moments",
        "bleeps": "Bleeps", "sfx": "Sound effects", "music": "Music", "youtube": "YouTube text"}
START, END = "<!-- learned: written by `pipeline.py learn`, do not edit -->", "<!-- /learned -->"


def get(name):
    """The profile's settings (DEFAULT under its profile.json). Unknown or missing profile: DEFAULT."""
    p = copy.deepcopy(DEFAULT)
    try:
        mine = json.loads((ROOT / str(name) / "style" / "profile.json").read_text(encoding="utf-8")) if name else {}
    except (OSError, ValueError):
        mine = {}
    for k, v in mine.items():
        if k in p and isinstance(p[k], dict) and isinstance(v, dict):
            p[k].update(v)
        elif k in p:
            p[k] = v
    return p


def ass_colour(hex_colour):
    """#RRGGBB -> ASS &H00BBGGRR."""
    h = re.sub(r"[^0-9a-fA-F]", "", str(hex_colour))[:6].ljust(6, "0")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def guide_path(name):
    return ROOT / str(name) / "style" / "guide.md"


def sections(text):
    """{section: body} of a guide (## headings matched to SECTIONS by their title)."""
    out, cur = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            title = line[3:].strip().lower()
            cur = next((k for k, h in HEAD.items() if h.lower() == title or k == title), None)
            out.setdefault(cur, []) if cur else None
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def guide_for(name, request="", limit=2500):
    """The guide sections a request touches (all of them when it names none), as plain text for a model prompt."""
    try:
        g = sections(guide_path(name).read_text(encoding="utf-8"))
    except OSError:
        return ""
    want = [k for k, pat in SECTIONS.items() if re.search(pat, request, re.I)] or list(SECTIONS)
    text = "\n\n".join(f"{HEAD[k]}:\n{clean(g[k])}" for k in want if g.get(k))
    return text[:limit]


def clean(body):
    """A section for a prompt: no html comments, no empty lines."""
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    return "\n".join(l for l in body.splitlines() if l.strip())


def write_learned(name, lines):
    """Rewrite only the learned block of each section ({section: [line, ...]}); the user's own rules stay as they are.
    A guide that does not exist yet starts from the shipped template."""
    p = guide_path(name)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError:
        text = (TEMPLATE / "style" / "guide.md").read_text(encoding="utf-8") if (TEMPLATE / "style" / "guide.md").is_file() else ""
    for k, ls in lines.items():
        block = f"{START}\n" + "\n".join(f"- {x}" for x in ls) + f"\n{END}"
        head = f"## {HEAD[k]}"
        m = re.search(rf"^{re.escape(head)}\s*$", text, re.M)
        if not m:
            text = text.rstrip() + f"\n\n{head}\n\n{block}\n"
            continue
        nxt = re.search(r"^## ", text[m.end():], re.M)
        end = m.end() + (nxt.start() if nxt else len(text) - m.end())
        body = text[m.end():end]
        body = (body.replace(body[body.index(START):body.index(END) + len(END)], block) if START in body and END in body
                else body.rstrip() + f"\n\n{block}\n\n")
        text = text[:m.end()] + body + text[end:]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.rstrip() + "\n", encoding="utf-8")
    return p


def selftest():
    import tempfile
    assert ass_colour("#F07A1A") == "&H001A7AF0" and ass_colour("ffd23f") == "&H003FD2FF"
    d = get("")
    assert d["free_only"] is True and d["moments"]["cap"] == 7
    g = "# Guide\n\n## Pacing\n- keep holds 2-5 s\n\n## Captions\n- white words, accent on the spoken one\n<!-- x -->\n"
    s = sections(g)
    assert s["pacing"] == "- keep holds 2-5 s" and "accent" in s["captions"]
    global ROOT
    old, tmp = ROOT, Path(tempfile.mkdtemp())
    try:
        ROOT = tmp
        (tmp / "P" / "style").mkdir(parents=True)
        guide_path("P").write_text(g, encoding="utf-8")
        (tmp / "P" / "style" / "profile.json").write_text('{"accent": "#000000", "moments": {"cap": 3}, "evil": 1}', encoding="utf-8")
        p = get("P")
        assert p["accent"] == "#000000" and p["moments"] == {**DEFAULT["moments"], "cap": 3} and "evil" not in p
        write_learned("P", {"pacing": ["length median 30 s"], "music": ["vol 0.3"]})
        write_learned("P", {"pacing": ["length median 31 s"]})  # rewrites, never stacks
        t = guide_path("P").read_text(encoding="utf-8")
        assert t.count(START) == 2 and "31 s" in t and "30 s" not in t and "keep holds 2-5 s" in t and "## Music" in t
        assert "keep holds" in guide_for("P", "make it faster") and "white words" not in guide_for("P", "make it faster")
        assert "white words" in guide_for("P", "hello") and START not in guide_for("P", "")
    finally:
        ROOT = old
    print("profiles selftest ok")


if __name__ == "__main__":
    selftest()

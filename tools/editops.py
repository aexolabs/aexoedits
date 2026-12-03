"""Editor operations: every change the editor or an instruction makes, as small checked steps on edit.json.

    apply(plan, ops, ctx) -> (new plan, [what was done], cut_changed)
    instruct(text, plan, ctx) -> ops from plain words, by the local text model (Ollama), checked like any other op

One vocabulary for the app's buttons, the instruction box and any agent, so the same rules hold everywhere: times are
render-time seconds ("0:12" works too), sounds can be a library path or a description ("a soft whoosh"), and every
plan is checked by pipeline.validate() before it is saved. Ops that change the picture edit (trim_to, cut, delete,
split, ...) reopen an approved cut; the caller records that as a "recut" note.

Ops:
  captions        {on?: bool, style?: pop|bounce|slide|karaoke|plain}
  watermark       {text?: str, logo?: bool, pos?: tl|tr|bl|br|top|bottom|center, opacity?: 0-1, size?: px, font?: family}
  remove_watermark {}
  text            {text, at, dur, pos?, size?, font?}            an on-screen text overlay (font: a family in the library)
  title           {text, at?, dur?, font?}                       the place/hook title in the top bar
  trim_to         {sec}                                          the best part of that length (one long source) / shortest cut
  cut             {from, to}                                     remove a stretch of the video
  sfx_add         {at, sound, vol?}
  sfx_replace     {at, sound}                                    the sound effect nearest `at` (within 1.5 s)
  sfx_remove      {at}
  music           {sound | "none", vol?, start?}
  music_volume    {vol} | {keys: [[t, vol], ...]}
  transition      {at, type: flash|fade|punch|whip}              on the segment starting nearest `at`
  zoom            {at, to?: 1.0-2.0, dur?}                       a punch-in at `at`, back out after dur
  bleep           {on: bool}                                     swearing muted + beeped (default on)
"""
import copy, csv, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline as P  # noqa: E402

ROOT = P.ROOT
AUDIO_EXT = {".wav", ".mp3", ".aif", ".aiff", ".flac", ".ogg", ".m4a"}
CUT_OPS = {"trim_to", "cut"}
OPS = {"captions", "watermark", "remove_watermark", "text", "title", "trim_to", "cut", "sfx_add", "sfx_replace", "sfx_remove",
       "music", "music_volume", "transition", "zoom", "bleep"}
MAX_OPS = 20  # guard: one instruction never turns into an endless list


class OpError(ValueError):
    pass


def secs(v, name="time"):
    """Seconds from 12.5, "12.5", "0:12", "1:02.5"."""
    if isinstance(v, (int, float)):
        return float(v)
    m = re.fullmatch(r"\s*(?:(\d+):)?(\d+(?:\.\d+)?)\s*s?\s*", str(v))
    if not m:
        raise OpError(f"{name} {v!r} is not a time (use seconds or m:ss)")
    return int(m.group(1) or 0) * 60 + float(m.group(2))


def num(v, lo, hi, name):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise OpError(f"{name} must be a number") from None
    if not lo <= x <= hi:
        raise OpError(f"{name} must be {lo}-{hi}")
    return x


def seg_dur(s):
    return float(s["dur"]) if s.get("type") == "photo" else float(s["out"]) - float(s["in"])


def timeline(plan):
    """[(start, end, segment index)] in render time (plan durations; the finish renders exactly these)."""
    out, t = [], 0.0
    for i, s in enumerate(plan["segments"]):
        d = seg_dur(s)
        out.append((t, t + d, i))
        t += d
    return out


def total(plan):
    tl = timeline(plan)
    return tl[-1][1] if tl else 0.0


# ---------------------------------------------------------------- finding sounds by description

_rows = None


def catalog():
    global _rows
    if _rows is None:
        with open(P.LIB / "catalog.csv", encoding="utf-8") as f:
            _rows = [r for r in csv.DictReader(f) if Path(r["path"]).suffix.lower() in AUDIO_EXT]
    return _rows


def words(s):
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", s.lower())} - {"the", "and", "sound", "with", "some", "for", "effect"}


def find_sound(desc, kind, free_only, avoid=()):
    """(library path, why) for a description; a path that is already in the library is taken as it is."""
    d = str(desc).strip().replace("\\", "/")
    p = (P.LIB / d).resolve()
    if p.is_relative_to(P.LIB.resolve()) and p.is_file() and p.suffix.lower() in AUDIO_EXT:  # a library path, never outside it
        return p.relative_to(P.LIB.resolve()).as_posix(), "as given"
    rows = [r for r in catalog() if r["kind"] == kind and (r["safe"] == "True" or not free_only)]
    want = words(d) - {"music", "song", "track", "audio", "sfx", "library"}  # every row has these: they'd match anything
    if not want:
        raise OpError(f"describe the {kind} (e.g. 'a soft whoosh')")
    long_ = bool(want & {"long", "slow", "ambience", "ambient", "bed"})

    def score(r):
        have = words(r["tags"] + " " + r["category"])
        # partial matches share the start of the word ("whoosh" ~ "whooshes"; "thing" is not "something")
        s = 3 * len(want & have) + sum(1 for w in want for h in have if len(w) > 3 and w != h and (h.startswith(w) or w.startswith(h)))
        if kind == "sfx" and r["sec"]:
            sec = float(r["sec"])
            s -= 0 if long_ else (1 if sec > 4 else 0) + (2 if sec > 10 else 0)  # sound effects: short ones first
        return s - (5 if r["path"].replace("\\", "/") in avoid else 0)

    best = max(rows, key=lambda r: (score(r), -len(r["path"])), default=None)
    if not best or score(best) <= 0:
        if kind == "music":
            return pick_music(d, rows, avoid)
        raise OpError(f"no {'client-safe ' if free_only else ''}{kind} matches {desc!r}")
    return best["path"].replace("\\", "/"), f"best match for {desc!r} ({Path(best['path']).stem})"


def pick_music(desc, rows, avoid):
    """Music is tagged by title only: the local text model picks the track that fits the description."""
    names = [r["path"].replace("\\", "/") for r in rows if r["path"].replace("\\", "/") not in avoid] or [r["path"] for r in rows]
    prompt = (f"Pick the music track that best fits: {desc!r}. Tracks: " + json.dumps([Path(n).stem for n in names])
              + ' Answer with JSON only: {"index": <0-based number>}')
    try:
        y = ollama_json(prompt, 40)
        i = int(y["index"])
        return names[i], f"the local model's pick for {desc!r} ({Path(names[i]).stem})"
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return names[0], f"no match for {desc!r}; took {Path(names[0]).stem}"


def ollama_json(prompt, n=600):
    body = {"model": P.TEXT_MODEL, "stream": False, "think": False, "keep_alive": 0, "format": "json", "prompt": prompt,
            "options": {"temperature": 0.1, "num_predict": n, "num_ctx": 8192, **({"num_gpu": 0} if P.running_job() else {})}}
    req = P.urllib.request.Request(P.OLLAMA, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with P.urllib.request.urlopen(req, timeout=240) as r:
        return json.loads(json.load(r)["response"])


# ---------------------------------------------------------------- applying ops

def find_font(name, free_only):
    """A library font by family name ("Permanent Marker" -> fonts/Permanent_Marker/PermanentMarker-Regular.ttf)."""
    if not name:
        return None
    if P.font_file(name):
        return str(name).replace("\\", "/")
    want = re.sub(r"[^a-z0-9]", "", str(name).lower())
    for fam in sorted((P.LIB / "fonts").iterdir()) if (P.LIB / "fonts").is_dir() else []:
        if fam.is_dir() and fam.name != "_zips" and want and want in re.sub(r"[^a-z0-9]", "", fam.name.lower()):
            files = sorted(fam.rglob("*.[ot]tf"), key=lambda f: ("regular" not in f.name.lower(), "italic" in f.name.lower(), len(f.name)))
            if files:
                rel = files[0].relative_to(P.LIB).as_posix()
                if free_only and not P.font_ok(rel):
                    raise OpError(f"{fam.name} is not licensed for client work")
                return rel
    raise OpError(f"no font called {name!r} in the library")


def seg_at(plan, t):
    for a, b, i in timeline(plan):
        if a <= t < b:
            return i, t - a
    raise OpError(f"{t:.1f} s is outside the video (0-{total(plan):.1f} s)")


def split(plan, t):
    """Split the segment under render time t into two (keeps zoom/vol; sfx stays on the first). Returns the index of the
    second part, or the index of the segment starting at t."""
    i, local = seg_at(plan, t)
    if local < 0.05:
        return i
    s = plan["segments"][i]
    a, b = copy.deepcopy(s), copy.deepcopy(s)
    if s.get("type") == "photo":
        a["dur"], b["dur"] = round(local, 3), round(float(s["dur"]) - local, 3)
    else:
        a["out"] = b["in"] = round(float(s["in"]) + local, 3)
    b.pop("sfx", None)
    b.pop("transition", None)
    for part, lo in ((a, 0.0), (b, local)):  # covers (b-roll over talk) keep their place in time, clipped to the part
        covers = []
        for c in s.get("cover", []):
            c0, c1 = max(0.0, c["at"] - lo), min(seg_dur(part), c["at"] + c["dur"] - lo)
            if c1 - c0 > 0.2:
                covers.append({**c, "in": round(c["in"] + (c0 - (c["at"] - lo)), 3), "at": round(c0, 3), "dur": round(c1 - c0, 3)})
        part.pop("cover", None)
        if covers:
            part["cover"] = covers
    plan["segments"][i:i + 1] = [a, b]
    return i + 1


def best_window(plan, ctx, sec):
    """trim_to on a one-source project: the best stretch of that length by the moment rating (clipper.rate)."""
    import clipper as C
    clip = plan["segments"][0]["clip"]
    tr = ctx["transcripts"][clip]
    lo, hi = min(float(s["in"]) for s in plan["segments"]), max(float(s["out"]) for s in plan["segments"])
    sents = [s for s in C.sentences(tr) if s["start"] >= lo - 0.01 and s["end"] <= hi + 0.01]
    cands = []
    for i in range(len(sents)):
        for j in range(i + 1, len(sents) + 1):
            d = sents[j - 1]["end"] - sents[i]["start"]
            if d > sec + 0.5:
                break
            if d >= min(sec * 0.75, sec - 3):
                cands.append((C.rate(sents[i:j])[0] - abs(d - sec), i, j))
    if not cands:
        raise OpError(f"no stretch of about {sec:.0f} s with whole sentences")
    _, i, j = max(cands)
    base = {k: v for k, v in plan["segments"][0].items() if k not in ("in", "out", "sfx", "transition", "cover")}
    return [{**base, "in": sents[i]["start"], "out": sents[j - 1]["end"]}]


def apply(plan, ops, ctx):
    """ctx: {"transcripts", "free_only", "client"}. Raises OpError on the first op that can't be done (nothing applied)."""
    if not isinstance(ops, list) or not ops:
        raise OpError("nothing to do")
    if len(ops) > MAX_OPS:
        raise OpError(f"at most {MAX_OPS} changes at once")
    p = copy.deepcopy(plan)
    done, cut_changed = [], False
    free = ctx.get("free_only", p.get("free_only", False))
    for o in ops:
        if not isinstance(o, dict) or o.get("op") not in OPS:
            raise OpError(f"unknown change: {o!r}")
        op = o["op"]
        if op == "captions":
            if "on" in o:
                p["captions"] = bool(o["on"])
            if o.get("style"):
                if o["style"] not in P.CAPTION_STYLES:
                    raise OpError(f"caption style must be one of {', '.join(P.CAPTION_STYLES)}")
                p["caption_style"] = o["style"]
                p["captions"] = True
            done.append(f"captions {'off' if p.get('captions') is False else 'on, ' + p.get('caption_style', 'pop')}")
        elif op == "watermark":
            p["overlays"] = [x for x in p.get("overlays", []) if not x.get("watermark")]
            pos = o.get("pos", "br")
            if pos not in P.OVERLAY_POS:
                raise OpError(f"position must be one of {', '.join(P.OVERLAY_POS)}")
            op_ = num(o.get("opacity", 0.8), 0.05, 1, "opacity")
            if o.get("logo"):
                p["overlays"].append({"kind": "image", "file": "logo", "pos": pos, "width": int(num(o.get("size", 200), 60, 600, "size")),
                                      "opacity": op_, "watermark": True})
            text = str(o.get("text", "")).strip()[:60]
            if text:
                p["overlays"].append({"kind": "text", "text": text, "pos": pos if not o.get("logo") else "bottom",
                                      "size": int(num(o.get("size", 40), 16, 120, "size")) if not o.get("logo") else 40,
                                      "opacity": op_, "watermark": True,
                                      **({"font": find_font(o["font"], free)} if o.get("font") else {})})
            if not text and not o.get("logo"):
                raise OpError("a watermark needs text or logo: true")
            done.append(f"watermark {'logo ' if o.get('logo') else ''}{text!r} at {pos}".replace(" ''", ""))
        elif op == "remove_watermark":
            n = len(p.get("overlays", []))
            p["overlays"] = [x for x in p.get("overlays", []) if not x.get("watermark")]
            done.append(f"removed {n - len(p['overlays'])} watermark overlay(s)")
        elif op == "text":
            at = secs(o.get("at", 0), "at")
            p.setdefault("overlays", []).append({"kind": "text", "text": str(o.get("text", "")).strip()[:120], "at": at,
                                                 "dur": num(o.get("dur", 3), 0.3, 600, "dur"), "pos": o.get("pos", "center"),
                                                 "size": int(num(o.get("size", 64), 16, 160, "size")), "opacity": 1.0,
                                                 **({"font": find_font(o["font"], free)} if o.get("font") else {})})
            done.append(f"text {o.get('text')!r} at {at:.1f} s")
        elif op == "title":
            at = secs(o.get("at", 0.2), "at")
            p["titles"] = [t for t in p.get("titles", []) if t.get("center")] + [
                {"text": str(o.get("text", "")).strip()[:80], "at": at, "dur": num(o.get("dur", 2.8), 0.5, 20, "dur"),
                 **({"font": find_font(o["font"], free)} if o.get("font") else {})}]
            done.append(f"title {o.get('text')!r} at {at:.1f} s")
        elif op == "trim_to":
            sec = num(o.get("sec"), 5, 600, "length")
            if total(p) <= sec + 0.5:
                done.append(f"already {total(p):.1f} s (under {sec:.0f} s)")
                continue
            if len({s.get("clip") for s in p["segments"] if s.get("clip")}) == 1 and all(s.get("type") != "photo" for s in p["segments"]):
                p["segments"] = best_window(p, ctx, sec)
            else:  # many shots: drop from the middle (b-roll first), never the opening or the last shot; land on the length
                while total(p) > sec + 0.5 and len(p["segments"]) > 2:
                    over = total(p) - sec
                    mid = [i for i, s in enumerate(p["segments"][1:-1], 1) if s.get("type") == "broll"] or list(range(1, len(p["segments"]) - 1))
                    trim = [i for i in mid if p["segments"][i].get("type") in ("broll", "photo") and seg_dur(p["segments"][i]) - over >= 1.5]
                    if trim and all(seg_dur(p["segments"][i]) > over for i in mid):  # dropping a shot would undershoot: shorten one
                        s = p["segments"][max(trim, key=lambda i: seg_dur(p["segments"][i]))]
                        if s.get("type") == "photo":
                            s["dur"] = round(float(s["dur"]) - over, 3)
                        else:
                            s["out"] = round(float(s["out"]) - over, 3)
                    else:
                        del p["segments"][mid[len(mid) // 2]]
            p["sfx"] = [x for x in p.get("sfx", []) if x["at"] <= total(p)]
            cut_changed = True
            done.append(f"trimmed to {total(p):.1f} s")
        elif op == "cut":
            a, b = secs(o.get("from"), "from"), secs(o.get("to"), "to")
            if not 0 <= a < b <= total(p) + 0.01:
                raise OpError(f"cut {a:.1f}-{b:.1f} s is outside the video (0-{total(p):.1f} s)")
            if b < total(p) - 0.05:
                split(p, b)
            split(p, a)  # now the stretch a..b is whole segments
            keep = [p["segments"][k] for k, (s0, s1, _) in enumerate(timeline(p)) if not (s0 >= a - 0.01 and s1 <= b + 0.01)]
            if not keep:
                raise OpError("that would cut everything")
            p["segments"] = keep
            p["sfx"] = [{**x, "at": round(x["at"] - (b - a), 3) if x["at"] >= b else x["at"]} for x in p.get("sfx", [])
                        if not a <= x["at"] < b]
            cut_changed = True
            done.append(f"cut {a:.1f}-{b:.1f} s")
        elif op == "sfx_add":
            at = secs(o.get("at"), "at")
            seg_at(p, at)
            f, why = find_sound(o.get("sound", ""), "sfx", free)
            p.setdefault("sfx", []).append({"file": f, "at": round(at, 3), "vol": num(o.get("vol", 0.5), 0, 2, "volume")})
            done.append(f"sound at {at:.1f} s: {why}")
        elif op in ("sfx_replace", "sfx_remove"):
            at = secs(o.get("at"), "at")
            hits = [("free", k, x["at"]) for k, x in enumerate(p.get("sfx", []))]
            hits += [("seg", i, a + p["segments"][i]["sfx"].get("at", 0)) for a, _, i in timeline(p) if "sfx" in p["segments"][i]]
            near = min(hits, key=lambda h: abs(h[2] - at), default=None)
            if not near or abs(near[2] - at) > 1.5:
                raise OpError(f"no sound effect within 1.5 s of {at:.1f} s")
            where, k, t = near
            if op == "sfx_remove":
                if where == "free":
                    p["sfx"].pop(k)
                else:
                    p["segments"][k].pop("sfx")
                done.append(f"removed the sound at {t:.1f} s")
            else:
                old = p["sfx"][k]["file"] if where == "free" else p["segments"][k]["sfx"]["file"]
                f, why = find_sound(o.get("sound", ""), "sfx", free, avoid=(old,))
                (p["sfx"][k] if where == "free" else p["segments"][k]["sfx"])["file"] = f
                done.append(f"sound at {t:.1f} s replaced: {why}")
        elif op == "music":
            if str(o.get("sound", "")).strip().lower() in ("none", "off", "no music", ""):
                p.pop("music", None)
                done.append("music off")
                continue
            old = (p.get("music") or {}).get("file")
            f, why = find_sound(o["sound"], "music", free, avoid=(old,) if old else ())
            p["music"] = {**(p.get("music") or {"vol": 0.3, "duck": 0.1}), "file": f, "start": num(o.get("start", 0), 0, 600, "start")}
            p["music"].pop("keys", None)
            if "vol" in o:
                p["music"]["vol"] = num(o["vol"], 0, 1.5, "volume")
            done.append(f"music: {why}")
        elif op == "music_volume":
            if not p.get("music"):
                raise OpError("there is no music")
            if o.get("keys"):
                keys = [[secs(t, "key time"), num(v, 0, 1.5, "volume")] for t, v in o["keys"]]
                p["music"]["keys"] = sorted(keys)
                done.append(f"music volume keyframes ({len(keys)})")
            else:
                p["music"]["vol"] = num(o.get("vol"), 0, 1.5, "volume")
                p["music"].pop("keys", None)
                done.append(f"music volume {p['music']['vol']}")
        elif op == "transition":
            at = secs(o.get("at"), "at")
            if o.get("type") not in P.TRANSITIONS:
                raise OpError(f"transition must be one of {', '.join(sorted(P.TRANSITIONS))}")
            a, _, i = min(timeline(p), key=lambda x: abs(x[0] - at))
            p["segments"][i]["transition"] = o["type"]
            done.append(f"{o['type']} into the shot at {a:.1f} s")
        elif op == "zoom":
            at = secs(o.get("at"), "at")
            i, local = seg_at(p, at)
            to, d = num(o.get("to", 1.15), 1.0, 2.0, "zoom"), num(o.get("dur", 1.0), 0.2, 30, "dur")
            s = p["segments"][i]
            z0, z1 = P.zooms(s)
            L = seg_dur(s)
            keys = [[0, z0], [max(0, local - 0.01), z0 + (z1 - z0) * local / L], [min(L, local + 0.12), to],
                    [min(L, local + d), to], [min(L, local + d + 0.25), z0 + (z1 - z0) * min(1, (local + d) / L)], [L, z1]]
            s["zoom"] = [k for n, k in enumerate(keys) if n == 0 or k[0] > keys[n - 1][0]]
            done.append(f"punch-in to {to}x at {at:.1f} s for {d:.1f} s")
        elif op == "bleep":
            p["bleep"] = bool(o.get("on", True))
            done.append(f"swear bleep {'on' if p['bleep'] else 'off'}")
    return p, done, cut_changed


def search(desc, kind, free_only, n=12):
    """The library's best matches for a description (the editor's sound picker), best first."""
    want = words(desc)
    rows = [r for r in catalog() if r["kind"] == kind and (r["safe"] == "True" or not free_only)]
    scored = sorted(((3 * len(want & words(r["tags"] + " " + r["category"])), r) for r in rows), key=lambda x: -x[0])
    return [{"path": r["path"].replace("\\", "/"), "name": Path(r["path"]).stem, "sec": r["sec"], "license": r["license"]}
            for s, r in scored[:n] if s > 0 or not want]


# ---------------------------------------------------------------- a video uploaded into the editor

MAX_EDIT_SEC = 30 * 60  # guard: the editor is for shorts and clips; long videos go through the moment finder


def ingest(video, client):
    """An uploaded video becomes an editor project: transcribed, one segment for the whole video (talk when it has
    speech), captions + swear bleep on, nothing else added; the cut render is queued. Returns the edit dir."""
    import core as D
    if not D.SAFE.match(client) or not (ROOT / client / "edits").is_dir():
        sys.exit(f"unknown client: {client}")
    vp = (ROOT / video).resolve()
    if not vp.is_relative_to(ROOT) or not vp.is_file() or vp.suffix.lower() not in P.VIDEO:
        sys.exit(f"not a video inside the project: {video}")
    info = P.probe(vp)
    if not 1 <= info["sec"] <= MAX_EDIT_SEC:
        sys.exit(f"{vp.name}: the editor takes 1 s to {MAX_EDIT_SEC // 60} min (longer: Clip a long video)")
    base = P.slug(vp.stem)[:40] or "upload"
    vid, n = base, 2
    while (ROOT / client / "edits" / vid).exists():
        vid, n = f"{base}-{n}", n + 1
    edir = ROOT / client / "edits" / vid
    job = P.Job("ingest", client, vid, 2, model="whisper large-v3-turbo (local)")
    try:
        job.step(0, f"transcribing {vp.name}")
        model = P.load_whisper()
        tr = {vp.name: P.transcribe(model, vp, language=P.PR.get(client)["language"])}
        del model
        edir.mkdir(parents=True)
        (edir / "transcripts.json").write_text(json.dumps(tr), encoding="utf-8")
        words_n = sum(len(s.get("words", [])) for s in tr[vp.name]["segments"])
        kind = "talk" if words_n / max(1, info["sec"]) >= 1 else "broll"
        footage = str(vp.parent.relative_to(ROOT)).replace("\\", "/")
        plan = {"title": vp.stem, "footage": footage, "max_sec": MAX_EDIT_SEC, "free_only": P.PR.get(client)["free_only"], "editor": True,
                "captions": True, "bleep": True, "plan": f"Uploaded to the editor: {vp.name}, {info['sec']:.1f} s, as it is. "
                "Tell the editor what to do with it.",
                "segments": [{"type": kind, "clip": vp.name, "in": 0.0, "out": round(info["sec"] - 0.02, 2), "lead": 0, "tail": 0,
                              **({} if kind == "talk" else {"captions": bool(words_n)})}]}
        (edir / "edit.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
        (edir / "clips.md").write_text(f"# {vp.stem}\nan editor upload\nfootage: {footage}\n", encoding="utf-8")
        job.step(1, "queueing the cut")
    finally:
        job.close()
    print(f"editor project {vid}: {info['sec']:.1f} s, {words_n} words")
    P.queue(["render", str(edir.relative_to(ROOT))])
    return edir


# ---------------------------------------------------------------- what the user changed (for learn)

def watermarks(p):
    return [{k: o.get(k) for k in ("kind", "text", "file", "pos", "opacity", "size", "width") if o.get(k) is not None}
            for o in p.get("overlays", []) if o.get("watermark")]


def diff(old, new):
    """The changes between two plans that say something about taste: caption style, bleep, watermark, music, sound
    effects, transitions, length, zoom keys. Logged on every editor save (handedits.jsonl), read by learn."""
    d = {}
    for k in ("caption_style", "captions", "bleep"):
        if old.get(k) != new.get(k):
            d[k] = [old.get(k), new.get(k)]
    om, nm = old.get("music") or {}, new.get("music") or {}
    if om.get("file") != nm.get("file"):
        d["music_file"] = [om.get("file"), nm.get("file")]
    if nm and om.get("vol") != nm.get("vol"):
        d["music_vol"] = [om.get("vol"), nm.get("vol")]
    if watermarks(old) != watermarks(new):
        d["watermark"] = watermarks(new)  # [] = removed
    os_, ns = old.get("sfx", []), new.get("sfx", [])
    added = [{"file": x["file"], "vol": x.get("vol", 0.5)} for x in ns if x not in os_]
    if added:
        d["sfx_added"] = added
    seg_sfx = lambda p: sorted(s["sfx"]["file"] for s in p.get("segments", []) if "sfx" in s)  # noqa: E731
    gone = len([x for x in os_ if x not in ns]) + max(0, len(seg_sfx(old)) - len(seg_sfx(new)))
    if gone:
        d["sfx_removed"] = gone
    tr = lambda p: [s["transition"] if isinstance(s["transition"], str) else s["transition"].get("type")  # noqa: E731
                    for s in p.get("segments", []) if s.get("transition")]
    new_tr = [t for t in tr(new) if tr(new).count(t) > tr(old).count(t)]
    if new_tr:
        d["transitions_added"] = sorted(set(new_tr))
    if abs(total(old) - total(new)) > 0.05:
        d["length"] = [round(total(old), 2), round(total(new), 2)]
    keys = lambda p: sum(len(s["zoom"]) for s in p.get("segments", []) if P.keyframes(s.get("zoom")))  # noqa: E731
    if keys(new) > keys(old):
        d["zoom_keys_added"] = keys(new) - keys(old)
    return d


def prefs_from(rows, min_videos=2):
    """Taste from hand edits: rows = [(video, diff), ...] in time order. A preference needs the same choice on at least
    `min_videos` different videos (one video's change is a fix for that video, not a habit). Returns {name: {value, n}}."""
    from collections import Counter
    import statistics
    last = {}  # per video: its final choice for each setting
    sfx_vols, trans, lengths = [], Counter(), []
    for vid, d in rows:
        v = last.setdefault(vid, {})
        for k in ("caption_style", "bleep"):
            if k in d:
                v[k] = d[k][1]
        if "captions" in d and d["captions"][1] is False:
            v["captions_off"] = True
        if "watermark" in d:
            v["watermark"] = d["watermark"]
        if "music_vol" in d and d["music_vol"][1] is not None:
            v["music_vol"] = d["music_vol"][1]
        sfx_vols += [(vid, x["vol"]) for x in d.get("sfx_added", [])]
        for t in d.get("transitions_added", []):
            v.setdefault("trans", set()).add(t)
        if "length" in d and d["length"][1] < d["length"][0]:
            v["length"] = d["length"][1]
    out = {}

    def habit(name, values):
        c = Counter(json.dumps(x, sort_keys=True) for x in values if x is not None)
        if c:
            val, n = c.most_common(1)[0]
            if n >= min_videos and n > sum(c.values()) / 2:
                out[name] = {"value": json.loads(val), "n": n}

    habit("caption_style", [v.get("caption_style") for v in last.values()])
    habit("bleep", [v.get("bleep") for v in last.values() if "bleep" in v])
    habit("watermark", [v["watermark"] for v in last.values() if v.get("watermark")])
    vols = [v["music_vol"] for v in last.values() if "music_vol" in v]
    if len(vols) >= min_videos:
        out["music_vol"] = {"value": round(statistics.median(vols), 3), "n": len(vols)}
    if len({vid for vid, _ in sfx_vols}) >= min_videos:
        out["sfx_vol"] = {"value": round(statistics.median(x for _, x in sfx_vols), 3), "n": len(sfx_vols)}
    for v in last.values():
        trans.update(v.get("trans", ()))
    if trans and trans.most_common(1)[0][1] >= min_videos:
        t, n = trans.most_common(1)[0]
        out["transition"] = {"value": t, "n": n}
    lens = [v["length"] for v in last.values() if "length" in v]
    if len(lens) >= min_videos:
        out["length"] = {"value": round(statistics.median(lens), 1), "n": len(lens)}
    return out


def apply_prefs(e, prefs, notes=None):
    """The user's habits on a fresh plan (planner, moment finder): what they always change by hand starts that way."""
    said = []
    if prefs.get("caption_style"):
        e["caption_style"] = prefs["caption_style"]["value"]
        said.append(f"captions {e['caption_style']}")
    if "bleep" in prefs:
        e["bleep"] = bool(prefs["bleep"]["value"])
    if prefs.get("watermark"):
        e["overlays"] = [o for o in e.get("overlays", []) if not o.get("watermark")] + [
            {**w, "watermark": True} for w in prefs["watermark"]["value"]]
        said.append("your watermark")
    if prefs.get("music_vol") and e.get("music"):
        e["music"]["vol"] = prefs["music_vol"]["value"]
        said.append(f"music at {e['music']['vol']}")
    if prefs.get("sfx_vol"):
        for s in e["segments"]:
            if "sfx" in s:
                s["sfx"]["vol"] = prefs["sfx_vol"]["value"]
    if prefs.get("transition"):
        t = prefs["transition"]["value"]
        firsts = [next((s for s in e["segments"] if s.get("type") == k), None) for k in ("broll", "photo")]
        for s in firsts:
            if s is not None and not s.get("transition"):
                s["transition"] = t
        said.append(f"{t} into the footage roll and the slideshow")
    if notes is not None and said:
        notes.append("From your hand edits: " + ", ".join(said) + ".")
    return e


def check(plan, ctx, edir):
    """The checks render runs (validate exits on a problem): returns the problem text, or None."""
    chk = json.loads(json.dumps({**plan, "_edir": str(Path(edir).relative_to(ROOT))}))
    try:
        P.validate(chk, (ROOT / plan["footage"]).resolve(), ctx["transcripts"])
    except SystemExit as ex:
        return str(ex)
    return None


# ---------------------------------------------------------------- instructions in plain words

INSTRUCT = """You turn a video editor's request into a JSON list of edit operations. Only use these operations
(times are seconds from the start of the edited video):
{ops}
The video now: {state}
Request: {text}
{guide}Rules: use only operations and fields listed; one operation per change asked for; sounds are short descriptions
("a soft whoosh", "upbeat acoustic music") unless a file is named; if something can't be done with these operations,
leave it out and add it to "unsupported". Each operation is one flat object with an "op" field, e.g.
{{"op": "sfx_add", "at": 3.0, "sound": "a soft whoosh"}} or {{"op": "captions", "on": true, "style": "bounce"}}.
Answer with JSON only: {{"ops": [...], "unsupported": ["..."]}}"""


def normalize(o):
    """Small models write {"watermark": {...}} or {"operation": "watermark", ...}: all mean {"op": "watermark", ...}."""
    if not isinstance(o, dict):
        return None
    if o.get("op") in OPS:
        return o
    for k in ("operation", "name", "type", "action"):
        if o.get(k) in OPS:
            return {**{x: v for x, v in o.items() if x != k}, "op": o[k]}
    if len(o) == 1:
        (k, v), = o.items()
        if k in OPS:
            return {"op": k, **(v if isinstance(v, dict) else {})}
    return None


def state(plan):
    tl = timeline(plan)
    sfx = [round(x["at"], 1) for x in plan.get("sfx", [])] + [round(a + plan["segments"][i]["sfx"].get("at", 0), 1)
                                                               for a, _, i in tl if "sfx" in plan["segments"][i]]
    return json.dumps({"length_s": round(total(plan), 1), "shots": len(tl), "shot_starts_s": [round(a, 1) for a, _, _ in tl][:40],
                       "sound_effects_at_s": sorted(sfx), "music": Path(plan["music"]["file"]).stem if plan.get("music") else None,
                       "captions": "off" if plan.get("captions") is False else plan.get("caption_style", "pop"),
                       "watermark": any(o.get("watermark") for o in plan.get("overlays", [])),
                       "titles": [t["text"] for t in plan.get("titles", [])]})


def instruct(text, plan, guide=""):
    """Plain words -> checked op list (the model only proposes; apply() decides). Returns (ops, unsupported).
    guide: the profile guide sections the request touches (profiles.guide_for), so choices follow the profile's rules."""
    text = str(text).strip()
    if not text or len(text) > 2000:
        raise OpError("say what to change (up to 2000 characters)")
    ops_doc = "\n".join(l.strip() for l in __doc__.split("Ops:")[1].strip().splitlines())
    y = ollama_json(INSTRUCT.format(ops=ops_doc, state=state(plan), text=text,
                                    guide=f"This profile's guide (follow it where the request leaves a choice open):\n{guide}\n"
                                    if guide else ""), 800)
    ops = y.get("ops") if isinstance(y, dict) else None
    if not isinstance(ops, list):
        raise OpError("the local model didn't return a list of changes; try saying it another way")
    ops = [n for n in map(normalize, ops) if n][:MAX_OPS]
    unsupported = [str(u)[:200] for u in (y.get("unsupported") or [])][:10]
    # words on screen must be the user's own: a small model invents text ("purple filter applied") to fill a gap
    said = re.sub(r"\s+", " ", text.lower())
    kept = []
    for o in ops:
        shown = str(o.get("text", "")).strip()
        if o["op"] in ("watermark", "text", "title") and shown and re.sub(r"\s+", " ", shown.lower()) not in said:
            unsupported.append(f"{o['op']} {shown!r}: not words you asked for, left out")
        else:
            kept.append(o)
    return kept, unsupported


def selftest():
    seg = lambda c, a, b, **k: {"type": "talk", "clip": c, "in": a, "out": b, **k}  # noqa: E731
    base = {"footage": "x", "segments": [seg("a", 0, 10), seg("a", 20, 30), seg("a", 40, 50)], "music": {"file": "m.mp3", "vol": 0.3}}
    assert secs("1:02.5") == 62.5 and secs(3) == 3.0 and secs("12s") == 12.0
    p, done, cc = apply(base, [{"op": "captions", "style": "bounce"}, {"op": "watermark", "text": "@yourchannel", "pos": "tr"},
                               {"op": "transition", "at": 9.6, "type": "flash"}, {"op": "bleep", "on": False}], {})
    assert p["caption_style"] == "bounce" and p["overlays"][0]["text"] == "@yourchannel" and p["segments"][1]["transition"] == "flash"
    assert not cc and p["bleep"] is False and base["segments"][1].get("transition") is None, "apply must not touch the input"
    p, _, cc = apply(base, [{"op": "cut", "from": 5, "to": 15}], {})
    assert cc and abs(total(p) - 20) < 1e-6 and [(s["in"], s["out"]) for s in p["segments"]] == [(0, 5), (25, 30), (40, 50)], p["segments"]
    p, _, _ = apply(base, [{"op": "zoom", "at": 12, "to": 1.3, "dur": 1}], {})
    z = P.keyframes(p["segments"][1]["zoom"])
    assert z and max(v for _, v in z) == 1.3 and all(b[0] > a[0] for a, b in zip(z, z[1:])), z
    p, _, _ = apply(base, [{"op": "music_volume", "keys": [["0:00", 0.3], ["0:20", 0.1]]}], {})
    assert p["music"]["keys"] == [[0.0, 0.3], [20.0, 0.1]]
    p, _, _ = apply(base, [{"op": "music", "sound": "none"}], {})
    assert "music" not in p
    for bad in ([{"op": "rm -rf"}], [{"op": "cut", "from": 5, "to": 99}], [{"op": "captions", "style": "comic"}],
                [{"op": "zoom", "at": 3, "to": 9}], [{"op": "watermark"}], [{"op": "transition", "at": 1, "type": "spin"}],
                [{"op": "sfx_remove", "at": 3}], [{"op": "cut", "from": 0, "to": 30}] * 1 + [{"op": "cut", "from": 0, "to": 10}],
                [{"op": "captions"}] * (MAX_OPS + 1), []):
        try:
            apply(base, bad, {})
            raise AssertionError(f"accepted {bad}")
        except OpError:
            pass
    # learning from hand edits: the diff says what changed; a habit needs the same choice on 2+ videos
    after, _, _ = apply(base, [{"op": "captions", "style": "slide"}, {"op": "watermark", "text": "@yourchannel", "pos": "tr"},
                               {"op": "transition", "at": 10, "type": "whip"}, {"op": "music_volume", "vol": 0.2}], {})
    dd = diff(base, after)
    assert dd["caption_style"] == [None, "slide"] and dd["watermark"][0]["text"] == "@yourchannel" and dd["transitions_added"] == ["whip"]
    assert dd["music_vol"] == [0.3, 0.2] and "length" not in dd and diff(base, base) == {}
    one = prefs_from([("v1", dd)])
    assert one == {}, f"one video is a fix, not a habit: {one}"
    two = prefs_from([("v1", dd), ("v2", {**dd, "music_vol": [0.3, 0.1]}), ("v3", {"caption_style": [None, "pop"]})])
    assert two["caption_style"]["value"] == "slide" and two["watermark"]["value"][0]["pos"] == "tr", two
    assert two["transition"]["value"] == "whip" and abs(two["music_vol"]["value"] - 0.15) < 1e-9, two
    split_vote = prefs_from([("a", {"caption_style": [None, "slide"]}), ("b", {"caption_style": [None, "pop"]})])
    assert "caption_style" not in split_vote, "no majority, no habit"
    redo = prefs_from([("a", {"caption_style": [None, "slide"]}), ("a", {"caption_style": ["slide", "pop"]}),
                       ("b", {"caption_style": [None, "pop"]})])
    assert redo["caption_style"]["value"] == "pop", "a video counts with its final choice"
    fresh = {"segments": [{"type": "talk", "clip": "a", "in": 0, "out": 2}, {"type": "broll", "clip": "b", "in": 0, "out": 2,
             "sfx": {"file": "x", "vol": 0.5}}], "music": {"file": "m", "vol": 0.3}}
    said = []
    apply_prefs(fresh, two, said)
    assert fresh["caption_style"] == "slide" and fresh["overlays"][0]["watermark"] and fresh["segments"][1]["transition"] == "whip"
    assert fresh["music"]["vol"] == 0.15 and said and "watermark" in said[0]
    assert normalize({"watermark": {"text": "x"}}) == {"op": "watermark", "text": "x"}
    assert normalize({"operation": "zoom", "at": 3}) == {"op": "zoom", "at": 3} and normalize({"delete": {}}) is None
    if not ((P.LIB / "fonts" / "Permanent_Marker").is_dir() and (P.LIB / "catalog.csv").exists()):
        print("editops: library checks skipped (no Assets library here)")
    else:
        assert find_font("Permanent Marker", True) == "fonts/Permanent_Marker/PermanentMarker-Regular.ttf"
        for bad in ("Space Age", "Comic Sans Nowhere", "../../Windows/Fonts/arial.ttf"):
            try:
                find_font(bad, True)
                raise AssertionError(f"font {bad!r} accepted")
            except OpError:
                pass
        pw, _, _ = apply(base, [{"op": "watermark", "text": "@b", "font": "playfair"}], {"free_only": True})
        assert P.font_file(pw["overlays"][0]["font"]) and P.font_ok(pw["overlays"][0]["font"])
        f, _ = find_sound("a soft whoosh", "sfx", True)
        assert "whoosh" in f.lower() or "woosh" in f.lower() or "swoosh" in f.lower(), f
        row = next(r for r in catalog() if r["path"].replace("\\", "/") == f)
        assert row["safe"] == "True", "client work only gets client-safe sounds"
        assert find_sound(f, "sfx", True)[0] == f, "a library path is taken as it is"
        outside = next(iter(sorted(ROOT.glob("*/renders/*/*.mp4"))), None)  # a real media file outside Assets
        for d in ("../../Windows/win.ini", "../tools/engine.py", f"../{outside.relative_to(ROOT).as_posix()}" if outside else "../x.wav"):
            try:
                got = find_sound(d, "sfx", True)[0]
                assert (P.LIB / got).resolve().is_relative_to(P.LIB.resolve()), f"{d} -> {got} escapes the library"
            except OpError:
                pass
    print("editops selftest ok")


if __name__ == "__main__":
    selftest()

"""Long video -> shorts (phase 5): every good moment, at most 7, each its own edit (cut first, then finish).

    venv\\Scripts\\python.exe tools\\pipeline.py clip <video> <Client> [--force]
    (the app: Work page -> "Clip a long video", through the queue)

1. whisper transcribes the video (cached in <Client>/clips/<video>/transcript.json), loudness every 0.1 s.
2. Candidate windows of whole sentences, 15-55 s, start and end on sentence edges.
3. Each is rated 0-100 by six signals anyone can read (rate()), times a length factor:
     hook 25        the first seconds: a question, "you", a number or superlative, a short punchy opener; not "so/um/and"
     payoff 20      ends on a full stop or exclamation, a turn ("but", "turns out"), a short last line, a laugh
     energy 20      louder and faster than this speaker's own average in the video
     emotion 15     laughs, exclamations, strong words (wow, amazing, crazy...)
     standalone 10  makes sense alone: no "as I said", no opening "he/that/it"
     pace 10        little dead air (pauses over 0.6 s)
   swearing is flagged (monetisation) and costs 5. The reasons are written into the plan so the user sees why.
4. The best non-overlapping windows scoring at least MIN_SCORE are kept, at most CAP = 7 (user, 2026-11-21).
5. Each becomes <Client>/edits/<video>-<mm>m<ss>/ with a plan: jump cuts on pauses (alternating punch-ins), captions
   and the hook title in the bars, the learned music; the YouTube text from the local model. Its cut render is queued.
   An existing moment folder is never overwritten (the user may have notes or an approval on it).
"""
import json, math, re, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline as P  # noqa: E402
import planner as PL  # noqa: E402
import core as D  # noqa: E402

ROOT = P.ROOT
CAP, MIN_SCORE = 7, 50
MIN_SEC, MAX_SEC, IDEAL = 15.0, 55.0, (25.0, 45.0)
MAX_VIDEO_SEC = 4 * 3600   # guard: a 4 h ceiling keeps one job from running all night by mistake
MIN_VIDEO_SEC = 60
GAP = 0.6                  # a pause longer than this is dead air, and a jump cut in the short

FILLER = {"um", "uh", "so", "and", "but", "yeah", "okay", "ok", "like", "anyway", "well", "alright", "right"}
PRONOUN = {"he", "she", "they", "it", "that", "this", "those", "these", "him", "her", "them"}
BACKREF = re.compile(r"\b(as i said|like i said|earlier|remember when|that one|the other one|as you know)\b", re.I)
PUNCHY = re.compile(r"\b(best|worst|never|only|first|most|biggest|crazy|insane|secret|wait|look at|oh my god|no way|"
                    r"\d+)\b", re.I)
TURN = re.compile(r"\b(but|turns out|then|until|actually|suddenly|instead)\b", re.I)
EMOTION = re.compile(r"\b(love|amazing|awesome|wow|delicious|holy|incredible|ridiculous|terrible|hate|crazy|beautiful|"
                     r"perfect|unbelievable|insane|favorite|favourite)\b", re.I)
LAUGH = re.compile(r"\b(ha(ha)+|lol|\[laugh\w*\]|laughs?)\b", re.I)
SWEAR = P.SWEAR  # one list for the rating and the render's beep


def clean(w):
    return re.sub(r"[^\w']", "", w.lower())


# ---------------------------------------------------------------- inputs

def check_video(video):
    """Guard: a video file inside the project, of a sane length, with sound. Returns (path, probe)."""
    p = (ROOT / video).resolve()
    if not p.is_relative_to(ROOT) or not p.is_file():
        sys.exit(f"not a file inside the project: {video}")
    if p.suffix.lower() not in P.VIDEO:
        sys.exit(f"not a video ({', '.join(sorted(P.VIDEO))}): {p.name}")
    if any(part.startswith(".") or part in ("venv", "node_modules") for part in p.relative_to(ROOT).parts):
        sys.exit(f"not a footage location: {video}")
    info = P.probe(p)
    if not MIN_VIDEO_SEC <= info["sec"] <= MAX_VIDEO_SEC:
        sys.exit(f"{p.name} is {info['sec'] / 60:.1f} min: long-video clipping takes 1 min to 4 h")
    if not info["audio"]:
        sys.exit(f"{p.name} has no sound: moments are found from what is said")
    return p, info


def sentences(tr):
    """Whisper segments joined into whole sentences (a segment that doesn't end in . ! ? continues into the next)."""
    out, cur = [], []
    segs = tr.get("segments", [])
    for k, s in enumerate(segs):
        ws = [w for w in s.get("words", []) if clean(w[2])]
        cur += ws
        if not cur:
            continue
        nxt = next((x["words"][0][0] for x in segs[k + 1:] if x.get("words")), None)
        stop = re.search(r"[.!?][\"')\]]*$", (ws[-1][2] if ws else s.get("text", "")).strip())
        # whisper sometimes drops all punctuation (lowercase run-on text): a long pause or an 8 s run also ends one
        if stop or (nxt is not None and nxt - cur[-1][1] >= 0.8) or cur[-1][1] - cur[0][0] >= 8:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [{"start": ws[0][0], "end": ws[-1][1], "words": ws, "text": " ".join(w[2] for w in ws)} for ws in out if ws]


class Loud:
    """Momentary loudness (0.1 s steps) with prefix sums, so any window's mean is O(1)."""

    def __init__(self, ts, mom):
        self.step = (ts[1] - ts[0]) if len(ts) > 1 else 0.1
        self.t0 = ts[0] if ts else 0.0
        vals = [m if m == m and m > -70 else None for m in mom]
        self.pre, self.cnt = [0.0], [0]
        for v in vals:
            self.pre.append(self.pre[-1] + (v or 0))
            self.cnt.append(self.cnt[-1] + (v is not None))
        loud = sorted(v for v in vals if v is not None)
        self.median = loud[len(loud) // 2] if loud else -30.0

    def mean(self, a, b):
        i = max(0, int((a - self.t0) / self.step))
        j = min(len(self.pre) - 1, max(i + 1, int((b - self.t0) / self.step)))
        n = self.cnt[j] - self.cnt[i]
        return (self.pre[j] - self.pre[i]) / n if n else None


# ---------------------------------------------------------------- the rating

def rate(sents, loud=None, base_rate=2.5, punct=True):
    """Score a window (list of sentences) 0-100. Returns (score, {signal: points}, [reasons]). base_rate = the video's
    median words per second (energy compares the speaker with himself, not with other people). punct=False: whisper
    wrote this video without punctuation, so sentences end on pauses and an ending is not judged by its full stop."""
    words = [w for s in sents for w in s["words"]]
    a, b = sents[0]["start"], sents[-1]["end"]
    dur = max(0.1, b - a)
    text = " ".join(s["text"] for s in sents)
    first, last = sents[0]["text"], sents[-1]["text"]
    fw = clean(sents[0]["words"][0][2])
    sig, why = {}, []

    h = 6  # hook
    if "?" in first:
        h += 8; why.append("opens with a question")
    if "!" in first:
        h += 6; why.append("opens with energy (!)")
    if PUNCHY.search(first):
        h += 5; why.append(f"punchy opener ({PUNCHY.search(first).group(0)!r})")
    if re.search(r"\byou(r)?\b", first, re.I):
        h += 5; why.append("talks to the viewer")
    if len(sents[0]["words"]) <= 10:
        h += 4
    if fw in FILLER:
        h -= 10; why.append(f"starts with {fw!r}")
    sig["hook"] = max(0, min(25, h))

    p = 0  # payoff
    if re.search(r"[.!?][\"')\]]*$", last.strip()) or not punct:
        p += 8
    else:
        why.append("ends mid-sentence")
    if "!" in last or LAUGH.search(last) or PUNCHY.search(last):
        p += 6; why.append("ends on a punch")
    if TURN.search(text):
        p += 3
    if len(sents[-1]["words"]) <= 12:
        p += 3
    sig["payoff"] = min(20, p)

    rate_ = len(words) / dur  # energy: louder / faster than his own average
    e, db = 10.0, None
    if loud:
        m = loud.mean(a, b)
        db = None if m is None else m - loud.median
        e += 2 * (db or 0)
    e += 10 * (rate_ / max(0.5, base_rate) - 1)
    sig["energy"] = round(max(0, min(20, e)), 1)
    if db is not None and db >= 2:
        why.append(f"{db:+.1f} dB louder than usual")
    if rate_ >= base_rate * 1.2:
        why.append("faster than usual")

    em = 4 * min(3, len(LAUGH.findall(text))) + 2 * text.count("!") + 2 * len(EMOTION.findall(text))
    sig["emotion"] = min(15, em)
    if LAUGH.search(text):
        why.append("laughter")
    if EMOTION.search(text):
        why.append(f"strong words ({', '.join(sorted({x.lower() for x in EMOTION.findall(text)})[:3])})")

    st = 10  # standalone
    if fw in PRONOUN:
        st -= 5; why.append(f"opens with {fw!r} (needs context)")
    if BACKREF.search(text):
        st -= 5; why.append("refers back to something earlier")
    if clean(words[-1][2]) in FILLER:
        st -= 3
    sig["standalone"] = max(0, st)

    dead = sum(max(0.0, w2[0] - w1[1] - GAP) for w1, w2 in zip(words, words[1:]))  # pace
    sig["pace"] = round(max(0.0, 10 * (1 - min(1.0, 3 * dead / dur))) - (3 if rate_ < 1.5 else 0), 1)
    if dead / dur > 0.15:
        why.append(f"{dead:.0f} s of pauses (cut out in the edit)")

    total = sum(sig.values())
    if SWEAR.search(text):
        total -= 5; why.append("swearing (bleeped in the finish: muted + beep)")
    fit = 1.0 if IDEAL[0] <= dur <= IDEAL[1] else 0.9 if MIN_SEC <= dur <= MAX_SEC else 0.8
    return int(round(max(0, min(100, total * fit)))), sig, why


def windows(sents, min_sec=MIN_SEC, max_sec=MAX_SEC):
    """Every run of whole sentences lasting min_sec..max_sec, as (i, j) sentence index ranges [i, j)."""
    out = []
    for i in range(len(sents)):
        for j in range(i + 1, len(sents) + 1):
            d = sents[j - 1]["end"] - sents[i]["start"]
            if d > max_sec:
                break
            if d >= min_sec:
                out.append((i, j))
    return out


def pick(cands, cap=CAP, floor=MIN_SCORE, margin=1.0):
    """Best first, no two overlapping (with a margin), at least `floor`, at most `cap`. cands: dicts with score/start/end."""
    chosen = []
    for c in sorted(cands, key=lambda c: (-c["score"], c["start"])):
        if c["score"] < floor or len(chosen) >= cap:
            continue
        if all(c["end"] + margin <= o["start"] or c["start"] >= o["end"] + margin for o in chosen):
            chosen.append(c)
    return sorted(chosen, key=lambda c: c["start"])


# ---------------------------------------------------------------- the edits

def jump_segments(sents, clip, punch=0.12):
    """Talk segments for a moment: a jump cut at every pause over GAP (dead air goes), alternating a slow push with a
    punch-in so the cuts read as style. Edges sit exactly on word edges (L2)."""
    words = [w for s in sents for w in s["words"]]
    runs, cur = [], [words[0]]
    for w in words[1:]:
        if w[0] - cur[-1][1] > GAP:
            runs.append(cur)
            cur = []
        cur.append(w)
    runs.append(cur)
    merged = []  # a run under 1.2 s joins its neighbour: flicker cuts look like mistakes
    for r in runs:
        if merged and (r[-1][1] - r[0][0] < 1.2 or merged[-1][-1][1] - merged[-1][0][0] < 1.2):
            merged[-1] = merged[-1] + r
        else:
            merged.append(r)
    segs = []
    for k, r in enumerate(merged):
        segs.append({"type": "talk", "clip": clip, "in": r[0][0], "out": r[-1][1], "lead": 0.1, "tail": 0.3,
                     "zoom": [1.0, 1.04] if k % 2 == 0 else 1 + punch})
    return segs


def mmss(t):
    """12:05.3 style (minutes floored: 534.5 s is 8:54.5, never "9:54")."""
    return f"{int(t // 60)}:{t % 60:04.1f}"


def moment_slug(stem, start):
    return f"{P.slug(stem)[:40]}-{int(start // 60):02d}m{int(start % 60):02d}"


def clip(video, client, force=False, render=True, youtube=True):
    if not D.SAFE.match(client) or not (ROOT / client).is_dir():
        sys.exit(f"unknown client: {client}")
    vp, info = check_video(video)
    stem = vp.stem
    cdir = ROOT / client / "clips" / P.slug(stem)
    cdir.mkdir(parents=True, exist_ok=True)
    job = P.Job("clip", client, P.slug(stem), 5, model="whisper large-v3-turbo + rating + qwen (local)")
    try:
        tp = cdir / "transcript.json"
        tr = PL.load(tp)
        if not tr or tr.get("sec") != info["sec"]:
            job.step(0, f"transcribing {vp.name} ({info['sec'] / 60:.0f} min)")
            model = P.load_whisper()
            tr = P.transcribe(model, vp, on_segment=lambda t: job.step(0, f"transcribing {vp.name}: {t / 60:.1f} / "
                                                                            f"{info['sec'] / 60:.0f} min"),
                               language=P.PR.get(client)["language"])
            del model
            tp.write_text(json.dumps(tr), encoding="utf-8")
        job.step(1, "measuring loudness")
        ts, mom, _ = P.momentary(vp)
        loud = Loud(ts, mom)
        sents = sentences(tr)
        if not sents:
            sys.exit(f"{vp.name}: no speech found")
        nw = sum(len(s["words"]) for s in sents)
        base = nw / max(1.0, sum(s["end"] - s["start"] for s in sents))
        punct = sum(len(re.findall(r"[.!?]", s["text"])) for s in sents) >= nw / 40  # about one stop per 40 words or more
        job.step(2, f"rating {len(sents)} sentences")
        cands = []
        for i, j in windows(sents):
            sc, sig, why = rate(sents[i:j], loud, base, punct)
            cands.append({"i": i, "j": j, "start": sents[i]["start"], "end": sents[j - 1]["end"], "score": sc,
                          "signals": sig, "reasons": why, "text": " ".join(s["text"] for s in sents[i:j])[:300]})
        mo = P.PR.get(client)["moments"]  # the profile's moment rules (guide.md "Moments" documents them)
        chosen = pick(cands, cap=int(mo.get("cap", CAP)), floor=float(mo.get("min_score", MIN_SCORE)))
        for c in chosen:
            c["vid"] = moment_slug(stem, c["start"])
        top = sorted(cands, key=lambda c: -c["score"])[:30]
        (cdir / "moments.json").write_text(json.dumps({"video": str(vp.relative_to(ROOT)).replace("\\", "/"),
                                                       "sec": info["sec"], "rated": len(cands), "cap": CAP, "floor": MIN_SCORE,
                                                       "chosen": chosen, "top": top, "ts": time.time()}, indent=1), encoding="utf-8")
        print(f"{len(cands)} windows rated; {len(chosen)} good moments (score >= {MIN_SCORE}, at most {CAP}): "
              + ", ".join(f"{mmss(c['start'])} = {c['score']}" for c in chosen))
        job.step(3, f"planning {len(chosen)} shorts")
        made = []
        L = PL.learned_of(client)
        for k, c in enumerate(chosen, 1):
            d = make_edit(vp, tr, sents, c, client, k, len(chosen), L, force, youtube)
            if d:
                made.append(d)
        job.step(4, "queueing the cuts")
    finally:
        job.close()
        P.free_gpu_models()
    print(f"made {len(made)} moment edits" + (f": {', '.join(Path(d).name for d in made)}" if made else ""))
    if render and made:
        P.queue(["render", *made])
    return made


def make_edit(vp, tr, sents, c, client, k, n, L, force, youtube):
    vid = moment_slug(vp.stem, c["start"])
    edir = ROOT / client / "edits" / vid
    if (edir / "edit.json").exists() and not force:
        print(f"  {vid}: already planned (kept as it is)")
        return None
    if (edir / "approved.json").exists() or (ROOT / client / "notes" / f"{vid}.jsonl").exists():
        print(f"  {vid}: has notes or an approval: never replaced")
        return None
    edir.mkdir(parents=True, exist_ok=True)
    footage = str(vp.parent.relative_to(ROOT)).replace("\\", "/")
    ms = sents[c["i"]:c["j"]]
    # only the moment's part of the transcript: captions and the word checks need nothing else
    part = {**{x: tr[x] for x in ("sec", "res", "audio")},
            "segments": [s for s in tr["segments"] if s["end"] >= c["start"] - 1 and s["start"] <= c["end"] + 1]}
    (edir / "transcripts.json").write_text(json.dumps({vp.name: part}), encoding="utf-8")
    fx = {**L.get("caption_fixes", {}), **PL.load(ROOT / client / "style" / "caption_fixes.json")}
    said = [PL.fix_words(s["text"], fx) for s in ms]
    segs = jump_segments(ms, vp.name)
    sig = c["signals"]
    e = {"title": f"{vp.stem} · moment {k} of {n}", "footage": footage, "max_sec": 60, "free_only": P.PR.get(client)["free_only"],
         "moment": {"video": str(vp.relative_to(ROOT)).replace("\\", "/"), "start": c["start"], "end": c["end"],
                    "score": c["score"], "signals": sig, "reasons": c["reasons"], "rank": k, "of": n},
         "segments": segs}
    if fx:
        e["caption_fixes"] = fx
    if L.get("music") and (P.LIB / L["music"]["file"]).exists():
        e["music"] = PL.fresh_music(L["music"], client, edir, e["free_only"])
        e["music"]["vol"] = min(e["music"].get("vol", 0.3), 0.2)  # all talk: the bed stays low
    if youtube:
        e["youtube"] = PL.youtube_text(vp.parent.name, "", said, L.get("youtube_examples", []), client)  # no place: none is guessed
    import editops as E
    prefs_said = []
    E.apply_prefs(e, L.get("prefs", {}), prefs_said)  # the user's editor habits (caption style, watermark, levels)
    hook = (e.get("youtube") or {}).get("screen") or " ".join(said[0].split()[:6])
    e["titles"] = [{"text": hook, "at": 0.2, "dur": 2.6}]
    e["plan"] = "\n".join([
        f"Moment {k} of {n} from {vp.name}, {mmss(c['start'])}-{mmss(c['end'])} "
        f"({c['end'] - c['start']:.0f} s, {len(segs)} jump cuts on the pauses).",
        f"Score {c['score']}/100: " + ", ".join(f"{name} {v:g}" for name, v in sig.items()) + ".",
        "Why: " + ("; ".join(c["reasons"]) or "steady, clear talk") + ".",
        *prefs_said,
        f"Says: \"{' '.join(said)[:240]}\""])
    (edir / "clips.md").write_text(f"# {e['title']}\na moment of a long video\nfootage: {footage}\n\n" + "\n".join(
        f"[{s['start']:.1f}-{s['end']:.1f}] {t}" for s, t in zip(ms, said)) + "\n", encoding="utf-8")
    chk = json.loads(json.dumps({**e, "_edir": str(edir.relative_to(ROOT))}))
    trs = {vp.name: part}
    P.snap_talk(chk, trs)
    P.validate(chk, vp.parent, trs)  # the same checks render runs: never inside a word, assets free-only, ...
    (edir / "edit.json").write_text(json.dumps(e, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"  {vid}: score {c['score']}, {len(segs)} segments")
    return str(edir.relative_to(ROOT))


def selftest():
    W = lambda t0, text: [[t0 + i * 0.4, t0 + i * 0.4 + 0.35, w] for i, w in enumerate(text.split())]  # noqa: E731
    S = lambda t0, text: {"start": t0, "end": W(t0, text)[-1][1], "words": W(t0, text), "text": text}  # noqa: E731
    hooky = [S(0, "Have you ever seen the biggest pint in Idaho?"), S(4, "This thing is insane, wow!"),
             S(7, "Turns out it was the best one we had.")]
    flat = [S(0, "so um and then we went over there."), S(4, "it was okay i guess and"), S(7, "like i said earlier and")]
    a, sa, wa = rate(hooky)
    b, sb, wb = rate(flat)
    assert a > b + 25, (a, sa, wa, b, sb, wb)
    assert "opens with a question" in wa and "starts with 'so'" in wb and "refers back to something earlier" in wb
    assert all(0 <= v for v in sa.values()) and sa["hook"] <= 25 and sa["payoff"] <= 20 and sa["emotion"] <= 15
    for sw in ("It was such a clusterfuck.", "Holy shit that's good.", "Damn, that's spicy."):
        assert any("swearing" in r for r in rate([S(0, sw), S(4, "We had a great time there.")])[2]), sw
    # windows: whole sentences only, inside the length limits
    sents = [S(i * 6.0, "one two three four five six seven eight nine ten.") for i in range(30)]
    ws = windows(sents)
    assert ws and all(MIN_SEC <= sents[j - 1]["end"] - sents[i]["start"] <= MAX_SEC for i, j in ws)
    # pick: at most 7, never overlapping, nothing under the floor
    cands = [{"start": i * 10.0, "end": i * 10.0 + 30, "score": 90 - i} for i in range(40)] + [{"start": 900, "end": 930, "score": 10}]
    ch = pick(cands)
    assert len(ch) <= CAP and all(x["score"] >= MIN_SCORE for x in ch)
    assert all(x["end"] + 1 <= y["start"] for x, y in zip(ch, ch[1:])), ch
    assert len(pick(cands, cap=3)) == 3 and pick([{"start": 0, "end": 30, "score": 49}]) == []
    # jump cuts: a cut at every long pause, edges on words, no flicker segments
    js = jump_segments([S(0, "a b c d e f."), S(6, "g h i j k l.")], "x.mov")
    assert len(js) == 2 and js[0]["in"] == 0 and js[1]["in"] == 6 and all(s["out"] - s["in"] >= 1.2 for s in js)
    assert sentences({"segments": [{"text": "we went", "words": [[0, .2, "we"], [.2, .4, "went"]]},
                                   {"text": "there.", "words": [[.5, .8, "there."]]}]})[0]["text"] == "we went there."
    runon = {"segments": [{"text": "yeah i like it", "words": [[i * 2.0 + j * .3, i * 2.0 + j * .3 + .25, w] for j, w in
                                                               enumerate("yeah i like it".split())]} for i in range(20)]}
    plain = [S(0, "i love this place it is delicious"), S(4, "we came back for the wings")]
    assert rate(plain, punct=False)[1]["payoff"] > rate(plain)[1]["payoff"] and "ends mid-sentence" not in rate(plain, punct=False)[2]
    assert len(sentences(runon)) >= 4 and max(s["end"] - s["start"] for s in sentences(runon)) <= 10, "run-on text must still split"
    assert moment_slug("City Trip FULL", 192.4) == "city-trip-full-03m12" and mmss(534.5) == "8:54.5"
    lo = Loud([0.1 * i for i in range(100)], [-20.0] * 50 + [-10.0] * 50)
    assert abs(lo.mean(5, 9) - -10) < 0.01 and lo.median in (-20.0, -10.0)
    for bad in ("../outside.mp4", "tools/engine.py", "venv/pyvenv.cfg", "C:/Windows/win.ini"):
        try:
            check_video(bad)
            raise AssertionError(f"accepted {bad}")
        except SystemExit:
            pass
    print("clipper selftest ok")


if __name__ == "__main__":
    selftest()

"""The local planner: writes edit.json from the footage's transcripts + concept map + what the user approved before.

    venv\\Scripts\\python.exe tools\\pipeline.py learn [Client]           -> <Client>/style/learned.json
    venv\\Scripts\\python.exe tools\\pipeline.py plan <edit dir> [--force]  -> <edit dir>/edit.json (the cut + finish plan)

learn  reads every APPROVED version (the plan the user signed off, renders/vN.edit.json) and keeps the numbers that made
       them: length, how many talk/b-roll/photo segments, hold lengths, push sizes, where the sound hits go and which
       files, the music and its levels, title timing, how much of the footage gets used, plus how far each first
       version was from the approved one. Re-run after every approval (finalize does it), so the defaults follow the
       user's taste and more edits are right the first time.
plan   applies those numbers with the rules in <Client>/style/shorts.md and LESSONS.md: intro talk (whole sentences,
       never inside a word), the footage roll in shooting order with uneven holds, the photo slideshow together, the
       outro line or a closing sound. Skips what the user removed, silent clips that look like people talking (L8),
       selfies and close-ups (L10), near-duplicate photos (L16). The YouTube title/description come from the local
       text model (Ollama) when it runs. Nothing here needs Claude.
"""
import json, re, statistics, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline as P  # noqa: E402
import profiles as PR  # noqa: E402

ROOT = P.ROOT


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is None else default


def img_no(name):
    m = re.search(r"(\d+)", name)
    return int(m.group(1)) if m else 0


def seg_sec(s):
    return float(s["dur"]) if s.get("type") == "photo" else float(s["out"]) - float(s["in"])


def push(s):
    z = s.get("zoom", 1.0)
    return abs(float(z[1]) - float(z[0])) if isinstance(z, list) else 0.0


def q(xs, p):
    """p-quantile of a list (0..1), None when empty."""
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))], 2)


def mode(xs):
    return statistics.mode(xs) if xs else None


def city_tag(folder, cities=()):
    """The last word of a footage folder when it's a city tag ('Maple Brewing CDA' -> 'CDA'); cities = the profile's."""
    w = folder.split()
    return w[-1] if len(w) > 1 and (w[-1].isupper() or w[-1] in cities) else ""


# ---------------------------------------------------------------- learn

def approved_plans(client, exclude=()):
    """(vid, approved plan, first plan, footage folder name) for every approved video of a client."""
    out = []
    for ed in sorted((ROOT / client / "edits").glob("*/")):
        a = load(ed / "approved.json")
        if not a.get("version") or ed.name in exclude:
            continue
        rdir = ROOT / client / "renders" / ed.name
        plan = load(rdir / f"v{a['version']}.edit.json")
        if not plan.get("segments") or plan.get("moment"):  # moments of long videos are talk-only: they'd skew trip shorts
            continue
        firsts = sorted(rdir.glob("v*.edit.json"), key=lambda p: int(re.sub(r"\D", "", p.name.split(".")[0]) or 0))
        first = load(firsts[0]) if firsts else plan
        out.append((ed.name, plan, first, Path(plan.get("footage", "")).name.replace("done ", "", 1), ed))
    return out


def hand_prefs(client, exclude=()):
    """Habits from the editor: every video's handedits.jsonl (what each save changed), oldest first."""
    import editops as E
    rows = []
    for f in sorted((ROOT / client / "edits").glob("*/handedits.jsonl")):
        if f.parent.name in exclude:
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                x = json.loads(line)
            except ValueError:
                continue
            if x.get("changes"):
                rows.append((x.get("ts", 0), f.parent.name, x["changes"]))
    return E.prefs_from([(v, d) for _, v, d in sorted(rows, key=lambda r: r[0])])


def learned_of(client):
    """The profile's learned defaults; a new profile (nothing approved yet) starts from the shipped General ones."""
    return (load(ROOT / client / "style" / "learned.json") or (learn(client) if approved_plans(client) else None)
            or load(PR.TEMPLATE / "style" / "learned.json"))


def learn(client, exclude=(), write=True):
    rows = approved_plans(client, exclude)
    if not rows:
        sys.exit(f"{client}: no approved videos to learn from yet")
    cities = PR.get(client)["cities"]
    L = {"client": client, "n": len(rows), "from": [r[0] for r in rows], "updated": time.strftime("%Y-%m-%d %H:%M")}
    by = {"talk": [], "broll": [], "photo": []}
    counts = {k: [] for k in by}
    pushes, broll_in, totals, covers, talk_total, used_broll, used_photo, broll_vol, talk_share = [], [], [], [], [], [], [], [], []
    sfx_roles = {"first_broll": [], "first_photo": [], "last": []}
    has_role = {k: 0 for k in sfx_roles}
    music, amb, titles, shapes, yt, delta, trans, fixes = [], [], [], [], [], [], 0, {}
    for vid, plan, first, folder, ed in rows:
        segs = plan["segments"]
        types = [s.get("type", "talk") for s in segs]
        for s in segs:
            t = s.get("type", "talk")
            by[t].append(round(seg_sec(s), 2))
            if push(s):
                pushes.append(round(push(s), 3))
            if t == "broll":
                broll_in.append(float(s["in"]))
                broll_vol.append(float(s.get("vol", 1.0)))
            if t == "talk":
                covers.append(len(s.get("cover", [])))
            trans += bool(s.get("transition"))
        for k in counts:
            counts[k].append(types.count(k))
        totals.append(round(sum(seg_sec(s) for s in segs), 1))
        talk_total.append(round(sum(seg_sec(s) for s in segs if s.get("type", "talk") == "talk"), 1))
        tr = load(ed / "transcripts.json")
        n_clips = sum(1 for c, t in tr.items() if c.lower().endswith((".mov", ".mp4")))
        said = sum(b - a for c in talk_clips(tr) for a, b, *_ in lines(tr[c]))
        if said:  # how much of what he says on camera makes the cut: talk-heavy places keep more talk
            talk_share.append(min(1.0, talk_total[-1] / said))
        foot = ROOT / plan.get("footage", "")
        n_photos = sum(1 for p in foot.iterdir() if p.suffix.lower() in P.PHOTO) if foot.is_dir() else 0
        clips_used = {s.get("clip") for s in segs if s.get("clip")} | {c["clip"] for s in segs for c in s.get("cover", [])}
        if n_clips:
            used_broll.append(round(len(clips_used) / n_clips, 2))
        if n_photos:
            used_photo.append(round(types.count("photo") / n_photos, 2))
        roles = {"first_broll": next((s for s in segs if s.get("type") == "broll"), None),
                 "first_photo": next((s for s in segs if s.get("type") == "photo"), None), "last": segs[-1]}
        for k, s in roles.items():
            if s and "sfx" in s:
                has_role[k] += 1
                sfx_roles[k].append((s["sfx"]["file"].replace("\\", "/"), s["sfx"].get("vol", 0.5)))
        if plan.get("music"):
            m = plan["music"]
            music.append((m["file"].replace("\\", "/"), m.get("vol", 0.3), m.get("duck", 0.1), m.get("start", 0)))
        if plan.get("ambience"):
            amb.append((plan["ambience"]["file"].replace("\\", "/"), plan["ambience"].get("level", -28)))
        for t in plan.get("titles", []):
            if not t.get("center"):
                titles.append({"at": t["at"], "dur": t["dur"], "text": t["text"], "folder": folder})
        shape = re.sub(r"(.)\1+", r"\1", "".join({"talk": "T", "broll": "B", "photo": "P"}[t] for t in types))
        shapes.append(shape)
        if plan.get("youtube", {}).get("title"):
            yt.append(plan["youtube"])
        for k, v in plan.get("caption_fixes", {}).items():  # whisper mishears the user corrected ("Rory" -> "Brewery")
            fixes[(k, v)] = fixes.get((k, v), 0) + 1
        delta.append({"vid": vid, "first_sec": round(sum(seg_sec(s) for s in first["segments"]), 1),
                      "approved_sec": totals[-1], "first_segs": len(first["segments"]), "approved_segs": len(segs)})
    rf = lambda xs: (xs[0], xs[1]) if xs else None  # noqa: E731
    L.update(
        total_sec={"p25": q(totals, .25), "median": q(totals, .5), "p75": q(totals, .75), "max": max(totals)},
        max_sec=max(r[1].get("max_sec", 60) for r in rows),
        counts={k: {"median": q(v, .5), "p75": q(v, .75), "max": max(v)} for k, v in counts.items()},
        hold={k: {"p25": q(v, .25), "median": q(v, .5), "p75": q(v, .75), "max": max(v) if v else None} for k, v in by.items()},
        talk_sec={"median": q(talk_total, .5), "p75": q(talk_total, .75), "max": max(talk_total)}, talk_share=q(talk_share, .5) or 0.6,
        broll_in=q(broll_in, .5) or 0.5, broll_vol=q(broll_vol, .5) if broll_vol else 1.0,
        push={"median": q(pushes, .5) or 0.06, "p75": q(pushes, .75) or 0.08},
        covers_per_talk=q(covers, .75) or 0,
        clips_used=q(used_broll, .5), photos_used=q(used_photo, .5),
        sfx={k: {"rate": round(has_role[k] / len(rows), 2), "file": rf(mode(v)) if v else None} for k, v in sfx_roles.items()},
        music=dict(zip(("file", "vol", "duck", "start"), mode(music))) if music else None,
        ambience=dict(zip(("file", "level"), mode(amb))) if amb else None,
        title={"at": q([t["at"] for t in titles], .5), "dur": q([t["dur"] for t in titles], .5),
               "drops_city": round(sum(1 for t in titles if city_tag(t["folder"], cities) and city_tag(t["folder"], cities) not in t["text"])
                                  / max(1, sum(1 for t in titles if city_tag(t["folder"], cities))), 2)},
        shape=mode(shapes), shapes=sorted(set(shapes)), transitions=round(trans / len(rows), 2),
        youtube_examples=yt[-4:], first_vs_approved=delta,
        # only mishears that came back in 2+ approved edits: one video's fix ("old" -> "only") would break other captions
        caption_fixes={k: v for (k, v), n in fixes.items() if n >= 2},
        prefs=hand_prefs(client, exclude))
    if write:
        out = ROOT / client / "style" / "learned.json"
        P.write_json(out, L)
        print(f"learned from {len(rows)} approved edits -> {out.relative_to(ROOT)}")
        g = PR.write_learned(client, guide_lines(L))  # the same, as readable lines in the guide log
        print(f"guide updated -> {g.relative_to(ROOT)}")
    return L


def guide_lines(L):
    """learned.json as plain guide lines per section (guide.md): what the approved videos and hand edits show, with
    how many videos each line comes from, so a person, the local model or a coordinator can read and follow it."""
    n, pf = L.get("n", 0), L.get("prefs", {})
    f = lambda x: Path(x).stem if x else "none"  # noqa: E731
    hv = lambda k: f" (your hand edits, {pf[k]['n']} videos)" if k in pf else ""  # noqa: E731
    t, h = L.get("total_sec", {}), L.get("hold", {})
    out = {"pacing": [f"From {n} approved videos: length {t.get('p25')}-{t.get('p75')} s, median {t.get('median')} s; never over {L.get('max_sec')} s."]
           + [f"{k} holds {v.get('p25')}-{v.get('p75')} s (median {v.get('median')} s)." for k, v in h.items() if v.get("median")]
           + [f"Speech is {round(100 * L.get('talk_share', 0))}% of the video; pushes zoom {L.get('push', {}).get('median')}-{L.get('push', {}).get('p75')}.",
              f"Most common shape: {L.get('shape')} (T talk, B b-roll, P photos)."]
           + ([f"Trim to about {pf['length']['value']} s{hv('length')}."] if "length" in pf else []),
           "captions": ([f"Caption style {pf['caption_style']['value']}{hv('caption_style')}."] if "caption_style" in pf else [])
           + [f"Write \"{v}\" when whisper hears \"{k}\"." for k, v in L.get("caption_fixes", {}).items()]
           + (["Captions off" + hv("captions_off")] if "captions_off" in pf else []),
           "titles": ([f"Title at {L['title']['at']} s for {L['title']['dur']} s."] if (L.get("title") or {}).get("at") else [])
           + ([f"Watermark {json.dumps(pf['watermark']['value'], ensure_ascii=False)}{hv('watermark')}."] if "watermark" in pf else []),
           "bleeps": [f"Bleep {'on' if pf['bleep']['value'] else 'off'}{hv('bleep')}."] if "bleep" in pf else [],
           "sfx": [f"{k.replace('_', ' ')}: {round(100 * v['rate'])}% of videos" + (f", usually {f(v['file'][0])} at {v['file'][1]}" if v.get("file") else "") + "."
                   for k, v in (L.get("sfx") or {}).items() if v.get("rate")]
           + ([f"Added sounds at volume {pf['sfx_vol']['value']}{hv('sfx_vol')}."] if "sfx_vol" in pf else [])
           + ([f"Transition {pf['transition']['value']}{hv('transition')}."] if "transition" in pf else []),
           "music": ([f"Usually {f(L['music']['file'])} at {L['music']['vol']}, ducked to {L['music']['duck']}, from {L['music']['start']} s."] if L.get("music") else [])
           + ([f"Music at {pf['music_vol']['value']}{hv('music_vol')}."] if "music_vol" in pf else [])
           + ([f"Ambience {f(L['ambience']['file'])} at {L['ambience']['level']} LUFS under silent b-roll."] if L.get("ambience") else []),
           "youtube": [f"{len(L.get('youtube_examples', []))} approved titles kept as examples, latest: \"{L['youtube_examples'][-1]['title']}\"."]
           if L.get("youtube_examples") else []}
    return {k: v or ["Nothing learned yet."] for k, v in out.items() if k != "moments"}



# ---------------------------------------------------------------- plan

CLOSER = re.compile(r"\b(cheers|see (you|ya)|that'?s it|next stop|until next|bye|on to the next|catch you)\b", re.I)
UNFLATTERING = re.compile(r"\b(selfie|close-up of (a|his|the) (man'?s )?face)\b", re.I)                  # L10
TALKING = re.compile(r"\b(talk|speak|conversation|chatting|interview)\w*", re.I)                         # L8
STOP = set("a an the of in on at and with is are to his her their its for by from this that man woman people".split())


def title_of(folder, cities=()):
    """The place name the user puts on screen: no city tag, no 'Restaurant'/'Hotel', and 'Brewing' only on short names
    (e.g. 'Maple Brewing', 'Red Fox', 'Old Mill', 'Petit-Bistro')."""
    w = folder.replace("_", "'").split()
    if city_tag(folder, cities) and len(w) > 2:  # "Downtown Springfield" keeps its city: it is the name
        w = w[:-1]
    w = [x for x in w if x not in ("Restaurant", "Hotel")] or w
    if len(w) >= 3 and w[-1] == "Brewing":
        w = w[:-1]
    return " ".join(w)


def fix_words(text, fixes):
    """Apply the user's whisper corrections word by word ("Rory number four" -> "Brewery number four")."""
    low = {k.lower(): v for k, v in fixes.items()}
    return re.sub(r"[A-Za-z']+", lambda m: low.get(m.group(0).lower(), m.group(0)), text)


def tag(s):
    return "#" + re.sub(r"[^a-z0-9]", "", s.lower())


def words_of(c):
    return {w for w in re.findall(r"[a-z']+", c.lower()) if w not in STOP and len(w) > 2}


def similar(a, b):
    a, b = words_of(a), words_of(b)
    return len(a & b) / max(1, len(a | b))


def talk_clips(tr):
    """Clips where the host talks to camera: about a word a second or more (same rule as the app's clip list)."""
    return [c for c, t in tr.items() if t.get("sec") and sum(len(s.get("words", [])) for s in t.get("segments", [])) / t["sec"] >= 1]


def lines(t, min_words=3):
    """Whole sentences of a talk clip as (start, end, text, n_words): edges exactly on word edges (L2)."""
    out = []
    for s in t.get("segments", []):
        ws = [w for w in s.get("words", []) if w[2].strip(".,?! ")]
        if len(ws) >= min_words:
            out.append((ws[0][0], ws[-1][1], " ".join(w[2] for w in ws).strip(), len(ws)))
    return out


def holds(h, n, seed):
    """n uneven hold lengths cycling through the learned quantiles (L12: uneven, longest now and then)."""
    cyc = [h["median"], h["p75"], h["p25"], min(h["max"] or h["p75"], round(h["p75"] * 1.25, 2)), h["p25"], h["median"]]
    return [cyc[(seed + i) % len(cyc)] for i in range(n)]


def spread(items, n):
    """n items picked evenly across a list (keeps shooting order)."""
    if n <= 0 or not items:
        return []
    if n >= len(items):
        return list(items)
    return list(dict.fromkeys(items[round(i * (len(items) - 1) / max(1, n - 1))] for i in range(n)))


def plan(edit_dir, force=False, learned=None, youtube=True):
    edir = (ROOT / edit_dir).resolve()
    client = edir.parent.parent.name
    prof = PR.get(client)
    if (edir / "edit.json").exists() and not force:
        sys.exit(f"{edir.name} already has a plan (edit.json): pass --force to replace it")
    tr = load(edir / "transcripts.json")
    if not tr:
        sys.exit(f"{edir.name}: run prep first (no transcripts)")
    cmap, excl = load(edir / "map.json"), load(edir / "excluded.json")
    m = re.search(r"^footage: (.+)$", P.read_text(edir / "clips.md"), re.M)
    footage = m.group(1).strip().replace("\\", "/")
    src = (ROOT / footage).resolve()
    folder = src.name.replace("done ", "", 1)
    L = learned or learned_of(client)
    seed = sum(map(ord, edir.name))
    notes = []

    def seen(name):
        c = cmap.get("clips", {}).get(name, {})
        return " ".join([c.get("summary", "")] + [f.get("caption", "") for f in c.get("frames", [])])

    clips = sorted((c for c in tr if c not in excl), key=img_no)
    talk, broll = [], []
    for c in clips:
        t = tr[c]
        words = sum(len(s.get("words", [])) for s in t.get("segments", []))
        if t.get("sec", 0) and words / t["sec"] >= 1:
            talk.append(c)
        elif t.get("sec", 0) >= 1.8:
            silent = cmap.get("clips", {}).get(c, {}).get("silent")
            if silent and TALKING.search(seen(c)):
                notes.append(f"Skipped {c}: silent, but it looks like people talking (L8).")
            elif UNFLATTERING.search(cmap.get("clips", {}).get(c, {}).get("summary", "")):
                notes.append(f"Skipped {c}: a selfie / close-up (L10).")
            else:
                broll.append(c)

    # talk: whole sentences in shooting order, up to the learned talk time; the arrival line always, a sign-off at the end
    pieces = [(c, *ln) for c in talk for ln in lines(tr[c])]
    said = sum(p[2] - p[1] for p in pieces)
    # the share of his talk the user keeps, within the talk time approved shorts actually have
    budget = min(said * (L.get("talk_share") or 0.6), (L["talk_sec"]["median"] or 30) * 1.25)
    closer = next((p for p in reversed(pieces) if CLOSER.search(p[3])), None)
    chosen, used = [], 0.0
    for i, p in enumerate(pieces):
        if p is closer:
            continue
        if i == 0 or used + (p[2] - p[1]) <= budget:
            chosen.append(p)
            used += p[2] - p[1]
    segs_talk, said = [], None
    for c, a, b, text, n in chosen:  # sentences that follow each other with a short pause play as one segment
        last = segs_talk[-1] if segs_talk else None
        if last and last["clip"] == c and a - last["out"] <= 1.5 and b - last["in"] <= (L["hold"]["talk"]["max"] or 15):
            last["out"], last["_text"] = b, last["_text"] + " " + text
        else:
            segs_talk.append({"type": "talk", "clip": c, "in": a, "out": b, "_text": text})

    # b-roll: the learned share of the footage, spread evenly in shooting order, uneven holds
    want = max(1, round((L["clips_used"] or 0.7) * len(clips)) - len({s["clip"] for s in segs_talk}))
    segs_broll = []
    for c, d in zip(spread(broll, want), holds(L["hold"]["broll"], len(broll), seed)):
        sec = tr[c]["sec"]
        a = L["broll_in"] if sec >= L["broll_in"] + 1.5 else 0.0
        b = round(min(sec - 0.05, a + d), 2)
        if b - a >= 1.0:
            segs_broll.append({"type": "broll", "clip": c, "in": a, "out": b, "vol": L.get("broll_vol", 1.0)})

    # photos: all together at the end (L11), no near-duplicates (L16), no selfies/close-ups (L10)
    photos = []
    for p in sorted((p for p in src.iterdir() if p.suffix.lower() in P.PHOTO and p.name not in excl), key=lambda p: img_no(p.name)):
        cap = cmap.get("photos", {}).get(p.name, {}).get("caption", "")
        if UNFLATTERING.search(cap):
            notes.append(f"Skipped {p.name}: a selfie / close-up (L10).")
        elif photos and cap and similar(cap, photos[-1][1]) > 0.55:
            notes.append(f"Skipped {p.name}: near-duplicate of {photos[-1][0]} (L16).")
        else:
            photos.append((p.name, cap))
    n_ph = min(round((L["photos_used"] or 0.5) * len(photos)), L["counts"]["photo"].get("p75") or 4) if photos else 0
    ph = spread(photos, max(1, n_ph) if photos else 0)
    h = L["hold"]["photo"]
    segs_photo = [{"type": "photo", "photo": n, "dur": [h["p75"], h["median"]][i % 2] if h["p75"] else 3.0} for i, (n, _) in enumerate(ph)]

    # order: talk and b-roll in shooting order, then the slideshow, then the sign-off if he has one
    segs = sorted(segs_talk + segs_broll, key=lambda s: (img_no(s["clip"]), s["in"])) + segs_photo
    if closer:
        segs.append({"type": "talk", "clip": closer[0], "in": closer[1], "out": closer[2], "_text": closer[3]})
    # never over max_sec, nor much over the length the user keeps trimming to: drop from the middle (b-roll first, then
    # talk), never the opening line or the sign-off
    cap = min(L["max_sec"], (L.get("prefs", {}).get("length") or {}).get("value", 1e9) * 1.15)
    while sum(seg_sec(s) for s in segs) > cap:
        mid = [s for s in segs if s["type"] == "broll"] or [s for s in segs[1:] if s["type"] == "talk" and s.get("_text") != (closer or [0] * 4)[3]]
        if not mid:
            break
        segs.remove(mid[len(mid) // 2])
    if not segs:
        sys.exit(f"{edir.name}: nothing usable in the footage")

    # light pushes, alternating direction; a bigger push on photos (shorts.md)
    for i, s in enumerate(segs):
        z = L["push"]["p75"] if s["type"] == "photo" else L["push"]["median"]
        s["zoom"] = [1.0, round(1 + z, 3)] if i % 2 == 0 else [round(1 + z, 3), 1.0]

    # finish keys (they wait for the cut approval): sound hits where the user usually puts them, music, ambience
    roles = {"first_broll": next((s for s in segs if s["type"] == "broll"), None),
             "first_photo": next((s for s in segs if s["type"] == "photo"), None), "last": segs[-1]}
    for role, s in roles.items():
        f = L["sfx"].get(role, {})
        if s and f.get("file") and f["rate"] >= 0.3 and (P.LIB / f["file"][0]).exists():
            s["sfx"] = {"file": f["file"][0], "vol": f["file"][1]}
    e = {"footage": footage, "max_sec": L["max_sec"], "free_only": prof["free_only"],
         "titles": [{"text": title_of(folder), "at": L["title"]["at"] or 2.0, "dur": L["title"]["dur"] or 2.8}]}
    if L.get("music") and (P.LIB / L["music"]["file"]).exists():
        e["music"] = fresh_music(L["music"], client, edir, e["free_only"])
    quiet = [s["clip"] for s in segs if s["type"] == "broll" and P.silent(src, s)]
    if quiet and L.get("ambience"):
        e["ambience"] = dict(L["ambience"])
    e["segments"] = [{k: v for k, v in s.items() if not k.startswith("_")} for s in segs]
    import editops as E
    E.apply_prefs(e, L.get("prefs", {}), notes)  # what the user always changes by hand starts that way

    total = sum(seg_sec(s) for s in segs)
    # whisper corrections for captions + text: learned ones (recurring in approved edits) + the client's always-apply list
    # (<client>/style/caption_fixes.json: channel-wide words like his "brewery number four" heard as "Rory")
    fx = {k: v for k, v in {**L.get("caption_fixes", {}), **load(ROOT / client / "style" / "caption_fixes.json")}.items() if v}
    if fx:
        e["caption_fixes"] = fx
    said = [fix_words(s["_text"], fx) for s in segs if s.get("_text")]
    e["plan"] = "\n".join(
        [f"Planned by the local planner from {L['n']} approved edits ({time.strftime('%Y-%m-%d')}), about {total:.0f} s "
         f"(approved shorts: median {L['total_sec']['median']} s).",
         f"Talk ({len(said)}): " + " / ".join(f'"{t[:80]}"' for t in said),
         f"Footage roll: {len(segs_broll)} b-roll clips in shooting order; slideshow: {len(segs_photo)} photos at the end."
         + (" Sign-off line last." if closer else " Ends on the closing sound."),
         ("Silent clips used (no recorded sound, bar ambience under them; tell me if any shows people talking): "
          + ", ".join(quiet)) if quiet else "No silent clips used."] + notes)
    if youtube:
        e["youtube"] = youtube_text(folder, title_of(folder, prof["cities"]), said, L.get("youtube_examples", []), client)
    # check it the way render will, before anyone waits for a render
    chk = json.loads(json.dumps({**e, "_edir": str(edir.relative_to(ROOT))}))
    P.snap_talk(chk, tr)
    P.validate(chk, src, tr)
    P.write_json((edir / "edit.json"), e)
    print(f"planned {edir.name}: {len(segs)} segments, {total:.1f} s -> {(edir / 'edit.json').relative_to(ROOT)}")
    return e


YT_PROMPT = """You write the YouTube Shorts title and description for {channel} (host: {host}). Voice: {voice}.
{guide}{where}What {host} says in the short: {said}
Write four short fields, using ONLY what {host} says above (never invent beers, food, people, places or numbers):
- title: max 90 characters, curiosity-driven and conversational, from a real line or moment, a bit of humour.
- hook: one punchy line in {host}'s voice.
- about: {about}
- question: one question for the comments (no emoji).
- screen: the on-screen hook for the first seconds, max 6 words.
Examples of approved text from this channel: {examples}
Answer with JSON only: {{"title": "...", "hook": "...", "about": "...", "question": "...", "screen": "..."}}"""


def assemble(y, place, city, yt=None):
    """The description in the channel's fixed format (shorts.md "YouTube text"): the model writes the words, code the
    layout, so the comment question, the link line, the sign-off and the hashtags are always there and spelled right.
    place "" (a moment of a long video, no known place): no place tag."""
    yt = yt or PR.DEFAULT["youtube"]  # the profile's template; the shipped default has no channel tags
    town = city.split(",")[0] if city else ""
    tags = list(yt.get("tags", [])) + ([tag(place)] if place else []) + ([tag(town)] if town else [])
    q = str(y["question"]).strip().rstrip("👇").strip()
    tail = [x for x in (yt.get("link"), yt.get("sign_off")) if x]
    return "\n".join([str(y["hook"]).strip(), str(y["about"]).strip(), f"{q} 👇", "", *tail, "", " ".join(dict.fromkeys(tags))])


def youtube_text(folder, place, said, examples, client=""):
    """Title + description from the local text model (Ollama, free). Unloaded right after (user rule). If the model
    isn't running, a plain draft marked for review is written instead (the plan still renders)."""
    prof = PR.get(client)
    city = prof["cities"].get(city_tag(folder, prof["cities"]), "") if place else ""
    g = PR.guide_for(client, "youtube title description", 800)
    guide = f"Follow the channel's guide:\n{g}\n" if g else ""
    # no known place (a moment of a long video): never let the model guess one
    where = f"Place: {place}" + (f" ({city}). " if city else ". ") if place else "The place is not known: name no place or city. "
    about = (f"one sentence naming {place}" + (f" in {city}" if city else "") + " and what happens there in the short."
             if place else "one sentence on what happens in the short.")
    body = {"model": P.TEXT_MODEL, "stream": False, "think": False, "keep_alive": 0, "format": "json",
            "prompt": YT_PROMPT.format(channel=prof["channel"], host=prof["host"], voice=prof["voice"], guide=guide, where=where, about=about, said=" / ".join(said)[:1500],
                                       examples=json.dumps(examples[-2:], ensure_ascii=False)[:1500]),
            "options": {"temperature": 0.5, "num_predict": 400, "num_ctx": 4096, **({"num_gpu": 0} if P.running_job() else {})}}
    try:
        req = P.urllib.request.Request(P.OLLAMA, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with P.urllib.request.urlopen(req, timeout=240) as r:
            y = json.loads(json.load(r)["response"])
        if all(y.get(k) for k in ("title", "hook", "about", "question")):
            return {"title": str(y["title"]).strip()[:100], "description": assemble(y, place, city, prof["youtube"]), "by": P.TEXT_MODEL,
                    "screen": " ".join(str(y.get("screen") or "").split()[:6])}
    except (OSError, ValueError, KeyError) as ex:
        print(f"note: local text model not used ({str(ex)[:80]}); wrote a draft title")
    first = said[0][:90] if said else ""
    draft = {"hook": first or f"{place}.", "about": f"{place}{' in ' + city if city else ''}." if place else "",
             "question": "Have you been?" if place else "What would you have done?"}
    series = prof["youtube"].get("series")
    return {"title": f"{place or first[:60]}" + (f" | {series}" if series else ""), "description": assemble(draft, place, city, prof["youtube"]),
            "by": "draft (check before posting)", "screen": " ".join(first.split()[:6])}


def bed_for(base, used, tracks, key):
    """The learned track while no other video uses it, else one of the least-used tracks (picked by the video's name)."""
    if not used.get(base) or not tracks:
        return base
    least = min(used.get(t, 0) for t in tracks)
    pool = sorted(t for t in tracks if used.get(t, 0) == least)
    return pool[sum(map(ord, key)) % len(pool)]


def fresh_music(m, client, edir, free_only):
    """User rule (2026-11-29): not the same background music on every clip of a client. m = the learned music block."""
    import editops as E
    used = {}
    for f in (ROOT / client / "edits").glob("*/edit.json"):
        if f.parent != edir:
            x = ((load(f).get("music") or {}).get("file") or "").replace("\\", "/")
            if x:
                used[x] = used.get(x, 0) + 1
    tracks = [r["path"].replace("\\", "/") for r in E.catalog() if r["kind"] == "music" and (r["safe"] == "True" or not free_only)
              and (P.LIB / r["path"]).exists()]
    f = bed_for(m["file"].replace("\\", "/"), used, tracks, edir.name)
    return dict(m) if f == m["file"].replace("\\", "/") else {**m, "file": f, "start": 0}  # the learned start fits only its own track


def selftest():
    assert bed_for("a", {}, ["a", "b"], "x") == "a" and bed_for("a", {"a": 1}, ["a", "b", "c"], "x") in ("b", "c")
    assert bed_for("a", {"a": 2, "b": 1, "c": 1}, ["a", "b", "c"], "x") in ("b", "c") and bed_for("a", {"a": 1}, [], "x") == "a"
    assert title_of("Maple Brewing CDA") == "Maple Brewing" and title_of("Red Fox Brewing CDA") == "Red Fox"
    assert title_of("Petit-Bistro Restaurant") == "Petit-Bistro" and title_of("Old Mill Brewing CDA") == "Old Mill"
    assert title_of("Riverside Grand Hotel") == "Riverside Grand" and title_of("Downtown Springfield", ["Springfield"]) == "Downtown Springfield"
    assert title_of("Big-Oak Brewing Springfield", ["Springfield"]) == "Big-Oak Brewing" and city_tag("Big-Oak Brewing Springfield") == ""
    assert similar("Copper brewing tanks behind the bar", "copper tanks behind a bar") > 0.55
    assert lines({"segments": [{"words": [[0.1, 0.3, "we're"], [0.3, 0.6, "at"], [0.6, 1.0, "Maple."]]},
                               {"words": [[2.0, 2.3, "Thank"], [2.3, 2.6, "you."]]}]}) == [(0.1, 1.0, "we're at Maple.", 3)]
    assert holds({"p25": 3, "median": 4, "p75": 5, "max": 12}, 3, 0) == [4, 5, 3]
    assert spread(list("abcdef"), 3) == ["a", "c", "f"] and spread(list("ab"), 5) == ["a", "b"]
    assert CLOSER.search("All right, cheers guys") and not CLOSER.search("Let's get a beer")
    assert fix_words("Rory number four, rory!", {"Rory": "Brewery"}) == "Brewery number four, Brewery!"
    d = assemble({"hook": "h", "about": "a", "question": "Which one? 👇"}, "Old Mill", "Springfield, Oregon",
                 {"tags": ["#Shorts", "#CraftBeer", "#MyChannel"], "link": "Full video on the channel.", "sign_off": "🍻 Cheers!"})
    assert d.endswith("#Shorts #CraftBeer #MyChannel #oldmill #springfield") and "Which one? 👇" in d
    assert "🍻 Cheers!" in d and "Full video on the channel." in d
    gl = guide_lines({"n": 2, "total_sec": {"p25": 30, "median": 35, "p75": 40}, "max_sec": 60, "hold": {"broll": {"p25": 2, "median": 3, "p75": 4}},
                      "prefs": {"caption_style": {"value": "bounce", "n": 2}}, "music": {"file": "music/a/Song.mp3", "vol": 0.3, "duck": 0.1, "start": 9}})
    assert "median 35 s" in gl["pacing"][0] and "bounce (your hand edits, 2 videos)" in gl["captions"][0] and "Song at 0.3" in gl["music"][0]
    assert gl["bleeps"] == ["Nothing learned yet."]
    print("planner selftest ok")


if __name__ == "__main__":
    selftest()

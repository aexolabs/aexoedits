"""Shared data and actions behind the AexoEdits engine (tools/engine.py): videos, notes, queue, jobs, system.
Notes trail: <client>/notes/<video>.jsonl, append-only, ids like v1n2 (render version + note number).
Niches and content types: niches.json.
"""
import csv, json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import APP, WORK  # noqa: E402
ROOT = WORK  # the user's work (profiles, Assets, state); code lives in APP
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows only: no console window (0 elsewhere)
LIB = ROOT / "Assets"
JOBS = ROOT / ".pipeline" / "jobs"
QUEUE = ROOT / ".pipeline" / "queue.json"
NICHES = ROOT / "niches.json"
# one folder/file name: no "." / ".." (path escape), no leading dot (hidden), no trailing dot/space (Windows drops them)
SAFE = re.compile(r"^(?![. ])[\w .()\-]+(?<![. ])$")
assert all(SAFE.match(x) for x in ("General", "cafe-visit", "Maple Brewing CDA", "v1.mp4", "a (2).wav"))
assert not any(SAFE.match(x) for x in ("..", ".", ".git", "...", "x.", "x ", " x", "a/b", "a\\b", ""))
SLUG = re.compile(r"^[a-z0-9][a-z0-9\-]{0,40}$|^[A-Za-z0-9][A-Za-z0-9 \-]{0,40}$")


def read(p):
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return ""


def load(p, default=None):
    try:
        return json.loads(read(p))
    except (json.JSONDecodeError, ValueError):
        return {} if default is None else default


def niches():
    return load(NICHES)


def catalog():
    try:
        with open(LIB / "catalog.csv", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def recommend(v, rows, free_only, n=3):
    """Unused library files that could stand in for each sound in the plan: same kind (sfx/music), ranked by the tags
    they share with it (folder words like the pack name don't count). Files a note already names are left out."""
    by = {r["path"].replace("\\", "/"): r for r in rows}
    named = " ".join(x.get("text", "") for x in v["notes"])
    seen, out = {a["file"] for a in v["assets"]}, []
    for a in v["assets"]:
        me = by.get(a["file"])
        if not me:
            continue
        mine = set(me["tags"].split()) - {me["kind"], me["category"]}
        cands = [(len(mine & set(r["tags"].split())), p, r) for p, r in by.items()
                 if r["kind"] == me["kind"] and p not in seen and p not in named and not r.get("error")
                 and r.get("audio") == "True" and (not free_only or r.get("safe") == "True")]
        for score, p, r in sorted((c for c in cands if c[0] or me["kind"] == "music"), key=lambda c: -c[0])[:n]:
            seen.add(p)
            out.append({"file": p, "name": Path(p).stem, "kind": a["kind"], "for": a["file"], "license": r.get("license", ""),
                        "ok": r.get("safe") == "True", "sec": r.get("sec", ""), "shared": sorted(mine & set(r["tags"].split()))})
    return out


def _row(path, tags, safe="True"):
    kind, cat = path.split("/")[:2]
    return {"path": path, "kind": kind, "category": cat, "tags": tags, "audio": "True", "safe": safe, "error": ""}


_r = recommend({"assets": [{"file": "sfx/b/pour1.wav", "kind": "sfx"}], "notes": [{"text": "Don't use sfx/b/pour3.wav"}]},
               [_row("sfx/b/pour1.wav", "sfx b pour beer"), _row("sfx/b/pour2.wav", "sfx b pour"), _row("sfx/b/pour3.wav", "sfx b pour"),
                _row("sfx/b/pour4.wav", "sfx b pour", "False"), _row("sfx/b/door.wav", "sfx b door")], True)
assert [x["file"] for x in _r] == ["sfx/b/pour2.wav"], _r

def notes_of(client, vid):
    p = ROOT / client / "notes" / f"{vid}.jsonl"
    out = []
    for line in read(p).splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def seg_dur(s):
    return float(s["dur"]) if s.get("type") == "photo" else float(s.get("out", 0)) - float(s.get("in", 0))


def vnum(p):
    return int(re.sub(r"\D", "", p.stem) or 0)


# ---------------------------------------------------------------- data for the UI

def video(ed, lic):
    client, vid = ed.parent.parent.name, ed.name
    edit, tr = load(ed / "edit.json"), load(ed / "transcripts.json")
    segs = [{"type": s.get("type", "talk"), "src": s.get("clip") or s.get("photo", ""), "dur": round(seg_dur(s), 2)}
            for s in edit.get("segments", [])]
    used = {}
    for s in edit.get("segments", []):
        src = s.get("clip") or s.get("photo")
        used[src] = used.get(src, 0) + seg_dur(s)
        for c in s.get("cover", []):
            used[c["clip"]] = used.get(c["clip"], 0) + c["dur"]
    clips = []
    m0 = re.search(r"^footage: (.+)$", read(ed / "clips.md"), re.M)
    fbase = "/f/" + (edit.get("footage") or (m0.group(1) if m0 else "")).replace("\\", "/").strip()
    for name, t in sorted(tr.items()):
        words = sum(len(s.get("words", [])) for s in t.get("segments", []))
        sec = t.get("sec", 0) or 0
        clips.append({"name": name, "sec": round(sec, 1), "words": words, "url": f"{fbase}/{name}",
                      "kind": "talk" if sec and words / sec >= 1 else ("broll+speech" if words else "broll"),
                      "used": round(used.get(name, 0), 1),
                      "text": " ".join(s.get("text", "") for s in t.get("segments", []))[:200]})
    m = re.search(r"^footage: (.+)$", read(ed / "clips.md"), re.M)
    footage = (edit.get("footage") or (m.group(1) if m else "")).replace("\\", "/")
    fdir = ROOT / footage if footage else None
    photos = [{"name": p.name, "used": round(used.get(p.name, 0), 1), "url": f"/f/{footage}/{p.name}"}
              for p in sorted(fdir.iterdir()) if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".heic"}] \
        if fdir and fdir.is_dir() else []

    rdir = ROOT / client / "renders" / vid
    renders = []
    # every version that has a saved plan; cleanup removes old videos but keeps plan + metrics (url is then None)
    for pf in sorted(rdir.glob("v*.edit.json"), key=lambda p: int(re.sub(r"\D", "", p.name.split(".")[0]) or 0)):
        name = pf.name.split(".")[0]
        mp4 = rdir / f"{name}.mp4"
        met = load(rdir / f"{name}.metrics.json")
        plan = load(pf)
        renders.append({"name": name, "v": int(name[1:]), "stage": plan.get("stage", "full"),
                        "url": f"/f/{client}/renders/{vid}/{mp4.name}" if mp4.exists() else None,
                        "sec": met.get("sec") or round(sum(seg_dur(s) for s in plan.get("segments", [])), 1),
                        "I": met.get("I"), "TP": met.get("TP"), "LRA": met.get("LRA"),
                        "mtime": (mp4 if mp4.exists() else pf).stat().st_mtime, "metrics": met or None, "plan": plan.get("plan", "")})
    notes = notes_of(client, vid)

    # concept map: footage view (every clip) + per-render view (frames that land in each segment, on the render's clock)
    cmap = load(ed / "map.json")
    murl = lambda img: f"/f/{client}/edits/{vid}/map/{img}"
    for c in cmap.get("clips", {}).values():
        for fr in c.get("frames", []):
            fr["url"] = murl(fr["img"])
    for p in cmap.get("photos", {}).values():
        p["url"] = murl(p["img"])
    for r in renders:
        plan = load(rdir / f"{r['name']}.edit.json").get("segments", [])
        msegs = (r["metrics"] or {}).get("segments", [])
        rows, start = [], 0.0
        for i, s in enumerate(plan):
            dur = seg_dur(s)
            ms = msegs[i] if i < len(msegs) else {}
            st = ms.get("start", start)
            src = s.get("clip") or s.get("photo", "")
            row = {"type": s.get("type", "talk"), "src": src, "start": round(st, 2), "end": round(st + dur, 2), "lufs": ms.get("lufs")}
            if s.get("type") == "photo":
                p = cmap.get("photos", {}).get(src, {})
                row.update(frames=[{"t": round(st, 1), "url": p.get("url"), "caption": p.get("caption", "")}] if p else [], summary=p.get("caption", ""))
            else:
                c = cmap.get("clips", {}).get(src, {})
                inside = [f for f in c.get("frames", []) if s["in"] - 0.01 <= f["t"] < s["out"]] or \
                    sorted(c.get("frames", []), key=lambda f: abs(f["t"] - s["in"]))[:1]
                row.update(frames=[{"t": round(st + max(0, f["t"] - s["in"]), 1), "url": f["url"], "caption": f["caption"]} for f in inside],
                           summary=c.get("summary", ""), silent=c.get("silent", False),
                           speech=" ".join(seg.get("text", "") for seg in tr.get(src, {}).get("segments", [])
                                           if seg.get("end", 0) > s["in"] and seg.get("start", 0) < s["out"]))
            rows.append(row)
            start += dur
        r["concept"] = rows
    excluded = load(ed / "excluded.json")

    assets = []
    for s in edit.get("segments", []):
        if "sfx" in s:
            assets.append(("sfx", s["sfx"]["file"]))
    if "music" in edit:
        assets.append(("music", edit["music"]["file"]))
    if "ambience" in edit:
        assets.append(("ambience", edit["ambience"]["file"]))
    seen, alist = set(), []
    for kind, f in assets:
        key = f.replace("\\", "/")
        if key in seen:
            continue
        seen.add(key)
        row = lic.get(key, {})
        alist.append({"kind": kind, "file": key, "name": Path(key).stem, "license": row.get("license", "not in catalog"),
                      "ok": row.get("safe") == "True", "count": sum(1 for _, x in assets if x.replace("\\", "/") == key)})
    fonts = sorted(p.name for p in (ROOT / client / "style" / "fonts").glob("*.[ot]tf"))

    latest = renders[-1] if renders else None
    approved = load(ed / "approved.json")
    fp = (ROOT / approved["final"]) if "/" in approved.get("final", "") else rdir / approved.get("final", "")
    final = fp if approved.get("final") and fp.exists() else None
    last_note = max(notes, key=lambda n: n.get("ts", 0)) if notes else None
    if last_note and re.match(r"\s*dropped\b", last_note.get("text", ""), re.I):  # user rule: a dropped edit is done with
        stage, nxt = "dropped", f"Dropped by you on {time.strftime('%Y-%m-%d', time.localtime(last_note['ts']))}: no more work on it. Clear its renders to free space, or leave a note to reopen it."
    elif latest and approved.get("version") == latest["v"]:
        stage, nxt = "approved", (f"Final: {final.name} (from {latest['name']}, approved {approved.get('date', '')}). Ready to post."
                                  if final else f"{latest['name']} approved by you on {approved.get('date', '')}: ready to post.")
    elif not tr:
        stage, nxt = "new", "Run prep to transcribe the footage."
    elif not edit:
        stage, nxt = "prepped", "The local planner writes the plan next (pipeline.py plan), then the cut renders."
    elif not latest:
        stage, nxt = "planned", "Plan is ready: render the cut (v1)."
    elif latest["stage"] == "cut" and (load(ed / "cut.json").get("version") == latest["v"] or any(
            n.get("version") == latest["v"] and __import__("pipeline").is_approval(n) for n in notes)):
        stage, nxt = "finishing", (f"Cut {latest['name']} approved and locked: the finish (captions, titles, transitions, "
                                   "sfx, music) renders next in the queue.")
    elif (ed / "edit.json").stat().st_mtime > latest["mtime"] + 1:
        stage, nxt = "replanned", f"Plan updated after {latest['name']}: render v{latest['v'] + 1}."
    elif any(n.get("version") == latest["v"] for n in notes):
        stage, nxt = "notes", f"Your notes on {latest['name']} are in: Apply notes turns them into plan changes, then render v{latest['v'] + 1}."
    elif latest["stage"] == "cut":
        stage, nxt = "review", (f"Cut {latest['name']} is ready: check the picture and timing (no captions, sfx or music "
                                "yet). Approve it to lock the cut.")
    elif latest["stage"] == "finish":
        stage, nxt = "review", (f"Finish {latest['name']} is ready: watch it and leave notes. Approve it to finalize, or "
                                "start a note with \"recut\" to change the cut.")
    else:
        stage, nxt = "review", f"{latest['name']} is ready: watch it and leave notes."

    events = []
    if tr:
        events.append({"t": (ed / "transcripts.json").stat().st_mtime, "what": f"Prepped: {len(clips)} clips transcribed"})
    if edit:
        events.append({"t": (ed / "edit.json").stat().st_mtime, "what": "Plan saved (edit.json)"})
    for r in renders:
        events.append({"t": r["mtime"], "what": f"Rendered {r['name']}: {r['sec']}s" + (f", {r['I']} LUFS" if r["I"] else "")})
    for n in notes:
        events.append({"t": n.get("ts", 0), "what": f"Note {n.get('id')} added"})
    events.sort(key=lambda x: x["t"], reverse=True)

    total_footage = sum(c["sec"] for c in clips)
    return {"client": client, "vid": vid, "final": str(final.relative_to(ROOT)).replace("\\", "/") if final else None,
            "title": edit.get("title") or (re.sub(r"^done ", "", Path(footage).name) if footage else vid.replace("-", " ").title()),
            "type": edit.get("content_type") or ("long-form" if edit.get("format") == "16:9" or edit.get("sections") else "short-form"), "footage": footage, "plan": edit.get("plan", ""), "moment": edit.get("moment"),
            "max": edit.get("max_sec"), "segs": segs, "clips": clips, "photos": photos, "renders": renders,
            "notes": notes, "assets": alist, "fonts": fonts, "stage": stage, "next": nxt, "events": events,
            "titles": edit.get("titles", []), "map": cmap or None, "excluded": excluded,
            "analytics": {"footage_sec": round(total_footage, 1),
                          "used_sec": round(sum(min(c["used"], c["sec"]) for c in clips), 1),
                          "clips_used": sum(1 for c in clips if c["used"]), "clips": len(clips),
                          "photos_used": sum(1 for p in photos if p["used"]), "photos": len(photos),
                          "mix": {k: round(sum(s["dur"] for s in segs if s["type"] == k), 1)
                                  for k in ("talk", "broll", "photo")}}}


def queue_items():
    return (load(QUEUE) if QUEUE.exists() else {}).get("items", [])


PY = APP / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def spawn_queue(*args):
    """Add jobs through `pipeline.py queue ...` (it starts a worker when none is running)."""
    subprocess.Popen([str(PY), "-I", str(APP / "tools" / "pipeline.py"), "queue", *args], cwd=ROOT,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NOWIN)


def next_at(hhmm):
    """Timestamp of the next HH:MM (today if still ahead, else tomorrow)."""
    h, m = map(int, hhmm.split(":"))
    t = time.localtime()
    at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, h, m, 0, 0, 0, -1))
    return at + 86400 if at <= time.time() else at


def queue_action(b):
    """Queue controls for the page: pause/resume, adobe (run while Adobe is open), up/down/remove/at on a waiting job,
    retry on a finished one. Guardrail: only queue.json entries change; running jobs are controlled on Pipeline jobs."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import pipeline as P
    act, iid, val = str(b.get("action", "")), str(b.get("id", "")), b.get("value")
    if act == "retry":
        it = next((i for i in queue_items() if i["id"] == iid and i["status"] in ("done", "failed")), None)
        if not it:
            return 404, "no finished job with that id"
        spawn_queue(*it["cmd"])
        return 200, "queued again"

    def edit(q):
        if act in ("pause", "resume"):
            q["paused"] = act == "pause"
            return 200, "paused" if q["paused"] else "resumed"
        if act == "adobe":
            q["ignore_adobe"] = bool(val)
            return 200, "runs while Adobe is open" if val else "waits while Adobe is open"
        items = q["items"]
        k = next((n for n, i in enumerate(items) if i["id"] == iid and i["status"] == "queued"), None)
        if k is None:
            return 404, "no waiting job with that id"
        if act == "remove":
            items.pop(k)
            return 200, "removed"
        if act == "at":
            if val:
                items[k]["not_before"] = next_at(str(val))
            else:
                items[k].pop("not_before", None)
            return 200, "scheduled" if val else "starts as soon as possible"
        if act in ("up", "down"):
            wait = [n for n, i in enumerate(items) if i["status"] == "queued"]
            pos = wait.index(k)
            other = pos - 1 if act == "up" else pos + 1
            if 0 <= other < len(wait):
                j = wait[other]
                items[k], items[j] = items[j], items[k]
            return 200, "moved"
        return 400, "unknown action"
    return P.queue_edit(edit)


def cpu_cap():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import pipeline as P
    return P.limit_resources()


def supervise():
    """The engine owns the queue worker: every 10 s, if jobs wait and no worker runs (crash, reboot, killed), start one.
    Agents keep full access: `pipeline.py queue ...` adds to the same queue and the same single worker runs it."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import pipeline as P
    while True:
        time.sleep(10)
        try:
            q = load(QUEUE) if QUEUE.exists() else {}
            if not q.get("paused") and any(i["status"] in ("queued", "running") for i in q.get("items", [])) \
                    and not P.worker_alive(q.get("worker")):
                spawn_queue("resume")
                time.sleep(10)  # let it register before checking again
        except (OSError, ValueError):
            pass


_vcache = {}


def _vkey(ed):
    """Changes when anything video() reads for this video changes (plan files, renders, notes, catalog)."""
    client, vid = ed.parent.parent.name, ed.name
    paths = [ed, ROOT / client / "renders" / vid, ROOT / client / "notes" / f"{vid}.jsonl", ROOT / "Assets" / "catalog.csv",
             ROOT / client / "style" / "fonts", QUEUE]
    for d in paths[:2]:
        if d.is_dir():
            paths += list(d.iterdir())
    key = []
    for p in paths:
        try:
            key.append((p.name, p.stat().st_mtime_ns))
        except OSError:
            key.append((p.name, 0))
    return tuple(key)


def video_cached(ed, lic):
    # shortcut: footage folder edits and final file removal outside renders/ aren't in the key; they show after a plan/note change or an engine restart
    k = _vkey(ed)
    hit = _vcache.get(ed)
    if not hit or hit[0] != k:
        hit = _vcache[ed] = (k, video(ed, lic))
    return hit[1]


def data():
    rows = catalog()
    lic = {r["path"].replace("\\", "/"): r for r in rows}
    # a long-form's sections ("part_of" in edit.json) are reviewed through the joined video only (user: one review)
    vids = [video_cached(ed, lic) for ed in sorted(ROOT.glob("*/edits/*/"), key=lambda p: p.stat().st_mtime, reverse=True)
            if '"part_of"' not in read(ed / "edit.json")]
    kinds = {}
    for r in rows:
        k = kinds.setdefault(r["kind"], {"total": 0, "ok": 0})
        k["total"] += 1
        k["ok"] += r["safe"] == "True"
    fonts = sorted({p.parent.name for p in (ROOT / "Assets" / "fonts").rglob("*.[ot]tf") if "_zips" not in p.parts})
    lessons = [{"id": m.group(1), "scope": m.group(2), "rule": m.group(3), "detail": m.group(4).strip()}
               for m in re.finditer(r"^- \*\*(L\d+) \[([^\]]+)\] (.+?)\*\*(.*(?:\n  .+)*)", read(APP / "LESSONS.md"), re.M)]
    return {"niches": niches(), "videos": vids, "lessons": lessons,
            "library": {"total": len(rows), "ok": sum(1 for r in rows if r["safe"] == "True"),
                        "kinds": kinds, "fonts": fonts}}


def stamp():
    """Changes whenever anything the UI shows changes on disk (files added, edited or removed)."""
    latest, count = 0.0, 0
    for pat in ("*/edits/*/*", "*/renders/*/*", "*/notes/*", ".pipeline/jobs/*", ".pipeline/queue.json",
                "niches.json", "Assets/catalog.csv"):
        for p in ROOT.glob(pat):
            try:
                latest = max(latest, p.stat().st_mtime)
                count += 1
            except OSError:
                pass
    return f"{latest:.3f}-{count}"


# ---------------------------------------------------------------- system (models, GPU, jobs)

_procs = {}


def proc(pid):
    """Cached psutil.Process so cpu_percent() has a previous sample to compare against."""
    p = _procs.get(pid)
    if p is None or not p.is_running():
        p = _procs[pid] = psutil.Process(pid)
        p.cpu_percent(None)
    return p


def jobs():
    out = []
    for f in JOBS.glob("*.json"):
        j = load(f)
        pid = j.get("pid")
        if not pid or not psutil.pid_exists(pid):
            f.unlink(missing_ok=True)  # stale: the process is gone
            continue
        try:
            tree = [proc(pid)] + proc(pid).children(recursive=True)
            j["cpu"] = round(sum(x.cpu_percent(None) for x in tree) / psutil.cpu_count(), 1)
            j["ram"] = sum(x.memory_info().rss for x in tree)
            j["children"] = [x.name() for x in tree[1:]]
        except psutil.Error:
            continue
        j["paused"] = (JOBS / f"{pid}.paused").exists()
        j["stopping"] = (JOBS / f"{pid}.stop").exists()
        out.append(j)
    return out


def ollama_ps():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=0.6) as r:
            return {"up": True, "models": json.load(r).get("models", [])}
    except OSError:
        return {"up": False, "models": []}


def gpu():
    try:
        q = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3,
                           creationflags=NOWIN).stdout.strip().split(", ")
        apps = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory",
                               "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3,
                              creationflags=NOWIN).stdout.strip().splitlines()
        num = lambda x: float(x) if re.match(r"^[\d.]+$", x.strip()) else None
        return {"name": q[0], "util": num(q[1]), "mem_used": num(q[2]), "mem_total": num(q[3]), "temp": num(q[4]),
                "power": num(q[5]) if len(q) > 5 else None,
                "apps": [{"pid": int(a.split(", ")[0]), "name": Path(a.split(", ")[1]).name,
                          "mem": num(a.split(", ")[2])} for a in apps if a.count(", ") == 2]}
    except (OSError, IndexError, subprocess.SubprocessError):
        return None


def role_of(name, cmdline):
    name, cmd = (name or "").lower(), " ".join(cmdline or []).lower()
    if name.startswith("ffmpeg"):
        return "ffmpeg (render/encode)"
    if name in ("ollama.exe", "ollama app.exe"):
        return "Ollama (LLM server)"
    if name in ("python.exe", "pythonw.exe"):
        return "pipeline job" if "pipeline.py" in cmd else "the AexoEdits engine" if "engine.py" in cmd else None
    return None


def processes():
    out = []
    for p in psutil.process_iter(["pid", "name", "cmdline", "ppid"]):
        try:
            # psutil reuses Process objects across threads; another caller's attrs list can replace .info mid-loop
            info = dict(p.info)
            name = info.get("name") or p.name()
            cmd = info["cmdline"] if "cmdline" in info else p.cmdline()
            role = role_of(name, cmd)
            if not role:
                continue
            # the venv's python.exe is a launcher that starts the real interpreter: show only the child
            if role in ("pipeline job", "this dashboard") and any(
                    role_of(c.name(), c.cmdline()) == role for c in p.children()):
                continue
            q = proc(p.pid)
            out.append({"pid": p.pid, "name": name, "role": role,
                        "cpu": round(q.cpu_percent(None) / psutil.cpu_count(), 1), "ram": q.memory_info().rss})
        except psutil.Error:
            pass
    return out


def system():
    vm = psutil.virtual_memory()
    return {"t": time.time(), "cpu": psutil.cpu_percent(None), "ram_used": vm.used, "ram_total": vm.total,
            "gpu": (g := gpu()), "ollama": ollama_ps(), "jobs": jobs(), "procs": processes(), "queue": job_queue(),
            "gpu_others": gpu_others(g), "adobe": adobe_now()}


HEAVY = re.compile(r"^(adobe premiere pro|afterfx|adobe media encoder|photoshop|resolve|obs64|blender|"
                   r"unrealeditor|unity|davinci.*|topaz.*)\.exe$", re.I)


def gpu_others(g):
    """Heavy GPU apps outside the pipeline, plus a low-VRAM flag (catches games too): warn before they clash.
    Windows lists every windowed app as a GPU user without per-app memory, so names alone would be noise."""
    apps = [a["name"] for a in (g or {}).get("apps", []) if HEAVY.match(a["name"])]
    free = (g["mem_total"] - g["mem_used"]) / 1024 if g and g.get("mem_total") and g.get("mem_used") is not None else None
    if free is not None and free < 2.0:
        apps.append(f"only {free:.1f} GB VRAM free")
    return sorted(set(apps))


def adobe_now():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import pipeline as P
    return P.adobe_open()


def job_queue():
    """.pipeline/queue.json (written by `pipeline.py queue`), with a dead worker's 'running' item shown as stopped."""
    q = load(QUEUE) if QUEUE.exists() else {}
    items = q.get("items", [])
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import pipeline as P
    alive = P.worker_alive(q.get("worker"))
    for i in items:
        if i["status"] == "running" and not alive:
            i["status"], i["result"] = "queued", "restarting (the worker stopped)"
    estimate(items)
    return {"worker": q.get("worker") if alive else None, "items": items, "paused": bool(q.get("paused")),
            "ignore_adobe": bool(q.get("ignore_adobe")), "waiting": q.get("waiting") if alive else None,
            "clears_in": round(sum(i.get("eta_left", 0) for i in items if i["status"] in ("queued", "running")))}


_sizes = {}


def estimate(items):
    """Time estimates from history: per kind of job, the median seconds of work per second of video it handled.
    Adds eta (whole job) to waiting/running items and eta_left (running: minus the time already spent)."""
    import statistics
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import pipeline as P
    for i in items:
        if "size" not in i:  # jobs queued before sizes were recorded: work it out once
            if i["id"] not in _sizes:
                _sizes[i["id"]] = P.job_size(i["cmd"]) if i["status"] in ("queued", "running", "done") else 0
            i["size"] = _sizes[i["id"]]
    rates = {}
    for i in items:
        if i["status"] == "done" and i.get("size") and i.get("ended") and i.get("started"):
            rates.setdefault(i["cmd"][0], []).append((i["ended"] - i["started"]) / i["size"])
    now = time.time()
    for i in items:
        r = rates.get(i["cmd"][0])
        if i["status"] in ("queued", "running") and r and i.get("size"):
            i["eta"] = round(statistics.median(r) * i["size"])
            i["eta_left"] = max(0, i["eta"] - (now - i["started"])) if i["status"] == "running" else i["eta"]
            i["eta_runs"] = len(r)


def job_action(pid, action):
    """Guardrail: only processes that registered themselves as pipeline jobs can be controlled."""
    if not (JOBS / f"{pid}.json").exists() or not psutil.pid_exists(pid):
        return 404, "not a running pipeline job"
    p = psutil.Process(pid)
    tree = [p] + p.children(recursive=True)
    if action == "pause":
        for x in tree:
            x.suspend()
        (JOBS / f"{pid}.paused").write_text("1")
    elif action == "resume":
        for x in tree:
            x.resume()
        (JOBS / f"{pid}.paused").unlink(missing_ok=True)
    elif action == "stop":  # finish the current step, keep finished work, then exit
        for x in tree:
            x.resume()
        (JOBS / f"{pid}.paused").unlink(missing_ok=True)
        (JOBS / f"{pid}.stop").write_text("1")
    elif action == "terminate":
        for x in reversed(tree):
            try:
                x.kill()
            except psutil.Error:
                pass
        for suffix in (".json", ".paused", ".stop"):
            (JOBS / f"{pid}{suffix}").unlink(missing_ok=True)
    else:
        return 400, "unknown action"
    return 200, "ok"


def ollama_unload(model):
    if model not in [m.get("name") for m in ollama_ps()["models"]]:
        return 404, "model not loaded"
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", method="POST",
                                 data=json.dumps({"model": model, "keep_alive": 0}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10):
        pass
    return 200, "ok"


# ---------------------------------------------------------------- HTTP

def inside_root(rel):
    p = (ROOT / rel).resolve()
    return p if p.is_relative_to(ROOT) and p.exists() else None


def add_note(b):
    """Append a note (ids vNnK); an 'approved' note queues finalize. Returns (code, payload)."""
    client, vid, text = str(b.get("client", "")), str(b.get("vid", "")), str(b.get("text", "")).strip()
    if not (SAFE.match(client) and SAFE.match(vid)) or not (ROOT / client / "edits" / vid).is_dir():
        return (404, {"error": "unknown video"})
    if not text or len(text) > 20_000:
        return (400, {"error": "note is empty or too long"})
    rdir = ROOT / client / "renders" / vid
    latest = max([int(re.sub(r"\D", "", p.name.split(".")[0]) or 0) for p in rdir.glob("v*.edit.json")], default=0)
    version = int(b.get("version") or latest)
    if not 0 <= version <= latest:
        return (400, {"error": f"no render v{version}"})
    n = 1 + sum(1 for x in notes_of(client, vid) if x.get("version") == version)
    note = {"id": f"v{version}n{n}", "version": version, "n": n, "ts": time.time(), "text": text}
    import pipeline as P
    if b.get("approve") is True or P.is_approval(note):  # the Approve button, or a note that is only "approved"
        note["approve"] = True
    (ROOT / client / "notes").mkdir(exist_ok=True)
    with open(ROOT / client / "notes" / f"{vid}.jsonl", "a", encoding="utf-8") as f:  # append-only trail
        f.write(json.dumps(note) + "\n")
    # user rule: "approved" on a cut locks the cut and queues the finish; on a finish it finalizes (both through the queue)
    if note.get("approve") and (rdir / f"v{version}.mp4").exists():
        if load(rdir / f"v{version}.edit.json").get("stage") == "cut":
            spawn_queue("cut", f"{client}/edits/{vid}", str(version))
            note["cut_approved"] = True
        else:
            spawn_queue("finalize", f"{client}/edits/{vid}", str(version))
            note["finalizing"] = True
    return 200, note


def open_folder(b):
    """Open a project path in Explorer (a file is selected in its folder). Returns (code, payload)."""
    p = inside_root(str(b.get("path", "")))
    if not p:
        return 404, {"error": "path not found in the project"}
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(p)]) if p.is_file() else os.startfile(p)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(p)] if p.is_file() else ["open", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p.parent if p.is_file() else p)])
    return 200, {"result": "opened"}

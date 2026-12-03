"""Video pipeline: footage folder -> transcripts -> (Claude writes edit.json) -> render -> AexoEdits app.

  venv\\Scripts\\python.exe tools\\pipeline.py prep "General\\footage\\Cafe Visit" General
  venv\\Scripts\\python.exe tools\\pipeline.py render General\\edits\\cafe-visit
  venv\\Scripts\\python.exe tools\\pipeline.py test

prep   transcribes every clip (cached) and writes clips.md, the text Claude plans from.
render reads edit.json (format: see EDIT_FORMAT below), renders renders\\<video>\\vN.mp4 (1080x1920), opens the dashboard.
       Two stages: until the user approves a cut, render makes the CUT (picture + levelled voice). An "approved" note on a
       cut runs `cut <dir> <N>` (locks it in cut.json) and queues the FINISH: captions, titles, transitions, sfx, music,
       ambience on that exact cut. Approving a finish finalizes. A note starting with "recut" reopens the cut.
"""
# shortcut: one 2,100-line module (prep, render, queue, finalize, phone); split into render/queue/finalize modules when a second contributor works on it — moving it now risks the working render path for no user gain.
import atexit, base64, csv, glob, json, math, os, re, shutil, socket, subprocess, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profiles as PR  # noqa: E402

from paths import APP, WORK  # noqa: E402
ROOT = WORK  # the user's work; code (tools, Styles, venv) lives in APP
LIB = ROOT / "Assets"
W, H, FPS = 1440, 1080, 30  # the 4:3 picture every segment is cut and captioned at
# upload canvas (user, 2026-11-18 / 2026-11-21): every short is the 4:3 picture centred on 9:16, black above and below
CANVAS_W, CANVAS_H = 1080, 1920
PIC_H = CANVAS_W * H // W           # 810: the picture's height on the canvas
PIC_TOP = (CANVAS_H - PIC_H) // 2   # 555: black above (and below) it
CANVAS_VF = f"scale={CANVAS_W}:{PIC_H}:flags=lanczos,pad={CANVAS_W}:{CANVAS_H}:0:{PIC_TOP}:black,setsar=1,format=yuv420p"
BT709 = ["-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
# captions and titles live in the black bars (user, 2026-11-21), never over the picture
TITLE_Y = PIC_TOP // 2                                  # 277: middle of the top bar
CAPTION_Y = PIC_TOP + PIC_H + (CANVAS_H - PIC_TOP - PIC_H) // 2  # 1642: middle of the bottom bar
CAP_FS, TITLE_FS = 92, 110


def set_format(fmt=None):
    """edit.json "format": "16:9" = long-form YouTube (full-frame 1920x1080, captions/titles over the picture);
    anything else = the 4:3-on-9:16 short. Rebinds the size constants above for this process (one render per process)."""
    global W, H, CANVAS_W, CANVAS_H, PIC_H, PIC_TOP, CANVAS_VF, TITLE_Y, CAPTION_Y, CAP_FS, TITLE_FS
    long = fmt == "16:9"
    W, H, CANVAS_W, CANVAS_H = (1920, 1080, 1920, 1080) if long else (1440, 1080, 1080, 1920)
    CAP_FS, TITLE_FS = (66, 96) if long else (92, 110)
    PIC_H = CANVAS_W * H // W
    PIC_TOP = (CANVAS_H - PIC_H) // 2
    CANVAS_VF = f"scale={CANVAS_W}:{PIC_H}:flags=lanczos,pad={CANVAS_W}:{CANVAS_H}:0:{PIC_TOP}:black,setsar=1,format=yuv420p"
    TITLE_Y = PIC_TOP // 2 if PIC_TOP else 120
    CAPTION_Y = PIC_TOP + PIC_H + (CANVAS_H - PIC_TOP - PIC_H) // 2 if PIC_TOP else CANVAS_H - 110
# two approvals (user, 2026-11-21): stage "cut" = the picture edit; the user approves it and it locks (cut.json);
# stage "finish" = captions, titles, transitions, sfx, music, ambience on that locked cut
CUT_KEYS = ("type", "clip", "photo", "in", "out", "dur", "zoom", "x", "y", "cover", "vol")
TRANSITIONS = {"flash", "fade", "punch", "whip"}  # all at a segment's start; none moves a cut
VIDEO = {".mov", ".mp4", ".m4v", ".mkv"}
PHOTO = {".jpg", ".jpeg", ".png", ".heic"}
LINKS = Path(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links"))
# a portable ffmpeg dropped into <app>/bin wins over the system one (you pick the build and its licence)
FFMPEG = shutil.which("ffmpeg", path=str(APP / "bin")) or shutil.which("ffmpeg") or str(LINKS / "ffmpeg.exe")
FFPROBE = shutil.which("ffprobe", path=str(APP / "bin")) or shutil.which("ffprobe") or str(LINKS / "ffprobe.exe")

EDIT_FORMAT = """
{
  "footage": "General/footage/Cafe Visit",   # relative to the work folder
  "plan": "plain-language plan shown on the dashboard",
  "max_sec": 40,                                  # render refuses if longer
  "free_only": true,                              # sfx/music must be safe in catalog.csv
  "titles": [{"text": "Maple Brewing", "at": 1.0, "dur": 2.5}],
  "caption_fixes": {"Rory": "Brewery"},          # optional: correct whisper mishears in the captions
  "youtube": {"title": "...", "description": "..."},  # copied into shorts_edited/titles_descriptions.txt on finalize
  "music": {"file": "music/yt-audio-library/x.mp3", "vol": 0.25, "duck": 0.1, "start": 0},   # vol when no talk, duck under talk; optional "fade_in" s (0.3)
  "ambience": {"file": "sfx/sonniss-gdc2026/...Bar E 001.wav", "level": -30},  # optional: under b-roll filmed silent
  "segments": [
    {"type": "talk", "clip": "IMG_1.mov", "in": 3.2, "out": 7.9,
     "zoom": [1.0, 1.08], "x": 0.5, "y": 0.5,      # zoom start->end (push); x/y framing 0..1
     "cover": [{"clip": "IMG_2.mov", "in": 0, "at": 1.0, "dur": 2.0}],   # b-roll over the talk, video only
     "sfx": {"file": "sfx/...wav", "vol": 0.5},   # hit at the segment start (finish stage)
     "transition": "flash"},                        # finish stage, over the segment's first frames: flash | fade | punch | whip
                                                    # (or {"type": "punch", "dur": 0.3}); never moves a cut
    {"type": "broll", "clip": "IMG_3.mov", "in": 0, "out": 2.5, "vol": 0.6},
    {"type": "photo", "photo": "IMG_4.jpeg", "dur": 2.5, "zoom": [1.0, 1.1]}
  ]
  # end card: {"type": "photo", "photo": "@/<Profile>/style/end_black.png", "dur": 4} + a title with "center": true ("@/" = project root)
  # talk extras: "lead"/"tail" = seconds before/after the words (default 0.12 / 1.25); any segment: "fade_out": 2.0 (to black)
}"""


# no console for child tools: started from a windowless process (engine, dashboard, Electron) a console program can be
# killed with 0xC000013A when its console goes away, and consoles also flash on screen. 0 on Mac/Linux.
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# user rule (2026-11-20): all our work together never takes more than 90 % of the CPU, so the PC stays usable.
CPU_CAP = 90
QUIET_PCT = 5  # a tree using under this gets this as its cap while others are busy (it is re-split within 3 s if it wakes)
_JOB = []      # this tree's job handle, open for the life of the process (closing it would lift the cap)
_K = None


def _kernel32():
    global _K
    if _K is None:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        H, B, D = wintypes.HANDLE, wintypes.BOOL, wintypes.DWORD
        for f, res, args in (("CreateJobObjectW", H, [ctypes.c_void_p, wintypes.LPCWSTR]), ("OpenJobObjectW", H, [D, B, wintypes.LPCWSTR]),
                             ("SetInformationJobObject", B, [H, ctypes.c_int, ctypes.c_void_p, D]),
                             ("QueryInformationJobObject", B, [H, ctypes.c_int, ctypes.c_void_p, D, ctypes.c_void_p]),
                             ("AssignProcessToJobObject", B, [H, H]), ("IsProcessInJob", B, [H, H, ctypes.POINTER(B)]),
                             ("SetPriorityClass", B, [H, D]), ("CloseHandle", B, [H]), ("GetCurrentProcess", H, [])):
            getattr(k, f).restype, getattr(k, f).argtypes = res, args
        _K = k
    return _K


def _job_name(pid):
    return f"Local\\AexoEdits-cpu-{pid}"  # per-user session namespace: only this Windows user's processes see it


def _set_rate(job, pct):
    import ctypes
    from ctypes import wintypes

    class Rate(ctypes.Structure):  # JOBOBJECT_CPU_RATE_CONTROL_INFORMATION: ENABLE | HARD_CAP, cycles per 10,000
        _fields_ = [("ControlFlags", wintypes.DWORD), ("CpuRate", wintypes.DWORD)]
    r = Rate(0x1 | 0x4, max(1, int(pct * 100)))
    return _kernel32().SetInformationJobObject(job, 15, ctypes.byref(r), ctypes.sizeof(r))


def _cpu_time(job):
    """Seconds of CPU all processes in the job have used (JOBOBJECT_BASIC_ACCOUNTING_INFORMATION)."""
    import ctypes
    buf = (ctypes.c_longlong * 6)()
    return (buf[0] + buf[1]) / 1e7 if _kernel32().QueryInformationJobObject(job, 1, buf, ctypes.sizeof(buf), None) else 0.0


def limit_resources():
    """Below-normal priority plus a hard CPU cap for this process tree; everything it starts (ffmpeg,
    model threads) inherits both. Each tree (the engine, the queue worker, a terminal or agent command)
    gets its own job object, and a governor re-splits CPU_CAP across all live AexoEdits trees every 3 s, so together
    they stay under CPU_CAP. Windows job objects need no admin; Mac/Linux: nice 10. Returns what it did, or None."""
    if os.name != "nt":
        try:
            os.nice(10)
            return "nice 10"
        except OSError:
            return None
    import ctypes
    import threading
    import psutil
    k = _kernel32()
    me = k.GetCurrentProcess()
    k.SetPriorityClass(me, 0x4000)  # BELOW_NORMAL: other apps win when both want the CPU
    try:
        parents = [p.pid for p in psutil.Process().parents()]
    except psutil.Error:
        parents = []
    for pid in parents:  # started by one of ours: already inside that tree's cap
        job = k.OpenJobObjectW(0x0004, False, _job_name(pid))  # JOB_OBJECT_QUERY
        if job:
            inside = ctypes.c_int(0)
            ok = k.IsProcessInJob(me, job, ctypes.byref(inside)) and inside.value
            k.CloseHandle(job)
            if ok:
                return f"inside tree {pid}'s CPU cap"
    job = k.CreateJobObjectW(None, _job_name(os.getpid()))
    if not job or not _set_rate(job, CPU_CAP) or not k.AssignProcessToJobObject(job, me):
        return None
    _JOB.append(job)
    threading.Thread(target=_govern, daemon=True, name="cpu-governor").start()
    return f"own tree, CPU capped at {CPU_CAP}% in total with the other AexoEdits trees, below-normal priority"


def _govern(every=3.0):
    """Re-split CPU_CAP across every live AexoEdits tree. Only the tree with the lowest pid acts (one leader, no fights);
    if it exits, the next one takes over on its next tick."""
    import psutil
    k, ncpu, last = _kernel32(), psutil.cpu_count() or 1, {}
    while True:
        time.sleep(every)
        jobs = {}
        for p in psutil.process_iter(["pid", "name"]):
            if "python" in (p.info["name"] or "").lower():
                h = k.OpenJobObjectW(0x0004 | 0x0010, False, _job_name(p.info["pid"]))  # QUERY | SET_ATTRIBUTES
                if h:
                    jobs[p.info["pid"]] = h
        try:
            if not jobs or min(jobs) != os.getpid():
                continue
            used = {}
            for pid, h in jobs.items():
                t = _cpu_time(h)
                used[pid] = 100 * (t - last.get(pid, t)) / (every * ncpu)
                last[pid] = t
            last = {pid: t for pid, t in last.items() if pid in jobs}
            loud = [pid for pid in jobs if used[pid] >= QUIET_PCT]
            quiet = [pid for pid in jobs if pid not in loud]
            for pid, h in jobs.items():
                if len(jobs) == 1:
                    pct = CPU_CAP
                elif not loud:
                    pct = CPU_CAP / len(jobs)
                else:
                    pct = (CPU_CAP - QUIET_PCT * len(quiet)) / len(loud) if pid in loud else QUIET_PCT
                _set_rate(h, pct)
        finally:
            for h in jobs.values():
                k.CloseHandle(h)


def venc(q):
    """Video encoder for this machine at quality q (lower = better): NVENC on an NVIDIA GPU (this PC), VideoToolbox on a
    Mac, x264 anywhere else. Same picture rules everywhere; only the encoder changes."""
    if shutil.which("nvidia-smi"):  # NVIDIA driver present (AMD/Intel PCs fall back to x264)
        return ["-c:v", "h264_nvenc", "-preset", "p6" if q > 16 else "p5", "-cq", str(q), "-b:v", "0"]
    if sys.platform == "darwin":
        return ["-c:v", "h264_videotoolbox", "-q:v", str(max(40, 100 - 2 * q)), "-allow_sw", "1"]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", str(q)]


def trash(p):
    """Move a file to the Recycle Bin (Windows) or the Trash (Mac); user rule: deletions stay recoverable."""
    p = Path(p)
    if os.name == "nt":
        ps = ("Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile("
              "'" + str(p).replace("'", "''") + "', 'OnlyErrorDialogs', 'SendToRecycleBin')")  # '' = a literal ' in PowerShell
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, creationflags=NOWIN)
    else:
        bin_ = Path.home() / (".Trash" if sys.platform == "darwin" else ".local/share/Trash/files")
        bin_.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(bin_ / f"{p.stem}-{int(time.time())}{p.suffix}"))


def photo_path(src, photo):
    """A photo in a plan: relative to the footage folder, or "@/..." relative to the project (portable to a Mac)."""
    return ROOT / photo[2:] if photo.startswith("@/") else src / photo


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NOWIN)
    if r.returncode:
        raise RuntimeError(f"command failed ({r.returncode}): {' '.join(map(str, cmd))[:300]}\n{r.stderr[-2000:]}")
    return r


def probe(p):
    j = json.loads(run([FFPROBE, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                        "-of", "json", str(p)]).stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
    return {"sec": float(j["format"].get("duration", 0) or 0), "res": f'{v.get("width")}x{v.get("height")}',
            "audio": any(s["codec_type"] == "audio" for s in j["streams"])}


def slug(name):
    name = re.sub(r"^done ", "", name)  # a finished place keeps its edit folder after the source is marked done
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


JOBS = ROOT / ".pipeline" / "jobs"


def worker_alive(pid):
    """True when pid is a live python process (after a crash or reboot the number can belong to another program)."""
    import psutil
    try:
        return bool(pid) and "python" in psutil.Process(pid).name().lower()
    except (psutil.Error, ValueError):
        return False


def queue_status():
    """The queue as text, for agents and the terminal (`pipeline.py queue status`)."""
    q = json.loads(read_text(QUEUE) or "{}")
    live = worker_alive(q.get("worker"))
    out = [f"worker: {'running (pid ' + str(q['worker']) + ')' if live else 'none'}"
           + (" | paused" if q.get("paused") else "") + (f" | {q['waiting']}" if live and q.get("waiting") else "")]
    for i in q.get("items", []):
        if i["status"] in ("queued", "running"):
            out.append(f"{i['status']:8} {' '.join(i['cmd'])}" + (f"  ({i['result']})" if i.get("result") else ""))
    if j := running_job():
        out.append(f"job now: {j.get('kind')} {j.get('vid')}: {j.get('step', '')} ({j.get('done')}/{j.get('total')})")
    return chr(10).join(out)


def running_job():
    """A live pipeline job other than this process, or None."""
    import psutil
    for f in JOBS.glob("*.json"):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # being written or removed right now
        if j.get("pid") == os.getpid():
            continue
        if worker_alive(j.get("pid", 0)):  # after a crash/reboot the pid can belong to another program
            return j
        f.unlink(missing_ok=True)  # stale: its job died with the worker
    return None


class Job:
    """Live status for the dashboard (.pipeline/jobs/<pid>.json) + 'stop safely' between steps."""

    def __init__(self, kind, client, vid, total, model=""):
        JOBS.mkdir(parents=True, exist_ok=True)
        if other := running_job():  # one GPU job at a time: whisper/gemma/NVENC don't fit side by side in 6 GB
            sys.exit(f"another pipeline job is running ({other.get('kind')} {other.get('vid')}, pid {other.get('pid')}). "
                         f"Add this one to the queue instead: pipeline.py queue {' '.join(sys.argv[1:])}")
        self.path, self.stop = JOBS / f"{os.getpid()}.json", JOBS / f"{os.getpid()}.stop"
        self.info = {"pid": os.getpid(), "kind": kind, "client": client, "vid": vid, "model": model,
                     "total": total, "done": 0, "step": "starting", "started": time.time()}
        atexit.register(self.close)
        self.write()

    def write(self):
        self.info["updated"] = time.time()
        self.path.write_text(json.dumps(self.info), encoding="utf-8")

    def step(self, done, label):
        if self.stop.exists():  # dashboard asked to stop: finished steps are already saved
            sys.exit(f"stopped safely before: {label}")
        self.info.update(done=done, step=label)
        self.write()

    def close(self):
        for p in (self.path, self.stop):
            p.unlink(missing_ok=True)
        if self.info["kind"] in ("prep", "map"):  # user rule: free the GPU right after a job
            free_gpu_models()


def free_gpu_models():
    """Unload our models from Ollama (only what is loaded: an unload call for an unloaded model could load it first).
    Models the user runs for other apps stay loaded."""
    try:
        with urllib.request.urlopen(OLLAMA.replace("/generate", "/ps"), timeout=3) as r:
            loaded = [m["name"] for m in json.load(r).get("models", []) if m["name"] in (VLM, TEXT_MODEL)]
    except OSError:
        loaded = []
    for m in loaded:
        try:
            body = json.dumps({"model": m, "keep_alive": 0}).encode()
            urllib.request.urlopen(urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"}),
                                   timeout=5).read()
        except OSError:
            pass  # Ollama not running: nothing loaded


QUEUE = ROOT / ".pipeline" / "queue.json"


def write_json(p, obj, indent=1):
    """Write JSON atomically (temp file + replace): a reader never sees half a file, a crash never leaves one."""
    p = Path(p)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, indent=indent, ensure_ascii=False), encoding="utf-8")
    for i in range(20):
        try:
            return os.replace(tmp, p)
        except PermissionError:  # Windows: a reader has it open for a moment
            time.sleep(0.05 * (i + 1))
    tmp.unlink(missing_ok=True)
    raise PermissionError(f"could not write {p.name}: it stays locked by another program")


JOB_TIMEOUT = float(os.environ.get("AEXO_JOB_TIMEOUT", 6 * 3600))  # a hung job (stuck ffmpeg, frozen model) frees the queue


def run_job(cmd):
    """One queue job in its own process. Past JOB_TIMEOUT the whole process tree (ffmpeg, models) is stopped."""
    import psutil
    p = subprocess.Popen([sys.executable, "-I", __file__, *cmd], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         creationflags=NOWIN, text=True, encoding="utf-8", errors="replace")
    try:
        out, err = p.communicate(timeout=JOB_TIMEOUT)
    except subprocess.TimeoutExpired:
        try:
            for c in psutil.Process(p.pid).children(recursive=True):
                c.kill()
        except psutil.Error:
            pass
        p.kill()
        out, err = p.communicate()
        err = (err or "") + f"\nstopped: still running after {JOB_TIMEOUT / 3600:g} h (hung?)"
        return subprocess.CompletedProcess(p.args, 124, out, err)
    return subprocess.CompletedProcess(p.args, p.returncode, out, err)


def queue_edit(fn):
    """Read-modify-write .pipeline/queue.json under a lock file; returns fn's result."""
    import psutil
    lock = QUEUE.with_suffix(".lock")
    QUEUE.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(600):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:  # left by a killed process: break it only when its owner is gone (or after 2 min, whatever happened)
                owner = int(lock.read_text() or 0)
                if not psutil.pid_exists(owner) or time.time() - lock.stat().st_mtime > 120:
                    lock.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass
            time.sleep(0.05)
    else:
        raise TimeoutError("the queue is busy (queue.lock held for 30 s): try again")
    try:
        q = json.loads(QUEUE.read_text(encoding="utf-8")) if QUEUE.exists() else {"worker": None, "items": []}
        r = fn(q)
        write_json(QUEUE, q)
        return r
    finally:
        lock.unlink(missing_ok=True)


PHONE = ROOT / ".pipeline" / "phone.json"
NTFY = "https://ntfy.sh"
ALERTS_ON = ROOT / ".pipeline" / "alerts.on"  # written by the desktop app at start, removed at quit


def push(title, message, click="", actions=None, tags="", priority=3):
    """Phone alert through ntfy (user rule: generic text only, never client names or content; the private
    Tailscale link carries the detail). Does nothing until `pipeline.py phone setup` has run."""
    cfg = json.loads(read_text(PHONE) or "{}")
    if not cfg.get("topic") or not ALERTS_ON.exists():  # alerts follow the app (user, 2026-11-23): off while it is closed
        return False
    body = {"topic": cfg["topic"], "title": title, "message": message, "priority": priority}
    if tags:
        body["tags"] = [tags]
    if click and cfg.get("url"):
        body["click"] = cfg["url"] + click
    if actions and cfg.get("url"):
        body["actions"] = [dict(a, url=cfg["url"] + a["url"]) for a in actions][:3]
    try:
        req = urllib.request.Request(NTFY, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=8).read()
        return True
    except OSError:
        return False  # offline: the dashboard still shows it


def render_of(it):
    """(profile, video, newest version, its stage) of a render queue job."""
    parts = it["cmd"][1].replace("\\", "/").split("/")
    client, vid = parts[0], parts[-1]
    rdir = ROOT / client / "renders" / vid
    v = max([int(re.sub(r"\D", "", p.name.split(".")[0]) or 0) for p in rdir.glob("v*.edit.json")], default=0)
    return client, vid, v, json.loads(read_text(rdir / f"v{v}.edit.json") or "{}").get("stage")


def notify_job(it, ok):
    """Alert for a finished queue job: Approve/Open for a new render, Retry for a failure, Open for a final."""
    kind, arg = it["cmd"][0], (it["cmd"][1] if len(it["cmd"]) > 1 else "").replace("\\", "/")
    if not ok:
        return push("A job failed", f"{kind} did not finish. Retry or open the queue.", "/#queue", tags="red_circle", priority=4,
                    actions=[{"action": "http", "label": "Retry", "method": "POST", "url": "/api/queue",
                              "headers": {"Content-Type": "application/json"}, "body": json.dumps({"action": "retry", "id": it["id"]}),
                              "clear": True},
                             {"action": "view", "label": "Open queue", "url": "/#queue"}])
    parts = arg.split("/")
    # links and buttons carry only the job id: ntfy.sh sees every alert, so no profile or video names (PRIVACY.md)
    if kind == "render" and len(parts) >= 3:
        _, _, v, stage = render_of(it)
        what = {"cut": "Cut", "finish": "Finish"}.get(stage, "New version")
        body = ("Check the picture and timing. Approve locks the cut and renders the finish." if stage == "cut"
                else "Watch it and leave notes, or approve it.")
        return push(f"{what} ready: v{v}", body, "/#work", tags="clapper",
                    actions=[{"action": "view", "label": "Watch", "url": "/#work"},
                             {"action": "http", "label": "Approve", "method": "POST", "url": "/api/phone/approve",
                              "headers": {"Content-Type": "application/json"}, "body": json.dumps({"id": it["id"]}),
                              "clear": True}])
    if kind == "finalize" and len(parts) >= 3:
        return push("Final ready", "The approved version is in the finals folder.", "/#work", tags="white_check_mark")
    if kind == "clip" and len(it["cmd"]) >= 3:  # generic text: never client names or content (user rule)
        return push("Moments found", "The long video's best moments are planned; their cuts are in the queue.",
                    f"/#work/{it['cmd'][2]}", tags="scissors", priority=2)
    return False


def tailscale_self():
    """(private https address, owner login) of this PC on the tailnet, or (None, None)."""
    ts = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"
    try:
        st = json.loads(run([ts, "status", "--json"]).stdout)
        uid = str(st["Self"].get("UserID"))
        return f"https://{st['Self']['DNSName'].rstrip('.')}", st.get("User", {}).get(uid, {}).get("LoginName")
    except (OSError, RuntimeError, KeyError, ValueError):
        return None, None


def phone(args):
    """pipeline.py phone setup | phone test: private alerts topic + the Tailscale address, saved in .pipeline/phone.json."""
    import secrets
    cfg = json.loads(read_text(PHONE) or "{}")
    if args[:1] == ["setup"]:
        cfg.setdefault("topic", "aexo-" + secrets.token_urlsafe(18).replace("_", "").replace("-", "").lower()[:22])
        url, user = tailscale_self()
        if url:
            cfg["url"], cfg["user"] = url, user or cfg.get("user")
        else:
            print("Tailscale not found or not signed in: alerts work, but buttons and links need the private address.")
        PHONE.parent.mkdir(exist_ok=True)
        write_json(PHONE, cfg)
        print(f"alerts topic: {cfg['topic']}  (subscribe to it in the ntfy app)\nprivate address: {cfg.get('url', 'not set')}"
              f"\nowner: {cfg.get('user', 'unknown: sign in to Tailscale and run phone setup again')}")
    elif args[:1] == ["test"]:
        ok = push("AexoEdits is connected", "Alerts from your PC will arrive here.", "/#home", tags="wave")
        print("sent" if ok else "not sent (alerts are off while the app is closed; or run `phone setup` first, or no internet)")
    else:
        print(phone.__doc__)


GPU_KINDS = {"render", "prep", "canvas", "finalize", "map", "plan", "clip", "ingest"}  # plan: the local text model writes the YouTube text
ADOBE = {"adobe premiere pro.exe": "Premiere Pro", "afterfx.exe": "After Effects"}


def adobe_open():
    """Name of a running Premiere Pro / After Effects (Windows .exe names or Mac app names), or None."""
    import psutil
    for p in psutil.process_iter(["name"]):
        n = (p.info.get("name") or "").lower()
        if n in ADOBE:
            return ADOBE[n]
        if n.startswith("adobe premiere pro"):
            return "Premiere Pro"
        if n.startswith("after effects") or n.startswith("adobe after effects"):
            return "After Effects"
    return None


def gpu_temp():
    """GPU temperature in °C from nvidia-smi, 0 when there is no NVIDIA GPU (Mac) or it can't be read."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, creationflags=NOWIN).stdout
        return int(out.split()[0])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return 0


# user rule: "don't melt my laptop's GPU" (4050 laptop throttles near 87). Between jobs: at 80 °C wait until 60 °C;
# inside a job: at 86 °C pause until 60 °C. If it never gets to 60 (hot room), go on at 70 after 20 min, so the queue always finishes.
STOP_AT, HOT, RESUME, FALLBACK, FALLBACK_AFTER = 80, 86, 60, 70, 20 * 60


def cool(every=[0.0]):
    """Call inside long GPU loops: above HOT °C it pauses until the GPU is cool again (cooled()). Checks at most every 5 s."""
    if time.time() - every[0] < 5:
        return
    every[0] = time.time()
    if gpu_temp() >= HOT:
        print(f"GPU at {gpu_temp()}°C: pausing to cool down", flush=True)
        since = time.time()
        while not cooled(since):
            time.sleep(5)
        every[0] = time.time()


def cooled(since):
    """True once the GPU is back at RESUME °C, or at FALLBACK °C after FALLBACK_AFTER seconds of waiting."""
    t = gpu_temp()
    return t <= RESUME or (t <= FALLBACK and time.time() - since >= FALLBACK_AFTER)


def job_size(cmd):
    """Seconds of video a queued job works through (0 when unknown): the unit its time estimate scales with."""
    try:
        kind, arg = cmd[0], ROOT / cmd[1]
        if kind in ("render", "finalize", "canvas", "stems", "metrics"):
            e = json.loads((arg / "edit.json").read_text(encoding="utf-8"))
            return round(sum(float(s["dur"]) if s.get("type") == "photo" else s["out"] - s["in"] for s in e["segments"]), 1)
        if kind == "prep":
            return round(sum(probe(p)["sec"] for p in arg.iterdir() if p.suffix.lower() in (".mov", ".mp4")), 1)
        if kind in ("clip", "ingest"):
            return round(probe(arg)["sec"], 1)
    except (OSError, ValueError, KeyError, IndexError):
        pass
    return 0


def queue(args):
    """queue render <edit dir>... | queue prep <footage> <client> | queue finalize <edit dir> <N>:
    adds the jobs; if no queue worker is running, this process becomes it and runs them one at a time."""
    import psutil
    at = 0
    if args[0] == "--at":  # queue --at 02:00 render <edit dir> : start no earlier than the next 02:00
        h, m = map(int, args[1].split(":"))
        t = time.localtime()
        at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, h, m, 0, 0, 0, -1))
        at += 86400 if at <= time.time() else 0
        args = args[2:]
    groups = [] if args[0] == "resume" else [[d] for d in args[1:]] if args[0] in ("render", "map", "metrics", "stems", "canvas", "plan") else [args[1:]]

    def add(q):
        alive = worker_alive(q["worker"])
        if args[0] == "resume":
            q["paused"] = False  # resume = run the queue again (and start a worker when none runs)
        if not alive:
            q["worker"] = os.getpid()
            for i in q["items"]:  # the last worker was killed mid-job: run it again (caches keep the work done), twice at most
                if i["status"] == "running":
                    i["retries"] = i.get("retries", 0) + 1
                    if i["retries"] > 2:
                        i.update(status="failed", ended=time.time(), result="worker stopped (3 times)")
                    else:
                        i.update(status="queued", result=f"restarted after the worker stopped ({i['retries']}x)")
        busy = {tuple(i["cmd"]) for i in q["items"] if i["status"] in ("queued", "running")}
        for g in groups:  # the same job twice in a row is never useful (app Retry and agents can both add)
            if tuple([args[0], *g]) in busy:
                print("already in the queue:", args[0], *g)
                continue
            busy.add(tuple([args[0], *g]))
            item = {"id": f"{time.time():.3f}.{len(q['items'])}", "cmd": [args[0], *g],
                    "status": "queued", "added": time.time(), **({"not_before": at} if at else {})}
            q["items"].append(item)
        return not alive

    if not queue_edit(add):
        return print("the running worker picks up new jobs in order")

    def take(q):
        """The next job to run, None when the queue is empty, or "wait" (paused, scheduled later, Adobe open)."""
        now = time.time()
        waiting = [i for i in q["items"] if i["status"] == "queued"]
        if not waiting:
            q["worker"] = None
            q.pop("waiting", None)
            return None
        ready = [i for i in waiting if i.get("not_before", 0) <= now]
        if q.get("paused"):
            reason = "queue paused"
        elif not ready:
            reason = "next job starts at " + time.strftime("%H:%M", time.localtime(min(i["not_before"] for i in waiting)))
        elif ready[0]["cmd"][0] in GPU_KINDS and not q.get("ignore_adobe") and (app := adobe_open()):
            reason = f"waiting while {app} is open"  # user rule: Premiere/AE need the GPU too
        elif ready[0]["cmd"][0] in GPU_KINDS and (q.get("cooling_since") or gpu_temp() >= STOP_AT) and not cooled(
                q.setdefault("cooling_since", now)):
            reason = f"GPU cooling down ({gpu_temp()}°C, starts again at {RESUME}°C)"
        else:
            ready[0].update(status="running", started=now)
            q.pop("waiting", None)
            q.pop("cooling_since", None)
            return ready[0]
        q["waiting"] = reason
        return "wait"

    def sized(q):  # how much video each waiting job handles, so the dashboard can estimate times
        for i in q["items"]:
            if i["status"] in ("queued", "running") and "size" not in i:
                i["size"] = job_size(i["cmd"])
    queue_edit(sized)

    while True:
        if other := running_job():  # a job started outside the queue has the GPU: wait for it
            queue_edit(lambda q: q.__setitem__("waiting", f"waiting for {other.get('kind')} {other.get('vid')} "
                                                          "(started outside the queue)"))
            time.sleep(3)
            continue
        it = queue_edit(take)
        if it is None:
            break
        if it == "wait":
            time.sleep(5)
            continue
        print("running:", " ".join(it["cmd"]), flush=True)
        r = run_job(it["cmd"])
        last = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()[-1:] or [""]
        print(" ", last[0], flush=True)

        def finish(q, it=it, ok=r.returncode == 0, msg=last[0][:300]):
            for i in q["items"]:
                if i["id"] == it["id"]:
                    i.update(status="done" if ok else "failed", ended=time.time(), result=msg)
            old = [i for i in q["items"] if i["status"] in ("done", "failed")]
            q["items"] = [i for i in q["items"] if i not in old[:-100]]  # history: the last 100 finished (time estimates)
        queue_edit(finish)
        notify_job(it, r.returncode == 0)


# ---------------------------------------------------------------- prep

def load_whisper():
    # Windows: pip-installed CUDA DLLs must be findable before faster_whisper loads
    for d in glob.glob(os.path.join(sys.prefix, "Lib", "site-packages", "nvidia", "*", "bin")):
        os.add_dll_directory(d)
        os.environ["PATH"] = d + os.pathsep + os.environ["PATH"]
    from faster_whisper import WhisperModel
    import ctranslate2
    if ctranslate2.get_cuda_device_count() > 0:  # NVIDIA (this PC)
        return WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
    return WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")  # Mac / no NVIDIA: slower, same words


def transcribe(model, c, on_segment=None, language="en"):
    """Probe + whisper one file: {sec, res, audio, segments: [{start, end, text, words: [[start, end, word]]}]}."""
    info = probe(c)
    segs = []
    if info["audio"]:
        # vad_filter: skip non-speech so whisper doesn't invent words over b-roll noise
        it, _ = model.transcribe(str(c), language=None if language == "auto" else language, word_timestamps=True, vad_filter=True)
        for s in it:
            segs.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                         "words": [[round(w.start, 2), round(w.end, 2), w.word.strip()] for w in s.words]})
            if on_segment:
                on_segment(s.end)
    return {**info, "segments": segs}


def prep(footage, client):
    src = (ROOT / footage).resolve()
    if not src.is_dir():
        sys.exit(f"footage folder not found: {src}")
    edir = ROOT / client / "edits" / slug(src.name)
    edir.mkdir(parents=True, exist_ok=True)
    tpath = edir / "transcripts.json"
    tr = json.loads(tpath.read_text(encoding="utf-8")) if tpath.exists() else {}
    clips = sorted(p for p in src.iterdir() if p.suffix.lower() in VIDEO)
    photos = sorted(p for p in src.iterdir() if p.suffix.lower() in PHOTO)
    todo = [c for c in clips if c.name not in tr]
    if todo:
        job = Job("prep", client, edir.name, len(todo), model="whisper large-v3-turbo (GPU)")
        model = load_whisper()
        for i, c in enumerate(todo, 1):
            job.step(i - 1, f"transcribing {c.name}")
            print(f"[{i}/{len(todo)}] transcribing {c.name}", flush=True)
            tr[c.name] = transcribe(model, c, language=PR.get(client)["language"])
            tpath.write_text(json.dumps(tr), encoding="utf-8")  # save per clip so a crash keeps progress
        del model  # frees the GPU for the vision model (6 GB VRAM can't hold both)
        job.close()
    build_map(edir, src, tr, client)
    write_clips_md(edir, src, tr, client)
    free_gpu_models()  # the vision model goes before the text model writes the YouTube text
    # the local planner does the planning (user, 2026-11-21): a fresh video gets a plan and its cut render queued
    if not (edir / "edit.json").exists():  # a new profile plans from the shipped General defaults
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import planner
        planner.plan(edir)
        queue(["render", str(edir.relative_to(ROOT))])
    open_dashboard(client, edir.name)


def lessons_for(client):
    """LESSONS.md rules that apply to this niche, as one line each (planner reads them in clips.md)."""
    out = []
    for line in read_text(APP / "LESSONS.md").splitlines():
        m = re.match(r"- \*\*(L\d+) \[([^\]]+)\] (.+?)\*\*", line)
        if m and (m.group(2) == "all" or m.group(2).startswith(client)):
            out.append(f"- {m.group(1)}: {m.group(3)}")
    return out


def read_text(p):
    return p.read_text(encoding="utf-8") if p.exists() else ""


def write_clips_md(edir, src, tr, client):
    clips = sorted(p for p in src.iterdir() if p.suffix.lower() in VIDEO)
    photos = sorted(p for p in src.iterdir() if p.suffix.lower() in PHOTO)
    cmap = json.loads(read_text(edir / "map.json") or "{}")
    excluded = json.loads(read_text(edir / "excluded.json") or "{}")
    lines = [f"# {src.name}: {len(clips)} clips, {len(photos)} photos", f"footage: {src.relative_to(ROOT)}", "",
             "## Lessons to apply (from LESSONS.md)", *lessons_for(client), ""]
    if excluded:
        lines += ["## Removed by the user (never use)", *[f"- {k}: {v}" for k, v in excluded.items()], ""]
    for c in clips:
        t = tr[c.name]
        words = sum(len(s["words"]) for s in t["segments"])
        wps = words / t["sec"] if t["sec"] else 0
        kind = "TALK" if wps >= 1 else ("BROLL+speech" if words else "BROLL")
        m = cmap.get("clips", {}).get(c.name, {})
        lines.append(f"## {c.name}  {t['sec']:.1f}s  {t['res']}  {kind} ({words} words)" + ("  SILENT (no recorded sound)" if m.get("silent") else ""))
        if m.get("summary"):
            lines.append(f"seen: {m['summary']}")
        lines += [f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}" for s in t["segments"]]
        lines.append("")
    if photos:
        lines.append("## Photos")
        lines += [f"{p.name}  {probe(p)['res']}" + (f"  seen: {cmap['photos'][p.name]['caption']}" if p.name in cmap.get("photos", {}) else "") for p in photos]
    (edir / "clips.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {edir / 'clips.md'}")


# ---------------------------------------------------------------- concept map

OLLAMA = "http://127.0.0.1:11434/api/generate"
VLM = "gemma3:4b"
# Tested on real brewery frames (2026-11-17): gemma3:4b with this prompt was the most reliable on "people talking" and
# read the bar sign unprompted. qwen3.5:4b was 2.7x faster but misread the sign ("TRULIFE BREWING") when asked
# to quote text; asking gemma to quote text made it wordier and invent objects. Keep this prompt and model.
FRAME_PROMPT = ("This is one frame from {subject}. In one sentence of at most 20 words, "
                "say what is visible: people (and whether they seem to be talking to each other or to the camera), "
                "drinks or objects, the setting, and the shot type (selfie, close-up, wide). Describe only what you see.")
TEXT_MODEL = "qwen3.5:4b"  # titles/chapters/summaries for long-form; call Ollama with "think": false


def ollama(prompt, images=None, n=80):
    body = {"model": VLM, "prompt": prompt, "stream": False, "keep_alive": "2m",
            "options": {"temperature": 0.2, "num_predict": n, "num_ctx": 4096}}
    if images:
        body["images"] = images
    req = urllib.request.Request(OLLAMA, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return clean_reply(json.load(r)["response"])


def clean_reply(s):
    """Small models like to add 'Here's a one-sentence summary...:' and quotes; keep only the sentence."""
    s = " ".join(s.split())
    s = re.sub(r"^(here(?:'|’)?s|here is|sure[,!]?)[^:]{0,80}:\s*", "", s, flags=re.I).strip()
    if len(s) > 1 and s[0] in "\"“'" and s[-1] in "\"”'":  # only unwrap quotes around the whole reply
        s = s[1:-1].strip()
    return s


def momentary(path):
    """(times, momentary LUFS) every 0.1 s for a file's audio; silent windows come back as -inf/nan."""
    r = run([FFMPEG, "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af",
             "ebur128=metadata=1:peak=true,ametadata=mode=print:key=lavfi.r128.M:file=-", "-f", "null", "-"])
    return ([float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stdout)],
            [float(x) for x in re.findall(r"lavfi\.r128\.M=(\S+)", r.stdout)], r)


def motion_times(clip, sec, min_gap=1.2, max_gap=4.0, cap=10):
    """Frame times where the picture changes (scene score), plus fill-ins so slow pans still get a frame."""
    r = run([FFMPEG, "-hide_banner", "-nostats", "-i", str(clip), "-an", "-vf",
             "fps=4,scale=256:-2,select='gt(scene,0.12)',metadata=print", "-f", "null", "-"])
    times = [min(0.4, sec / 2)]
    for t in (float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stderr)):
        if t - times[-1] >= min_gap and t < sec - 0.3:
            times.append(t)
    filled = []
    for a, b in zip(times, times[1:] + [max(times[-1], sec - 0.3)]):
        k = int((b - a) // max_gap)
        filled += [a] + [a + (b - a) * (j + 1) / (k + 1) for j in range(k)]
    times = sorted({round(t, 2) for t in filled})
    if len(times) > cap:  # keep the spread, not just the start
        times = [times[round(i * (len(times) - 1) / (cap - 1))] for i in range(cap)]
    return times


def build_map(edir, src, tr, client):
    """Concept map: per clip, frames at motion changes with a local caption, audio level and speech.
    Claude reads map.md (text only); the dashboard shows the frames. Resumable: finished clips are kept."""
    mdir = edir / "map"
    mdir.mkdir(exist_ok=True)
    cmap = json.loads(read_text(edir / "map.json") or '{"clips": {}, "photos": {}}')
    clips = sorted(p for p in src.iterdir() if p.suffix.lower() in VIDEO)
    photos = sorted(p for p in src.iterdir() if p.suffix.lower() in PHOTO)
    todo = [c for c in clips if c.name not in cmap["clips"]] + [p for p in photos if p.name not in cmap["photos"]]
    if not todo:
        write_map_md(edir, src, cmap)
        return cmap
    try:
        ollama("Reply with OK.", n=3)
        can_caption = True
    except OSError:
        can_caption = False
        print(f"note: Ollama/{VLM} not reachable, building the map without captions")
    job = Job("map", client, edir.name, len(todo), model=f"{VLM} (Ollama, GPU)" if can_caption else "ffmpeg")
    prompt = FRAME_PROMPT.format(subject=PR.get(client)["subject"])  # e.g. "a travel vlog filmed at a craft brewery"
    cap = lambda img: ollama(prompt, [base64.b64encode(img.read_bytes()).decode()]) if can_caption else ""
    for i, item in enumerate(todo):
        job.step(i, f"mapping {item.name}")
        print(f"[map {i + 1}/{len(todo)}] {item.name}", flush=True)
        if item.suffix.lower() in PHOTO:
            img = mdir / f"{item.stem}.jpg"
            run([FFMPEG, "-y", "-v", "error", "-i", str(item), "-vf", "scale=480:-2", "-q:v", "4", str(img)])
            cmap["photos"][item.name] = {"img": img.name, "caption": cap(img)}
        else:
            t = tr[item.name]
            pts, mom, _ = momentary(item) if t.get("audio") else ([], [], None)
            frames = []
            for ts in motion_times(item, t["sec"]):
                img = mdir / f"{item.stem}_{round(ts * 10):04}.jpg"
                run([FFMPEG, "-y", "-v", "error", "-ss", f"{ts}", "-i", str(item), "-frames:v", "1",
                     "-vf", "scale=480:-2", "-q:v", "4", str(img)])
                near = [m for p, m in zip(pts, mom) if abs(p - ts) <= 0.5 and m > -70]
                speech = " ".join(s["text"] for s in t["segments"] if s["start"] - 0.5 <= ts <= s["end"] + 0.5)
                frames.append({"t": ts, "img": img.name, "caption": cap(img),
                               "lufs": round(max(near), 1) if near else None, "speech": speech})
            quiet = not t.get("audio") or clip_lufs(item) <= -60
            summary = ""
            if can_caption:
                said = " ".join(s["text"] for s in t["segments"])[:400]
                summary = ollama("Frames from one short video clip, in order:\n" + "\n".join(f"{f['t']}s: {f['caption']}" for f in frames)
                                 + (f"\nSpoken: {said}" if said else "\nNo speech recorded.")
                                 + ("\nThe clip has NO recorded sound." if quiet else "")
                                 + "\nSummarize the clip in one sentence of at most 25 words for a video editor.", n=70)
            cmap["clips"][item.name] = {"sec": t["sec"], "silent": quiet, "summary": summary, "frames": frames}
        (edir / "map.json").write_text(json.dumps(cmap, indent=1), encoding="utf-8")  # save per item
    job.close()
    write_map_md(edir, src, cmap)
    return cmap


def write_map_md(edir, src, cmap):
    md = [f"# Concept map: {src.name}", "Frames at motion changes: time · level · what's visible · speech", ""]
    for name, c in cmap["clips"].items():
        md.append(f"## {name} ({c['sec']:.1f}s){' SILENT' if c['silent'] else ''}: {c['summary']}")
        md += [f"- {f['t']:.1f}s · {f['lufs'] if f['lufs'] is not None else 'silent'} LUFS · {f['caption']}" + (f" · \"{f['speech']}\"" if f["speech"] else "") for f in c["frames"]]
    md.append("## Photos")
    md += [f"- {n}: {p['caption']}" for n, p in cmap["photos"].items()]
    (edir / "map.md").write_text("\n".join(md), encoding="utf-8")
    return cmap


# ---------------------------------------------------------------- render

def keyframes(v):
    """A keyframe list [[t, value], ...] (sorted, at least one), or None when v is a plain number / [start, end] pair."""
    if isinstance(v, list) and v and all(isinstance(k, list) and len(k) == 2 for k in v):
        return sorted([float(t), float(x)] for t, x in v)
    return None


def kf_expr(keys, var):
    """ffmpeg expression: linear between keyframes, holding the first/last value outside them."""
    expr = f"{keys[-1][1]}"
    for (t0, v0), (t1, v1) in reversed(list(zip(keys, keys[1:]))):
        expr = f"if(lt({var},{t1}),{v0}+({v1}-{v0})*clip(({var}-{t0})/{max(t1 - t0, 1e-3)},0,1),{expr})"
    return expr if len(keys) > 1 else f"{keys[0][1]}"


def zooms(s):
    """(start, end) zoom of a segment; with keyframes, their first and last value."""
    z = s.get("zoom", 1.0)
    if keyframes(z):
        k = keyframes(z)
        return k[0][1], k[-1][1]
    return (float(z), float(z)) if isinstance(z, (int, float)) else (float(z[0]), float(z[1]))


def vchain(z0, z1, x, y, frames, keys=None):
    """Crop to 4:3, upscale (less zoompan jitter), zoom/push (or zoom keyframes, seconds into the segment), output WxH."""
    n = max(frames - 1, 1)
    z = kf_expr(keys, f"on/{FPS}") if keys else f"{z0}+({z1}-{z0})*on/{n}"
    # LESSONS L15: photos decode as full-range yuvj420p/bt470bg; convert everything to one format (yuv420p, tv, bt709)
    return (f"crop=w='min(iw,ih*{W}/{H})':h='min(ih,iw*{H}/{W})':x='(iw-ow)*{x}':y='(ih-oh)*{y}',"
            f"scale={W * 2}:{H * 2}:flags=lanczos:out_range=tv:out_color_matrix=bt709,fps={FPS},"
            f"zoompan=z='{z}':x='(iw-iw/zoom)*{x}':y='(ih-ih/zoom)*{y}':d=1:s={W}x{H}:fps={FPS},"
            "setsar=1,format=yuv420p,setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709")


_lufs = {}


def clip_lufs(p, start=None, dur=None):
    """Integrated loudness of a source clip's audio, or of one stretch of it (cached). -70 means silent."""
    key = (p, start, dur)
    if key not in _lufs:
        rng = ["-ss", f"{start}", "-t", f"{dur}"] if start is not None else []
        r = run([FFMPEG, "-hide_banner", "-nostats", *rng, "-i", str(p), "-vn", "-af", "ebur128", "-f", "null", "-"])
        _lufs[key] = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)[-1])
    return _lufs[key]


def transition_vf(t):
    """Filter for a segment's "transition" (finish stage): it plays over the segment's first frames and never changes
    its length, so the approved cut keeps every cut point. "flash" or {"type": "flash", "dur": 0.2}."""
    t = {"type": t} if isinstance(t, str) else dict(t)
    d = float(t.get("dur", {"flash": 0.2, "fade": 0.4, "punch": 0.25, "whip": 0.12}[t["type"]]))
    return {"flash": f"fade=t=in:st=0:d={d}:color=white",                     # white flash into the shot
            "fade": f"fade=t=in:st=0:d={d}",                                  # up from black
            "punch": f"zoompan=z='1+0.1*max(0,1-on/{d * FPS:.1f})':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={W}x{H}:fps={FPS}",  # zoom kick
            "whip": f"avgblur=sizeX=48:sizeY=1:enable='lt(t,{d})'"}[t["type"]]  # sideways smear, a whip-pan feel


def seg_cmd(s, src, out, finish=True):
    """One segment. finish=False (the cut stage) leaves out transitions and fades: they come after the cut is approved."""
    kind = s.get("type", "talk")
    x, y = s.get("x", 0.5), s.get("y", 0.5)
    z0, z1 = zooms(s)
    if kind == "photo":
        dur = float(s["dur"])
        inputs = ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur}", "-i", str(photo_path(src, s["photo"]))]
        has_audio = False
    else:
        dur = float(s["out"]) - float(s["in"])
        inputs = ["-ss", f"{s['in']}", "-t", f"{dur}", "-i", str(src / s["clip"])]
        has_audio = probe(src / s["clip"])["audio"]
    frames = round(dur * FPS)
    fc = [f"[0:v]{vchain(z0, z1, x, y, frames, keyframes(s.get('zoom')))}[base]"]
    last = "base"
    for k, c in enumerate(s.get("cover", []), 1):
        inputs += ["-ss", f"{c['in']}", "-t", f"{c['dur']}", "-i", str(src / c["clip"])]
        cz0, cz1 = zooms(c)
        fc.append(f"[{k}:v]{vchain(cz0, cz1, c.get('x', 0.5), c.get('y', 0.5), round(c['dur'] * FPS), keyframes(c.get('zoom')))},"
                  f"setpts=PTS-STARTPTS+{c['at']}/TB[c{k}]")
        fc.append(f"[{last}][c{k}]overlay=repeatlast=0:enable='between(t,{c['at']},{c['at'] + c['dur']})'[o{k}]")
        last = f"o{k}"
    if finish and s.get("transition"):
        fc.append(f"[{last}]{transition_vf(s['transition'])},setsar=1,format=yuv420p[tr]")
        last = "tr"
    if finish and s.get("fade_out"):  # seconds of fade to black at the segment's end (closing shot)
        f = float(s["fade_out"])
        fc.append(f"[{last}]fade=t=out:st={dur - f:.2f}:d={f}[fo]")
        last = "fo"
    lufs = clip_lufs(src / s["clip"]) if has_audio else -70
    if kind == "talk" and lufs > -60:
        # level speech by its own words, not the whole clip (a long, mostly quiet clip over-boosted one line, L18)
        lufs = clip_lufs(src / s["clip"], s["in"], dur)
    if lufs > -60:
        # level every clip to a fixed target so voice is always clear and b-roll room sound sits under it
        target = -16 if kind == "talk" else -26
        gain = max(-10.0, min(20.0, target - lufs))
        clean = ("highpass=f=80,afftdn=nf=-25,acompressor=threshold=0.1:ratio=3:attack=5:release=120,"
                 if kind == "talk" else "highpass=f=80,")
        vk = keyframes(s.get("vol_keys"))  # clip volume keyframes, seconds into the segment
        vol = f"'{kf_expr(vk, 't')}':eval=frame" if vk else s.get("vol", 1.0)
        fade = min(0.03, dur / 4)
        fc.append(f"[0:a]aresample=48000,aformat=channel_layouts=stereo,{clean}volume={gain:.1f}dB,volume={vol},"
                  f"afade=t=in:d={fade},afade=t=out:st={dur - fade}:d={fade},apad[a]")
        amap = "[a]"
    else:  # no audio stream, or a silent one (some iPhone clips are); the ambience bed fills these in the mix
        inputs += ["-f", "lavfi", "-t", f"{dur}", "-i", "anullsrc=r=48000:cl=stereo"]
        amap = f"{len(s.get('cover', [])) + 1}:a"
    return [FFMPEG, "-y", "-v", "error", *inputs, "-filter_complex", ";".join(fc),
            "-map", f"[{last}]", "-map", amap, "-t", f"{dur}",
            *venc(16), "-color_range", "tv", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "pcm_s16le", str(out)]


def decode_mono(path, start=0.0, dur=None, sr=22050):
    """Audio as a float32 numpy array (mono, sr Hz), straight from ffmpeg."""
    import numpy as np
    cmd = [FFMPEG, "-v", "error", "-ss", f"{start}", *(["-t", f"{dur}"] if dur else []), "-i", str(path),
           "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True, creationflags=NOWIN).stdout, dtype=np.float32), sr


def music_body_end(path):
    """Seconds into a track where its fade-out starts: the start of the last second still near full level."""
    import numpy as np
    x, sr = decode_mono(path, sr=8000)
    x = x[:len(x) // sr * sr].reshape(-1, sr)
    rms = 20 * np.log10(np.sqrt(np.mean(x ** 2, axis=1)) + 1e-9)
    return float(np.nonzero(rms >= np.median(rms) - 8)[0][-1])


def beat_grid(x, sr, hop=512):
    """Beat times (s) of a music signal: spectral-flux onsets, tempo by autocorrelation (60-180 BPM, ~120 preferred),
    then the beat phase that lines up with the strongest onsets."""
    import numpy as np
    n = 2048
    if len(x) < n * 4:
        return []
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop] * np.hanning(n)
    mag = np.log1p(10 * np.abs(np.fft.rfft(frames, axis=1)))
    env = np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)
    env = env - env.mean()
    fps = sr / hop
    ac = np.correlate(env, env, "full")[len(env) - 1:]
    lags = np.arange(int(fps * 60 / 180), int(fps * 60 / 60) + 1)
    prior = np.exp(-0.5 * (np.log2(60 * fps / lags / 120) / 0.9) ** 2)  # favor tempos near 120 BPM
    lag = lags[np.argmax(ac[lags] * prior)]
    phase = max(range(lag), key=lambda p: env[p::lag].sum())
    beats = []
    for b in range(phase, len(env), lag):  # refine each beat to the local onset peak
        lo, hi = max(0, b - 2), min(len(env), b + 3)
        beats.append((lo + int(np.argmax(env[lo:hi]))) / fps)
    return beats


def peak_time(path):
    """(seconds from the start of a sound effect to its loudest moment (where a whoosh 'hits'), peak amplitude 0..1)."""
    import numpy as np
    x, sr = decode_mono(path, sr=8000)
    if not len(x):
        return 0.0, 1.0
    k = max(1, int(sr * 0.02))
    env = np.convolve(np.abs(x), np.ones(k) / k, "same")
    return float(np.argmax(env)) / sr, float(np.max(np.abs(x))) or 1.0


SFX_PEAK = 0.5  # every sfx is scaled to this peak before its plan "vol": files differ by 25 dB (user 2026-11-30: sfx levels need care)


def snap_to_beats(e, src, transcripts, beats, max_shift=0.45):
    """Move b-roll/photo cut points onto the nearest music beat (talk keeps its exact words).
    Changes `out` (b-roll) or `dur` (photo) in place; returns how many cuts moved."""
    if not beats:
        return 0
    t, moved = 0.0, 0
    for s in e["segments"]:
        kind = s.get("type", "talk")
        dur = float(s["dur"]) if kind == "photo" else s["out"] - s["in"]
        if kind == "talk":
            t += dur
            continue
        end = t + dur
        near = min(beats, key=lambda b: abs(b - end))
        shift = near - end
        if abs(shift) <= max_shift and dur + shift >= 1.5:
            if kind == "photo":
                s["dur"] = round(dur + shift, 3)
            elif s["out"] + shift <= transcripts[s["clip"]]["sec"] - 0.05:
                s["out"] = round(s["out"] + shift, 3)
            else:
                shift = 0
            moved += shift != 0
            dur += shift
        t += dur
    return moved


def snap_talk(e, transcripts, pre=0.12, post=1.25):  # post: ~1.25 s after the last word before switching (v2 notes, L21)
    """Move talk in/out points into the silence just outside the words (L2): ~0.12 s before the first word,
    ~1.25 s after the last, never into a neighbouring word. Plans can then use phrase times from clips.md."""
    for s in e["segments"]:
        if s.get("type", "talk") != "talk" or s.get("clip") not in transcripts:
            continue
        words = [w for seg in transcripts[s["clip"]]["segments"] for w in seg["words"]]
        if not words:
            continue
        # a word belongs to the segment when its middle is inside it
        inside = [i for i, w in enumerate(words) if s["in"] <= (w[0] + w[1]) / 2 <= s["out"]]
        if not inside:
            continue
        a, b = inside[0], inside[-1]
        lo = words[a - 1][1] + 0.02 if a > 0 else 0.0
        hi = words[b + 1][0] - 0.02 if b + 1 < len(words) else transcripts[s["clip"]]["sec"]
        # "lead"/"tail" = breathing room around the words (L21: ~1.5 s lead-in when coming back from an insert)
        p0, p1 = s.get("lead", pre), s.get("tail", post)
        # words that touch (no silence between) get cut exactly on the boundary
        s["in"] = round(words[a][0] if lo >= words[a][0] else max(lo, words[a][0] - p0), 2)
        s["out"] = round(words[b][1] if hi <= words[b][1] else min(hi, words[b][1] + p1), 2)
    # two back-to-back cuts of one clip: the tail never replays footage the next cut shows again
    segs = e["segments"]
    for p, q in zip(segs, segs[1:]):
        if p.get("clip") and p.get("clip") == q.get("clip") and p["in"] < q["in"] < p["out"]:
            p["out"] = q["in"]


def silent(src, s):
    """True for a clip segment whose source audio is missing or digital silence."""
    return s.get("type", "talk") != "photo" and (not probe(src / s["clip"])["audio"] or clip_lufs(src / s["clip"]) <= -60)


def ass_time(t):
    cs = max(0, round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def chunk_words(words, max_words=3, gap=0.5):
    """Group [start, end, text] words into caption chunks: break on size, pauses and punctuation."""
    chunks, cur = [], []
    for w in words:
        if cur and (len(cur) == max_words or w[0] - cur[-1][1] > gap or cur[-1][2][-1:] in ".?!,"):
            chunks.append(cur)
            cur = []
        cur.append(w)
    return chunks + ([cur] if cur else [])


# swearing (user, 2026-11-21): the word is muted and a beep plays over it; the caption keeps its first letter
SWEAR = re.compile(r"(fuck|shit|bitch|asshole)\w*|\bdamn\b", re.I)  # inside words too ("clusterfuck")
CAPTION_STYLES = ("pop", "bounce", "slide", "karaoke", "plain")


def censor(word):
    return SWEAR.sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), word)


def caption_line(style, ch, i, accent=PR.ass_colour(PR.DEFAULT["accent"])):
    """The text of one caption event: words so far (karaoke: the whole chunk) with word i in the profile's accent.
    pop = small scale pop; bounce = damped spring (Kenyset 'amp*cos/exp' preset, 3 steps); slide/karaoke = colour only."""
    cur = ch[i][2]
    tag = {"pop": "\\fscx118\\fscy118\\t(0,90,\\fscx100\\fscy100)",
           "bounce": "\\fscx140\\fscy140\\t(0,80,\\fscx90\\fscy90)\\t(80,160,\\fscx104\\fscy104)\\t(160,220,\\fscx100\\fscy100)"
           }.get(style, "")
    word = f"{{\\c{accent}&{tag}}}{cur}{{\\c&HFFFFFF&}}"
    before = " ".join(x[2] for x in ch[:i])
    after = " ".join(x[2] for x in ch[i + 1:]) if style == "karaoke" else ""
    return " ".join(x for x in (before, word, after) if x)


def bleep_spans(e, transcripts, offsets, pad=0.03):
    """Render-time (start, end) of every swear word in a segment's own sound (talk or b-roll), for muting + the beep."""
    spans = []
    if not e.get("bleep", True):
        return spans
    for s, off in zip(e["segments"], offsets):
        if s.get("type") == "photo" or s.get("clip") not in transcripts or s.get("vol", 1) == 0:
            continue
        a, b = float(s["in"]), float(s["out"])
        for seg in transcripts[s["clip"]]["segments"]:
            for w in seg["words"]:
                if SWEAR.search(w[2]) and w[1] > a and w[0] < b:
                    spans.append((round(off + max(a, w[0]) - a - pad, 3), round(off + min(b, w[1]) - a + pad, 3)))
    return spans


def captions_ass(e, transcripts, offsets, prof=None):
    """Word-pop captions in the bottom black bar, titles in the top bar (end card: centre), on the 9:16 canvas.
    prof: the profile's look (fonts, accent colour); none = the shipped default."""
    prof = prof or PR.DEFAULT
    acc = PR.ass_colour(prof["accent"])
    out = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {CANVAS_W}", f"PlayResY: {CANVAS_H}", "WrapStyle: 0", "",
           "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
           "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
           "Alignment, MarginL, MarginR, MarginV, Encoding",
           f"Style: Cap,{prof['caption_font']},{CAP_FS},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,-1,0,0,"
           "100,100,1,0,1,4,2,5,60,60,0,1",
           f"Style: Title,{prof['title_font']},{TITLE_FS},{acc},{acc},&H00000000,&H90000000,0,0,0,0,"
           "100,100,1,0,1,4,2,5,60,60,0,1", "",
           "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    style = e.get("caption_style", "pop")
    pos = f"\\an5\\pos({CANVAS_W // 2},{CAPTION_Y})"
    for s, off in zip(e["segments"], offsets if e.get("captions", True) is not False else []):  # "captions": false = none
        if s.get("type", "talk") == "photo" or not s.get("captions", s.get("type", "talk") == "talk"):
            continue
        a, b = float(s["in"]), float(s["out"])
        fixes = {k.lower(): v for k, v in e.get("caption_fixes", {}).items()}  # whisper mishears, e.g. "Rory" -> "Brewery"
        words = [[off + w[0] - a, off + min(w[1], b) - a,
                  censor(fixes.get(w[2].strip(".,").lower(), w[2])).upper().strip(".,") if e.get("bleep", True)
                  else fixes.get(w[2].strip(".,").lower(), w[2]).upper().strip(".,")]
                 for seg in transcripts[s["clip"]]["segments"] for w in seg["words"]
                 if w[0] >= a - 0.05 and w[1] <= b + 0.05 and w[2].strip(".,")
                 and fixes.get(w[2].strip(".,").lower(), w[2]) != ""]  # a fix to "" drops the word ("4 .45" -> "4:45")
        chunks = chunk_words(words)
        for ci, ch in enumerate(chunks):
            # never overlap the next chunk or spill past this segment's end
            limit = chunks[ci + 1][0][0] if ci + 1 < len(chunks) else off + b - a
            if style == "plain":  # the whole chunk, white, no animation
                out.append(f"Dialogue: 1,{ass_time(ch[0][0])},{ass_time(min(ch[-1][1] + 0.25, limit))},Cap,,0,0,0,,"
                           f"{{{pos}}}{' '.join(x[2] for x in ch)}")
                continue
            for i, w in enumerate(ch):
                end = ch[i + 1][0] if i + 1 < len(ch) else min(ch[-1][1] + 0.25, limit)
                text = caption_line(style, ch, i, acc)
                where = (f"\\an5\\move({CANVAS_W // 2},{CAPTION_Y + 40},{CANVAS_W // 2},{CAPTION_Y},0,120)\\fad(60,0)"
                         if style == "slide" and i == 0 else pos)
                out.append(f"Dialogue: 1,{ass_time(w[0])},{ass_time(max(end, w[0] + 0.08))},Cap,,0,0,0,,{{{where}}}{text}")
    for t in (x for x in e.get("titles", []) if not x.get("font")):  # a title in a picked font is drawn by build_mix
        # center: end card, in the middle of the picture; otherwise the top bar, tilted like the brand's hand lettering
        where = f"\\an5\\pos({CANVAS_W // 2},{CANVAS_H // 2})\\frz0" if t.get("center") else f"\\an5\\pos({CANVAS_W // 2},{TITLE_Y})\\frz4"
        out.append(f"Dialogue: 2,{ass_time(t['at'])},{ass_time(t['at'] + t['dur'])},Title,,0,0,0,,"
                   f"{{\\fad(150,250){where}}}{t['text']}")
    return "\n".join(out) + "\n"


def validate(e, src, transcripts):
    errs = []
    if not src.is_dir():
        errs.append(f"footage folder missing: {src}")
    total = 0.0
    for i, s in enumerate(e["segments"]):
        kind = s.get("type", "talk")
        t = s.get("transition")
        if t and (t if isinstance(t, str) else t.get("type")) not in TRANSITIONS:
            errs.append(f"seg {i}: unknown transition {t!r} (use one of {', '.join(sorted(TRANSITIONS))})")
        if kind == "photo":
            pp = photo_path(src, s["photo"]).resolve()
            # a plan can come from the app now: a photo must be an image inside the project, never app state or git
            if (not pp.is_relative_to(ROOT) or pp.suffix.lower() not in PHOTO or
                    any(x.startswith(".") or x in ("venv", "node_modules") for x in pp.relative_to(ROOT).parts if pp.is_relative_to(ROOT))):
                errs.append(f"seg {i}: {s['photo']} is not a photo inside the project")
            elif not pp.exists():
                errs.append(f"seg {i}: photo missing {s['photo']}")
            total += float(s["dur"])
        else:
            clip = s.get("clip", "")
            if clip not in transcripts:
                errs.append(f"seg {i}: unknown clip {clip!r} (run prep)")
                continue
            if not 0 <= s["in"] < s["out"] <= transcripts[clip]["sec"] + 0.05:
                errs.append(f"seg {i}: bad in/out {s['in']}-{s['out']} for {clip} ({transcripts[clip]['sec']}s)")
            dur = s["out"] - s["in"]
            if kind == "talk":  # the user heard dialog cut mid-word in v1: refuse cuts inside a word
                for w in (w for seg in transcripts[clip]["segments"] for w in seg["words"]):
                    for edge in (s["in"], s["out"]):
                        if w[0] + 0.02 < edge < w[1] - 0.02:
                            errs.append(f"seg {i}: {edge} cuts inside the word {w[2]!r} ({w[0]}-{w[1]}) in {clip}")
            for c in s.get("cover", []):
                if c["clip"] not in transcripts or c["in"] + c["dur"] > transcripts[c["clip"]]["sec"] + 0.05:
                    errs.append(f"seg {i}: bad cover {c}")
                if c["at"] + c["dur"] > dur + 0.05:
                    errs.append(f"seg {i}: cover runs past the segment end")
            total += dur
    if total > e.get("max_sec", 1e9):
        errs.append(f"total {total:.1f}s is over max_sec {e['max_sec']}")
    # editor fields: caption style, free sfx, overlays, keyframes
    if e.get("caption_style", "pop") not in CAPTION_STYLES:
        errs.append(f"caption_style must be one of {', '.join(CAPTION_STYLES)}")
    for x in e.get("sfx", []):
        if not 0 <= float(x.get("at", -1)) <= total:
            errs.append(f"sfx at {x.get('at')} s is outside the video (0-{total:.1f} s)")
    for i, o in enumerate(e.get("overlays", [])):
        if o.get("pos", "br") not in OVERLAY_POS:
            errs.append(f"overlay {i}: pos must be one of {', '.join(OVERLAY_POS)}")
        if o.get("kind", "text") == "text" and not str(o.get("text", "")).strip():
            errs.append(f"overlay {i}: text is empty")
        elif o.get("kind", "text") != "text":
            try:
                overlay_file(str(o.get("file", "")), Path(e.get("_edir", "-")).parts[0])
            except ValueError as ex:
                errs.append(f"overlay {i}: {ex}")
    # fonts the user picked (text overlays, titles): library fonts only, client-safe ones for a free-only client
    for what, x in [("overlay", o) for o in e.get("overlays", [])] + [("title", t) for t in e.get("titles", [])]:
        f = x.get("font")
        if f and not font_file(f):
            errs.append(f"{what} font {f!r} is not a font in Assets/fonts")
        elif f and e.get("free_only") and not font_ok(f):
            errs.append(f"{what} font {f!r} is not licensed for client work (see the Library's Fonts tab)")
    for i, s in enumerate(e["segments"]):
        for name, lo, hi in (("zoom", 1.0, 3.0), ("vol_keys", 0.0, 4.0)):
            k = keyframes(s.get(name))
            if k and not all(lo <= v <= hi and t >= 0 for t, v in k):
                errs.append(f"seg {i}: {name} keyframes must be {lo}-{hi} at t >= 0")
    if "music" in e and e["music"].get("keys") is not None and not keyframes(e["music"]["keys"]):
        errs.append("music keys must be [[t, volume], ...]")
    assets = ([s["sfx"]["file"] for s in e["segments"] if "sfx" in s] + ([e["music"]["file"]] if "music" in e else [])
              + ([e["ambience"]["file"]] if "ambience" in e else []) + [x["file"] for x in e.get("sfx", [])]
              + [o["file"] if o["file"] != "logo" else PR.get(Path(e.get("_edir", "-")).parts[0])["logo"] for o in e.get("overlays", [])
                 if o.get("kind", "text") != "text" and not str(o.get("file", "")).startswith("@/")])
    ok = {}
    if e.get("free_only"):
        with open(LIB / "catalog.csv", encoding="utf-8") as f:
            ok = {r["path"].replace("\\", "/"): r["safe"] == "True" for r in csv.DictReader(f)}
    for a in assets:
        if not (LIB / a).resolve().is_relative_to(LIB.resolve()):  # sounds and music come from the library only
            errs.append(f"asset outside the library: {a}")
        elif not (LIB / a).exists():
            errs.append(f"asset missing: {a}")
        elif e.get("free_only") and not ok.get(a.replace("\\", "/")):
            errs.append(f"asset not free-only (safe) in catalog: {a}")
    # LESSONS L9: a shot the user removed never comes back
    xf = ROOT / e["_edir"] / "excluded.json" if e.get("_edir") else None
    excluded = json.loads(xf.read_text(encoding="utf-8")) if xf and xf.exists() else {}
    for i, s in enumerate(e["segments"]):
        for name in [s.get("clip") or s.get("photo")] + [c["clip"] for c in s.get("cover", [])]:
            if name in excluded:
                errs.append(f"seg {i}: {name} was removed by the user ({excluded[name]})")
    if errs:
        sys.exit("edit.json problems:\n  " + "\n  ".join(errs))
    # LESSONS L8: silent clips can show people talking, so list them for the user to veto
    quiet = sorted({s["clip"] for s in e["segments"] if s.get("type", "talk") != "photo" and silent(src, s)})
    if quiet:
        print(f"note: silent clips used (no recorded sound{', ambience bed under them' if e.get('ambience') else ''}): {', '.join(quiet)}")
    return total, quiet


APPROVE = re.compile(r"\s*approved[\s.!]*(\(from phone\))?\s*$", re.I)


def is_approval(note):
    """The Approve button (approve: true) or a note that is only the word "approved". "Approved the music but fix the
    title" is a change request, not an approval."""
    return note.get("approve") is True or bool(APPROVE.match(note.get("text", "")))


def notes_for(edir):
    return [json.loads(l) for l in read_text(edir.parent.parent / "notes" / f"{edir.name}.jsonl").splitlines() if l.strip()]


def cut_lock(edir):
    """The approved cut ({} = not approved yet). A note starting with "recut", written after the approval, reopens it:
    the lock moves to cut.vN.json (history) and the next render is a cut again."""
    p = edir / "cut.json"
    if not p.exists():
        return {}
    cut = json.loads(p.read_text(encoding="utf-8"))
    if any(n.get("ts", 0) > p.stat().st_mtime and re.match(r"\s*recut\b", n.get("text", ""), re.I) for n in notes_for(edir)):
        p.replace(edir / f"cut.v{cut['version']}.json")
        print(f"cut v{cut['version']} reopened by a 'recut' note: this render is a new cut")
        return {}
    return cut


def apply_cut(e, cut):
    """Finish stage: the plan must still be the approved cut (picture keys of every segment)."""
    a, b = cut["segments"], e["segments"]
    bad = [i for i, (x, y) in enumerate(zip(a, b)) if any(x.get(k) != y.get(k) for k in CUT_KEYS)]
    if len(a) != len(b) or bad:
        where = f"segment {bad[0]}" if bad else f"{len(b)} segments instead of {len(a)}"
        sys.exit(f"the cut (v{cut['version']}) is approved and locked, but edit.json changes it ({where}). "
                 "Put the cut back, or leave a note starting with 'recut' to reopen it.")


def cut_view(e):
    """The plan as the cut stage renders it: picture keys only, nothing added on top (for its metrics)."""
    return {**{k: v for k, v in e.items() if k not in ("music", "ambience", "titles")},
            "segments": [{k: v for k, v in s.items() if k in CUT_KEYS} for s in e["segments"]]}


def join(edit_dir):
    """Long-form (edit.json "sections": [edit dirs]): stream-copy the sections' latest renders into renders/<video>/vN.mp4.
    Sections share codec, size, fps and audio format, so nothing is re-encoded; all must be at the same stage."""
    edir = (ROOT / edit_dir).resolve()
    e = json.loads((edir / "edit.json").read_text(encoding="utf-8"))
    ver = lambda p: int(re.search(r"v(\d+)", p.name).group(1))
    parts = [max((ROOT / s.replace("edits", "renders", 1)).glob("v*.mp4"), key=ver) for s in e["sections"]]
    stages = {json.loads(read_text(p.with_suffix(".edit.json")) or "{}").get("stage") for p in parts}
    assert len(stages) == 1, f"sections are at different stages: {stages}"
    rdir = ROOT / edir.parent.parent.name / "renders" / edir.name
    rdir.mkdir(parents=True, exist_ok=True)
    n = 1 + max([ver(p) for p in rdir.glob("v*.edit.json")], default=0)
    lst, out = rdir / "list.txt", rdir / f"v{n}.mp4"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out)])
    lst.unlink()
    info = probe(out)
    assert info["sec"] <= e.get("max_sec", 659) + 1, f"joined video is {info['sec']:.0f} s, over max_sec"
    stage = stages.pop()
    (rdir / f"v{n}.edit.json").write_text(json.dumps({**e, "stage": stage, "parts": [str(p.relative_to(ROOT)) for p in parts]},
                                                     indent=1, ensure_ascii=False), encoding="utf-8")
    (rdir / f"v{n}.metrics.json").write_text(json.dumps({"sec": info["sec"], "rendered": time.time(), "stage": stage}), encoding="utf-8")
    snapshot(edir.parent.parent.name, f"{edir.name} v{n}: joined ({stage})")
    print(f"joined {out.relative_to(ROOT)} ({info['sec'] / 60:.1f} min, {stage})")


def approve_cut(edit_dir, version):
    """The user approved cut vN: lock it (cut.json), write exactly what was rendered (beat-snapped cut points) back
    into edit.json, keeping each segment's finish keys (sfx, transition, ...), then queue the finish render."""
    edir = (ROOT / edit_dir).resolve()
    rdir = ROOT / edir.parent.parent.name / "renders" / edir.name
    plan = json.loads(read_text(rdir / f"v{version}.edit.json") or "{}")
    if plan.get("stage") != "cut":
        sys.exit(f"v{version} is not a cut (stage {plan.get('stage', 'full')}): approving it finalizes instead")
    if plan.get("sections"):  # a joined long-form: the one approval locks every section it was joined from
        for sec, part in zip(plan["sections"], plan["parts"]):
            approve_cut(sec, int(re.search(r"v(\d+)\.mp4$", part).group(1)))
        queue(["join", str(edir.relative_to(ROOT))])
        return
    e = json.loads((edir / "edit.json").read_text(encoding="utf-8"))
    same = len(e["segments"]) == len(plan["segments"])
    e["segments"] = [{**{k: v for k, v in (e["segments"][i] if same else {}).items() if k not in CUT_KEYS},
                      **{k: s[k] for k in CUT_KEYS if k in s}} for i, s in enumerate(plan["segments"])]
    if not same:
        print("note: edit.json's segments changed since the cut was rendered; finish keys (sfx, transitions) need re-adding")
    (edir / "edit.json").write_text(json.dumps(e, indent=1), encoding="utf-8")
    (edir / "cut.json").write_text(json.dumps({"version": int(version), "date": time.strftime("%Y-%m-%d"),
                                               "segments": [{k: s[k] for k in CUT_KEYS if k in s} for s in e["segments"]]},
                                              indent=1), encoding="utf-8")
    snapshot(edir.parent.parent.name, f"{edir.name} v{version}: cut approved")
    print(f"cut v{version} locked; the finish renders next")
    queue(["render", str(edir.relative_to(ROOT))])


def locked(edir):
    """User rule: an approved video is final. Rendering it again needs a note written after the approval."""
    notes = notes_for(edir)
    if notes and re.match(r"\s*dropped\b", max(notes, key=lambda n: n.get("ts", 0)).get("text", ""), re.I):
        sys.exit(f"{edir.name} is dropped. Leave a note on it to reopen, then render again.")
    a = edir / "approved.json"
    if not a.exists():
        return
    since = a.stat().st_mtime
    if not any(n.get("ts", 0) > since and not is_approval(n) for n in notes):
        sys.exit(f"{edir.name}: v{json.loads(a.read_text())['version']} is approved and locked. "
                 "Leave a note on it to reopen, then render again.")


def render(edit_dir):
    edir = (ROOT / edit_dir).resolve()
    edir = edir.parent if edir.is_file() else edir
    locked(edir)
    e = json.loads((edir / "edit.json").read_text(encoding="utf-8"))
    set_format(e.get("format"))
    transcripts = json.loads((edir / "transcripts.json").read_text(encoding="utf-8"))
    src = (ROOT / e["footage"]).resolve()
    e["_edir"] = str(edir.relative_to(ROOT))
    cut = cut_lock(edir)
    finish = bool(cut)
    stage = "finish" if finish else "cut"
    if finish:
        apply_cut(e, cut)  # the approved cut, exactly: no talk or beat snapping moves it again
    else:
        snap_talk(e, transcripts)
    beats = []
    if "music" in e and e.get("beat_sync", True):  # LESSONS L17: b-roll/photo cuts and sfx hits land on the beat
        m = e["music"]
        total = sum(float(s["dur"]) if s.get("type") == "photo" else s["out"] - s["in"] for s in e["segments"])
        beats = beat_grid(*decode_mono(LIB / m["file"], m.get("start", 0), total + 5))
        if not finish:  # the cut snaps onto the plan's music, so the cut you approve already sits on the beat
            moved = snap_to_beats(e, src, transcripts, beats)
            if beats:
                print(f"beat grid: {60 / ((beats[-1] - beats[0]) / max(1, len(beats) - 1)):.0f} BPM, {moved} cuts moved onto beats")
    planned, quiet = validate(e, src, transcripts)
    nseg = len(e["segments"])
    print(f"stage: {stage}" + (f" (on the approved cut v{cut['version']})" if finish else " (picture and voice only; captions, "
                                                                                         "transitions, sfx and music come after you approve it)"))
    job = Job("render", edir.parent.parent.name, edir.name, nseg + 3, model=f"ffmpeg (NVENC GPU encode), {stage}")
    segdir = edir / "segs"
    shutil.rmtree(segdir, ignore_errors=True)
    segdir.mkdir()
    durs = []
    for i, s in enumerate(e["segments"]):
        out = segdir / f"{i:03}.mkv"
        job.step(i, f"segment {i + 1}/{nseg}: {s.get('type', 'talk')} {s.get('clip', s.get('photo'))}")
        print(f"[{i + 1}/{nseg}] {s.get('type', 'talk')} {s.get('clip', s.get('photo'))}", flush=True)
        run(seg_cmd(s, src, out, finish))
        durs.append(probe(out)["sec"])
    offsets = [sum(durs[:i]) for i in range(len(durs))]
    fmts = {run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
                 "stream=width,height,pix_fmt,color_range,color_space,r_frame_rate", "-of", "csv=p=0",
                 str(segdir / f"{i:03}.mkv")]).stdout.strip() for i in range(len(durs))}
    assert len(fmts) == 1, f"segments differ in video format (would restart the mix mid-render, L15): {fmts}"
    (segdir / "list.txt").write_text("".join(f"file '{segdir / f'{i:03}.mkv'}'\n" for i in range(len(durs))).replace("\\", "/"))
    (edir / "captions.ass").write_text(captions_ass(e, transcripts, offsets, PR.get(edir.parent.parent.name)), encoding="utf-8")
    e["_bleep"] = bleep_spans(e, transcripts, offsets) if finish else []
    if e["_bleep"]:
        print(f"bleeped {len(e['_bleep'])} swear word(s): muted and beeped, captions masked")

    client, vid = edir.parent.parent.name, edir.name
    rdir = ROOT / client / "renders" / vid
    rdir.mkdir(parents=True, exist_ok=True)
    # count saved plans too: cleanup removes old videos but keeps vN.edit.json, so numbers never repeat
    n = 1 + max([int(m.group(1)) for p in rdir.glob("v*.*") if (m := re.match(r"v(\d+)\.(mp4|edit\.json)$", p.name))], default=0)
    final = rdir / f"v{n}.mp4"

    inputs, fc, mix = build_mix(e, edir, src, segdir, offsets, durs, client, beats, finish)
    # LESSONS L14: one fixed gain to -14 LUFS + a fast peak limiter, so nothing rides the volume
    mixed = f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=first,"
    afc = ";".join(fc[1:])  # audio part only (fc[0] is the captions/video chain)
    job.step(nseg, "measuring loudness")
    gain = -14.0 - lufs_of(inputs, f"{afc};{mixed}anull", edir)
    limiter = f"aresample=192000,alimiter=limit={10 ** (-2 / 20):.4f}:attack=2:release=80:level=0,aresample=48000"  # 4x oversampled ~ true peak
    gain += -14.0 - lufs_of(inputs, f"{afc};{mixed}volume={gain:.2f}dB,{limiter}", edir)  # correct for what the limiter takes
    if not finish:  # the cut has no music: a mostly silent b-roll cut would be pushed up ~50 dB into hiss. Voice is already
        gain = max(-20.0, min(gain, 6.0))  # levelled per segment (-16 talk / -26 room), so a small trim is all it needs
    fc.append(f"{mixed}volume={gain:.2f}dB,{limiter}[a]")
    job.step(nseg + 1, f"final render v{n}")
    run([FFMPEG, "-y", "-v", "error", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
         "-map_chapters", "-1",  # concat input carries chapters; mp4 would add a stray text track
         *venc(19), *BT709, "-c:a", "aac", "-b:a", "256k",
         "-movflags", "+faststart", str(final)], cwd=edir)
    info = probe(final)
    got = info["sec"]
    assert abs(got - sum(durs)) < 0.2, f"render length {got:.2f}s != planned {sum(durs):.2f}s"
    assert info["res"] == f"{CANVAS_W}x{CANVAS_H}", f"render is {info['res']}, not the 9:16 canvas"
    # each version keeps the plan that made it, with the beat-snapped cut points it was actually rendered with
    (rdir / f"v{n}.edit.json").write_text(json.dumps({**{k: v for k, v in e.items() if not k.startswith("_")}, "stage": stage},
                                                     indent=1), encoding="utf-8")
    job.step(nseg + 2, "measuring audio for the dashboard")
    met = metrics(final, e if finish else cut_view(e), offsets, durs)
    met["stage"] = stage
    met["silent_clips"] = quiet
    met["layers"] = layer_levels(inputs, fc[:-1], mix, edir)  # per-layer curves (voice, sfx, music, ambience); fc[-1] is the final mix chain
    met["beats"] = [round(b, 2) for b in beats if b <= sum(durs)]
    (rdir / f"v{n}.metrics.json").write_text(json.dumps(met), encoding="utf-8")
    print(f"rendered {final} ({stage}, {got:.1f}s, planned {planned:.1f}s, {met['I']} LUFS, peak {met['TP']} dB)")
    cleanup(edir, rdir)
    snapshot(client, f"{vid} v{n}: rendered ({stage})")
    open_dashboard(client, vid)


def lufs_of(inputs, graph, cwd):
    """Integrated loudness of a filter graph's [a]-less tail (audio only, nothing written)."""
    r = run([FFMPEG, "-hide_banner", "-nostats", *inputs, "-filter_complex", f"{graph},ebur128[a]",
             "-map", "[a]", "-f", "null", "-"], cwd=cwd)
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)[-1])


_peaks = {}


def build_mix(e, edir, src, segdir, offsets, durs, client, beats=None, finish=True):
    """Inputs + filter chains for the final mix. Returns (inputs, fc, mix labels); fc[0] is the video chain.
    finish=False (cut stage): picture on the canvas + the levelled voice only, nothing added on top."""
    # -reinit_filter 0: never restart the filter graph mid-render (a restart resets every audio curve to t=0, L15)
    inputs = ["-reinit_filter", "0", "-f", "concat", "-safe", "0", "-i", str(segdir / "list.txt")]
    fonts = os.path.relpath(ROOT / client / "style" / "fonts", edir).replace("\\", "/")
    # the 9:16 canvas first, so captions and titles can sit in its black bars
    fc = [f"[0:v]{CANVAS_VF},subtitles=filename=captions.ass:fontsdir={fonts}[v]" if finish else f"[0:v]{CANVAS_VF}[v]"]
    mix = ["[voice]"]
    if not finish:
        fc.append("[0:a]anull[voice]")
        return inputs, fc, mix
    k = 1
    hits = []  # (file, render time its loudest moment lands on, volume)
    for s, off in zip(e["segments"], offsets):
        if "sfx" in s:
            # "at" = seconds into the segment (default: the cut), pulled onto the beat when one is within 0.2 s
            # (LESSONS L17), so a whoosh rises INTO the cut
            target = off + s["sfx"].get("at", 0)
            if beats:
                nb = min(beats, key=lambda b: abs(b - target))
                target = nb if abs(nb - target) <= 0.2 else target
            hits.append((s["sfx"]["file"], target, s["sfx"].get("vol", 0.5)))
    # free sound effects (the editor / instructions): an exact render time, not tied to a cut, never moved
    hits += [(x["file"], float(x["at"]), x.get("vol", 0.5)) for x in e.get("sfx", [])]
    for f, target, vol in hits:
        sp = LIB / f
        inputs += ["-i", str(sp)]
        if sp not in _peaks:
            _peaks[sp] = peak_time(sp)
        at, peak = _peaks[sp]
        ms = max(0, round((target - at) * 1000))
        fc.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,volume={vol * min(SFX_PEAK / peak, 8):.4f},adelay={ms}:all=1[s{k}]")
        mix.append(f"[s{k}]")
        k += 1
    spans = e.get("_bleep", [])
    if spans:  # swearing: mute ONLY the word (user rule) and a 1 kHz beep in its place
        on = "+".join(f"between(t,{a},{b})" for a, b in spans)
        fc.append(f"[0:a]volume='if({on},0,1)':eval=frame[voice]")
        inputs += ["-f", "lavfi", "-i", f"sine=frequency=1000:sample_rate=48000:duration={sum(durs) + 1:.2f}"]
        # lavfi sine plays at 1/8 amplitude: x1.4 = ~0.18 peak, about the level of the voice it replaces
        fc.append(f"[{k}:a]aformat=channel_layouts=stereo,volume='if({on},1.4,0)':eval=frame,atrim=0:{sum(durs):.3f}[bp]")
        mix.append("[bp]")
        k += 1
    else:
        fc.append("[0:a]anull[voice]")
    if "music" in e:
        m = e["music"]
        # loop the full-level body (plan start -> before the track's fade-out) with 2 s crossfades:
        # a plain loop played the fade-out + silent intro as an ~8 s hole (a user note)
        a0, a1 = m.get("start", 0), music_body_end(LIB / m["file"])
        assert a1 - a0 > 10, f"music start {a0} s leaves under 10 s before the track fades ({a1} s)"
        n = max(1, math.ceil((sum(durs) - 2) / (a1 - a0 - 2)))
        inputs += ["-i", str(LIB / m["file"])]
        parts = "".join(f"[mp{i}]" for i in range(n))
        fc.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,asplit={n}{parts}" if n > 1 else
                  f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,anull[mp0]")
        for i in range(n):
            fc.append(f"[mp{i}]atrim={a0}:{a1},asetpts=PTS-STARTPTS[mc{i}]")
        last = "mc0"
        for i in range(1, n):
            fc.append(f"[{last}][mc{i}]acrossfade=d=2:c1=tri:c2=tri[mx{i}]")
            last = f"mx{i}"
        # duck by the plan, not a sidechain: music dips only under talk segments, with 0.3 s ramps (no pumping)
        talk = [(off, off + d) for s, off, d in zip(e["segments"], offsets, durs) if s.get("type", "talk") == "talk"]
        ramps = [f"clip((t-{a - 0.3:.3f})/0.3,0,1)*clip(({b + 0.3:.3f}-t)/0.3,0,1)" for a, b in talk]
        duck = ramps[0] if ramps else "0"
        for r in ramps[1:]:
            duck = f"max({duck},{r})"
        hi, lo = m.get("vol", 0.3), m.get("duck", 0.1)  # L18: music-only parts ~2 dB under talk parts, ~13 dB under the voice while he talks
        if keyframes(m.get("keys")):  # music volume keyframes (render time) replace the fixed level; the talk dips stay
            hi = f"({kf_expr(keyframes(m['keys']), 't')})"
            lo = f"min({lo},{hi})"
        # one fixed volume apart from the talk dips (LESSONS L4: no auto-leveling on the music)
        # asetpts: with a start offset the music keeps its original timestamps, and atrim would cut it short (L6)
        # equalizer: a gentle 3 dB dip around 2.5 kHz leaves room for the voice (L18)
        fc.append(f"[{last}]equalizer=f=2500:t=q:w=1.2:g=-3,volume='{lo}+({hi}-{lo})*(1-{duck})':eval=frame,"
                  # fade in 0.3 s: a track that starts on a hit would pass the limiter before it can react
                  f"atrim=0:{sum(durs)},afade=t=in:d={float(m.get('fade_in', 0.3))},afade=t=out:st={max(0, sum(durs) - 2)}:d=2[mu]")
        mix.append("[mu]")
        k += 1
    if "ambience" in e:
        # LESSONS L5: one continuous bed under silent b-roll only (photos get just music, L18):
        # 0.8 s fade in, 1.5 s fade out that finishes just after the clip, so it never stops dead
        am = e["ambience"]
        ap = LIB / am["file"]
        regions = [(off, off + d) for s, off, d in zip(e["segments"], offsets, durs)
                   if s.get("type") == "broll" and s.get("ambience", True) and silent(src, s)]
        if regions:
            ramps = [f"clip((t-{a - 0.8:.3f})/0.8,0,1)*clip(({b + 0.3:.3f}-t)/1.5,0,1)" for a, b in regions]
            env = ramps[0]
            for r_ in ramps[1:]:
                env = f"max({env},{r_})"
            inputs += ["-stream_loop", "-1", "-i", str(ap)]
            fc.append(f"[{k}:a]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                      f"volume={am.get('level', -28) - clip_lufs(ap):.1f}dB,volume='{env}':eval=frame,"
                      f"atrim=0:{sum(durs)},afade=t=out:st={max(0, sum(durs) - 2)}:d=2[amb]")
            mix.append("[amb]")
            k += 1
    # titles in a font the user picked are drawn like text overlays (exact font file); the others stay in the ASS
    ovs = list(e.get("overlays", [])) + [
        {"kind": "text", "text": re.sub(r"\{[^}]*\}", "", t["text"]).replace("\\N", " "), "font": t["font"], "at": t["at"],
         "dur": t["dur"], "pos": "center" if t.get("center") else "title", "size": t.get("size", 96), "color": "0x" + PR.get(client)["accent"].lstrip("#"),
         "opacity": 1.0, "fade": True} for t in e.get("titles", []) if t.get("font")] if finish else []
    if ovs:  # watermark tags, logos, text: drawn last, on the canvas, so they sit where the user put them
        total = sum(durs)
        chain, last = [fc[0][:-len("[v]")] + "[b0]"], "b0"
        for i, o in enumerate(ovs):
            at, end = float(o.get("at", 0)), float(o.get("at", 0)) + float(o.get("dur", total))
            on = f"enable='between(t,{at:.2f},{end:.2f})'"
            op = max(0.0, min(1.0, float(o.get("opacity", 0.85))))
            if o.get("kind", "text") == "text":
                (edir / f"overlay{i}.txt").write_text(str(o["text"])[:200], encoding="utf-8")  # a file: no escaping games
                font = os.path.relpath(overlay_font(client, o.get("font")), edir).replace("\\", "/")
                x, y = OVERLAY_POS[o.get("pos", "br")]
                fade = (f":alpha='min(1,max(0,(t-{at:.2f})/0.15))*min(1,max(0,({end:.2f}-t)/0.25))'" if o.get("fade") else "")
                chain.append(f"[{last}]drawtext=fontfile='{font}':textfile='overlay{i}.txt':expansion=none:fontsize={int(o.get('size', 44))}:"
                             f"fontcolor={o.get('color', 'white')}@{op}:borderw=3:bordercolor=black@{op * 0.6:.2f}{fade}:"
                             f"x={x.replace('OW', 'tw').replace('W', 'w')}:y={y.replace('OH', 'th').replace('H', 'h')}:{on}[b{i + 1}]")
            else:
                inputs += ["-loop", "1", "-t", f"{total:.2f}", "-i", str(overlay_file(o["file"], client))]
                x, y = OVERLAY_POS[o.get("pos", "br")]
                chain.append(f"[{k}:v]format=rgba,scale={int(o.get('width', 220))}:-1,colorchannelmixer=aa={op}[ov{i}];"
                             f"[{last}][ov{i}]overlay=x={x.replace('OW', 'overlay_w').replace('W', 'main_w')}:"
                             f"y={y.replace('OH', 'overlay_h').replace('H', 'main_h')}:{on}[b{i + 1}]")
                k += 1
            last = f"b{i + 1}"
        fc[0] = ";".join(chain) + f";[{last}]format=yuv420p[v]"
    return inputs, fc, mix


# overlay corners on the canvas (40 px in): W/H = canvas, OW/OH = the overlay's own size; "title" = middle of the top bar
OVERLAY_POS = {"tl": ("40", "40"), "tr": ("W-OW-40", "40"), "bl": ("40", "H-OH-40"), "br": ("W-OW-40", "H-OH-40"),
               "top": ("(W-OW)/2", "40"), "bottom": ("(W-OW)/2", "H-OH-40"), "center": ("(W-OW)/2", "(H-OH)/2"),
               "title": ("(W-OW)/2", f"{TITLE_Y}-OH/2")}
# font families and whether they are safe for client work (CLAUDE.md: OFL/Apache yes; Envato = register per project;
# Space Age = personal only). One list for the Library page, the editor and render.
FONT_LICENSE = [(r"^(archivo|open_sans|playfair|permanent_marker|manrope|nunito)", "OFL / Apache: free for client work", True),
                (r"-font$|^pink-sunset", "Envato Elements: register each project", False),
                (r"^space_age", "personal use only", False)]


def font_file(f):
    """A font a plan names: a library font ("fonts/<family>/<file>.ttf", under Assets) or None. Never outside Assets/fonts."""
    p = (LIB / str(f)).resolve()
    ok = p.is_relative_to((LIB / "fonts").resolve()) and p.is_file() and p.suffix.lower() in (".ttf", ".otf")
    return p if ok else None


def font_ok(f):
    """Client-safe? (the family folder decides, as on the Library page)."""
    p = font_file(f)
    fam = p.relative_to((LIB / "fonts").resolve()).parts[0] if p else ""
    return any(ok for pat, _, ok in FONT_LICENSE if re.search(pat, fam, re.I))


def overlay_font(client, name=None):
    if name and font_file(name):  # a library font the user picked
        return font_file(name)
    fonts = sorted((ROOT / client / "style" / "fonts").glob("*.[ot]tf"))
    pick = next((f for f in fonts if name and name.lower() in f.name.lower()), None)
    return pick or next((f for f in fonts if "archivo" in f.name.lower()), fonts[0] if fonts else LIB / "fonts")


def overlay_file(f, client=""):
    """An overlay image/video: "logo" (the profile's), a library path, or "@/<project path>". Must stay inside the project."""
    p = (LIB / PR.get(client)["logo"]) if f == "logo" else (ROOT / f[2:]) if f.startswith("@/") else (LIB / f)
    p = p.resolve()
    if not p.is_relative_to(ROOT) or not p.is_file() or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
        raise ValueError(f"overlay must be an image (png/jpg/webp) inside the project: {f}")
    if any(part.startswith(".") or part in ("venv", "node_modules") for part in p.relative_to(ROOT).parts):
        raise ValueError(f"overlay must not come from app state: {f}")
    return p


def stems(edit_dir):
    """LESSONS L7: loudness of every mix input on the real timeline (0.5 s steps), from the last render's segments."""
    edir = (ROOT / edit_dir).resolve()
    e = json.loads((edir / "edit.json").read_text(encoding="utf-8"))
    src, segdir = (ROOT / e["footage"]).resolve(), edir / "segs"
    durs = [probe(p)["sec"] for p in sorted(segdir.glob("*.mkv"))]
    offsets = [sum(durs[:i]) for i in range(len(durs))]
    inputs, fc, mix = build_mix(e, edir, src, segdir, offsets, durs, edir.parent.parent.name)
    print("cuts: " + " ".join(f"{o:.1f}" for o in offsets))
    for lab, rms in layer_levels(inputs, fc, mix, edir).items():
        print(f"{lab:8} " + " ".join("·" if x is None else f"{x:.0f}" for x in rms))


def layer_levels(inputs, fc, mix, cwd):
    """RMS level (dBFS, every 0.5 s, before the final gain) of each mix input on its own. None = silent."""
    out = {}
    for lab in mix:
        sinks = ";".join(f"{x}anullsink" for x in mix if x != lab)
        r = run([FFMPEG, "-hide_banner", "-nostats", *inputs, "-filter_complex",
                 f"{';'.join(fc[1:])};{lab}asetnsamples=24000,astats=metadata=1:reset=1,"
                 f"ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file=-[o]" + (f";{sinks}" if sinks else ""),
                 "-map", "[o]", "-f", "null", "-"], cwd=cwd)
        vals = [float(x) for x in re.findall(r"RMS_level=(\S+)", r.stdout)]
        out[lab.strip("[]")] = [round(v, 1) if v > -90 else None for v in vals]  # -inf/nan/very low = silent
    return out


def snapshot(client, msg):
    """Commit the client's plans, notes and measurements to its private work repo (<client>/.git, its .gitignore
    keeps media and transcripts out). Local only: pushing is the user's call. Never fails a render."""
    repo = ROOT / client
    if not (repo / ".git").exists():
        return
    try:
        run(["git", "-C", str(repo), "add", "-A"])
        if run(["git", "-C", str(repo), "status", "--porcelain"]).stdout.strip():
            run(["git", "-C", str(repo), "commit", "-q", "-m", msg])
            print(f"history: committed '{msg}'")
    except (RuntimeError, OSError) as ex:
        print(f"history: commit skipped ({str(ex)[:200]})")


def cleanup(edir, rdir, keep=2):
    """Keep the newest `keep` render videos (latest + one to compare); older .mp4s go to the Recycle Bin.
    Each version's small plan + metrics files stay, so the history and notes still make sense."""
    shutil.rmtree(edir / "segs", ignore_errors=True)  # intermediates, rebuilt on every render
    approved = json.loads(read_text(edir / "approved.json") or "{}").get("version")
    for old in sorted(rdir.glob("v*.mp4"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))[:-keep]:
        if old.stem == f"v{approved}":  # the version the user approved is never thrown away
            continue
        trash(old)
        print(f"cleanup: {old.name} moved to the Recycle Bin (plan and metrics kept)")


def metrics(final, e, offsets, durs):
    """Loudness overall + per segment, and where every element sits on the timeline (dashboard tags)."""
    r = run([FFMPEG, "-hide_banner", "-nostats", "-i", str(final), "-vn", "-af",
             "ebur128=metadata=1:peak=true,ametadata=mode=print:key=lavfi.r128.M:file=-", "-f", "null", "-"])
    pts = [float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stdout)]
    # values can be "-inf" or "nan" on silent windows; float() handles both, and they're filtered out below
    mom = [float(x) for x in re.findall(r"lavfi\.r128\.M=(\S+)", r.stdout)]

    def avg(a, b):  # energy mean of momentary loudness inside [a, b)
        v = [10 ** (m / 10) for t, m in zip(pts, mom) if a <= t < b and m > -70]  # nan > -70 is False
        return round(10 * math.log10(sum(v) / len(v)), 1) if v else None

    def num(key):  # None when ebur128 has no number (a silent cut prints "-inf"; JSON can't hold that)
        m = re.findall(rf"{key}:\s+(-?[\d.]+)\s", r.stderr)
        return float(m[-1]) if m else None
    segs = [{"type": s.get("type", "talk"), "src": s.get("clip") or s.get("photo"), "in": s.get("in", 0), "start": round(o, 2),
             "dur": round(d, 2), "lufs": avg(o, o + d)} for s, o, d in zip(e["segments"], offsets, durs)]
    return {"I": num("I"), "TP": num("Peak"), "LRA": num("LRA"), "sec": round(sum(durs), 2), "segments": segs,
            "sfx": [{"at": round(o + s["sfx"].get("at", 0), 2), "file": Path(s["sfx"]["file"]).name}
                    for s, o in zip(e["segments"], offsets) if "sfx" in s],
            "titles": e.get("titles", []), "music": Path(e["music"]["file"]).stem if "music" in e else None,
            "duck": [[g["start"], round(g["start"] + g["dur"], 2)] for g in segs if g["type"] == "talk"],
            "rendered": time.time()}


# ---------------------------------------------------------------- app

def open_dashboard(client="", vid=""):
    """Make sure the AexoEdits engine runs (the app and the phone update live; alerts come through ntfy).
    Nothing opens a window: the queue may run overnight."""
    port = int(os.environ.get("AEXO_ENGINE_PORT", 8766))
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            return
    pyw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(pyw if pyw.exists() else sys.executable), str(APP / "tools" / "engine.py")], cwd=ROOT,
                     creationflags=(subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0,
                     start_new_session=os.name != "nt", close_fds=True)


def series_number(src):
    """Position of a place in the trip (1 = filmed first), from the lowest IMG number in each footage folder."""
    first = {}
    for d in src.parent.iterdir():
        nums = [int(m.group(1)) for p in d.iterdir() if (m := re.match(r"IMG_(\d+)", p.name))] if d.is_dir() else []
        if nums:
            first[re.sub(r"^done ", "", d.name)] = min(nums)
    order = sorted(first, key=first.get)
    place = re.sub(r"^done ", "", src.name)
    return order.index(place) + 1 if place in order else None  # no IMG_ names: the caller numbers it after the others


def write_titles(client):
    """<client>/shorts_edited/titles_descriptions.txt: title + description of every final, in trip order,
    ready to paste into YouTube (user rule: everything for scheduling in one folder)."""
    out = ROOT / client / "shorts_edited"
    rows = []
    for ed in (ROOT / client / "edits").iterdir():
        appr = json.loads(read_text(ed / "approved.json") or "{}")
        if not appr.get("final"):
            continue
        # edit.json first: title/description fixes made after approval must reach the file
        yt = json.loads(read_text(ed / "edit.json") or "{}").get("youtube") or json.loads(
            read_text(ROOT / client / "renders" / ed.name / f"v{appr['version']}.edit.json") or "{}").get("youtube", {})
        rows.append((Path(appr["final"]).name, yt))
    rows = [r for r in rows if re.match(r"final_\d+_", r[0])]  # skip anything still in an older naming layout
    rows.sort(key=lambda r: int(re.match(r"final_(\d+)_", r[0]).group(1)))
    lines = [f"{PR.get(client)['label'] or client} shorts: titles and descriptions for YouTube", "=" * 64, ""]
    for name, yt in rows:
        lines += [f"FILE: {name}", f"TITLE: {yt.get('title', '(title missing: write it on the video page)')}", "DESCRIPTION:",
                  yt.get("description", "(description missing: write it on the video page)"), "", "-" * 64, ""]
    (out / "titles_descriptions.txt").write_text("\n".join(lines), encoding="utf-8")


def to_916(src, dst):
    """The upload file on the 9:16 canvas. Renders since 2026-11-21 already are 9:16 and are copied as they are;
    an older 4:3 render is put on the canvas (audio copied untouched, so loudness stays as rendered)."""
    src, dst = Path(src), Path(dst)
    tmp = dst.with_name(dst.stem + ".tmp.mp4")
    a = probe(src)
    if a["res"] == f"{CANVAS_W}x{CANVAS_H}":
        shutil.copy2(src, tmp)
    else:
        run([FFMPEG, "-y", "-v", "error", "-i", str(src), "-vf", CANVAS_VF, *venc(19), *BT709,
             "-c:a", "copy", "-movflags", "+faststart", str(tmp)])
    b = probe(tmp)
    assert b["res"] == f"{CANVAS_W}x{CANVAS_H}" and abs(a["sec"] - b["sec"]) < 0.1, f"9:16 output off: {b}"
    os.replace(tmp, dst)  # a new file: vN.mp4 in renders stays as it was


def canvas(edit_dir):
    """Re-make an approved video's final in 9:16 from its render (pipeline.py canvas <edit dir>)."""
    edir = (ROOT / edit_dir).resolve()
    appr = json.loads(read_text(edir / "approved.json") or "{}")
    if not appr.get("final"):
        sys.exit(f"{edir.name}: not approved yet")
    to_916(ROOT / edir.parent.parent.name / "renders" / edir.name / f"v{appr['version']}.mp4", ROOT / appr["final"])
    print(f"9:16: {appr['final']}")


def finalize(edit_dir, version):
    """User approved vN: record it, put it in <client>/shorts_edited as final_<n>_<place>.mp4 (n = trip order),
    refresh titles_descriptions.txt, mark the source folder 'done <place>', recycle the other render videos."""
    edir = (ROOT / edit_dir).resolve()
    client, vid = edir.parent.parent.name, edir.name
    rdir = ROOT / client / "renders" / vid
    mp4 = rdir / f"v{version}.mp4"
    if not mp4.exists():
        sys.exit(f"{mp4.name} not found (cleaned up?): render it again first")
    if json.loads(read_text(rdir / f"v{version}.edit.json") or "{}").get("stage") == "cut":
        sys.exit(f"v{version} is a cut (no captions, sfx or music yet): approving it locks the cut and renders the finish")
    e = json.loads((edir / "edit.json").read_text(encoding="utf-8"))
    if e.get("sections"):  # a joined 16:9 long-form: copied as it is (no 9:16 canvas, no source folder to mark)
        final = ROOT / client / "long_edited" / f"{vid}.mp4"
        final.parent.mkdir(exist_ok=True)
        shutil.copy2(mp4, final)
        (edir / "approved.json").write_text(json.dumps({"version": int(version), "date": time.strftime("%Y-%m-%d"),
                                                        "final": str(final.relative_to(ROOT)).replace("\\", "/")}), encoding="utf-8")
        print(f"final: {final}")
        return
    src = (ROOT / e["footage"]).resolve()
    place = re.sub(r"^done ", "", src.name)
    outdir = ROOT / client / "shorts_edited"
    outdir.mkdir(exist_ok=True)
    n = None if e.get("moment") else series_number(src)
    if n is None:  # a moment from a long video (several share one source) or footage without IMG_ names: numbered after the finals
        prev = json.loads(read_text(edir / "approved.json") or "{}").get("final", "")
        m = re.match(r"final_(\d+)_", Path(prev).name)
        nums = [int(x.group(1)) for p in outdir.glob("final_*.mp4") if (x := re.match(r"final_(\d+)_", p.name))]
        name = vid if e.get("moment") else place
        final = outdir / f"final_{int(m.group(1)) if m else max(nums, default=0) + 1}_{name}.mp4"
        olds = [*outdir.glob(f"final_*_{name}.mp4")]
    else:
        final = outdir / f"final_{n}_{place}.mp4"
        olds = [*outdir.glob(f"final_*_{place}.mp4"), *rdir.glob("final_*.mp4")]  # re-approval / older layout
    for old in olds:
        trash(old)  # user rule: deletions stay recoverable
    to_916(mp4, final)
    (edir / "approved.json").write_text(json.dumps({"version": int(version), "date": time.strftime("%Y-%m-%d"),
                                                    "final": str(final.relative_to(ROOT)).replace("\\", "/")}), encoding="utf-8")
    if not e.get("youtube"):
        print("note: no youtube title/description in edit.json yet; titles_descriptions.txt will say so")
    # mark the source folder when the profile asks for it ("mark_done": true): "done <place>"; every path that points at it follows.
    # Not for a moment: the long video's other moments still use that folder.
    if PR.get(client).get("mark_done") and not src.name.startswith("done ") and not e.get("moment"):
        done = src.with_name(f"done {src.name}")
        src.rename(done)
        old_rel, new_rel = str(src.relative_to(ROOT)).replace("\\", "/"), str(done.relative_to(ROOT)).replace("\\", "/")
        eds = [x for x in (ROOT / client / "edits").iterdir() if x.is_dir()]  # every plan that uses this folder follows
        for p in [f for x in eds for f in (x / "edit.json", x / "clips.md", *(ROOT / client / "renders" / x.name).glob("v*.edit.json"))]:
            t = read_text(p)
            if t:
                p.write_text(t.replace(old_rel, new_rel).replace(old_rel.replace("/", "\\"), new_rel.replace("/", "\\")), encoding="utf-8")
        print(f"marked source: {done.relative_to(ROOT)}")
    keep = {mp4.name}
    for other in rdir.glob("v*.mp4"):
        if other.name not in keep:
            trash(other)
            print(f"cleanup: {other.name} moved to the Recycle Bin")
    write_titles(client)
    try:  # learn from every approval, so the next plan starts closer to the user's taste (phase 6)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import planner
        planner.learn(client)
    except (SystemExit, OSError, ValueError, KeyError) as ex:
        print(f"learn skipped: {ex}")
    snapshot(client, f"{vid} v{version}: approved, final made")
    print(f"final: {final}")


def backfill_metrics(edit_dir):
    """Write vN.metrics.json for older renders (timings from each version's saved plan)."""
    edir = (ROOT / edit_dir).resolve()
    rdir = ROOT / edir.parent.parent.name / "renders" / edir.name
    for mp4 in sorted(rdir.glob("v*.mp4")):
        if (rdir / f"{mp4.stem}.metrics.json").exists() or not (rdir / f"{mp4.stem}.edit.json").exists():
            continue
        e = json.loads((rdir / f"{mp4.stem}.edit.json").read_text(encoding="utf-8"))
        durs = [float(s["dur"]) if s.get("type") == "photo" else s["out"] - s["in"] for s in e["segments"]]
        met = metrics(mp4, e, [sum(durs[:i]) for i in range(len(durs))], durs)
        (rdir / f"{mp4.stem}.metrics.json").write_text(json.dumps(met), encoding="utf-8")
        print(f"{mp4.name}: {met['I']} LUFS")


def selftest():
    assert ass_time(3723.456) == "1:02:03.46"
    words = [[0, .2, "we"], [.2, .4, "walked"], [.4, .6, "an"], [.6, .8, "hour."], [.8, 1, "that"], [2, 2.2, "counts"]]
    assert [len(c) for c in chunk_words(words)] == [3, 1, 1, 1]
    assert slug("Lake d_Town Downtown") == "lake-d-town-downtown"
    assert slug("done Maple Brewing CDA") == "maple-brewing-cda"
    assert is_approval({"text": "Approved."}) and is_approval({"text": "approved (from phone)"}) and is_approval({"text": "x", "approve": True})
    assert not is_approval({"text": "approved the music but fix the title"})
    import tempfile
    with tempfile.TemporaryDirectory() as t:  # finalize numbering: IMG_ order first, other footage gets None (numbered after)
        for d, f in (("b", "IMG_0200.mov"), ("done a", "IMG_0100.mov"), ("phone", "clip1.mp4")):
            (Path(t) / d).mkdir()
            (Path(t) / d / f).touch()
        assert [series_number(Path(t) / d) for d in ("done a", "b", "phone")] == [1, 2, None]
    e = {"segments": [{"type": "talk", "clip": "c", "in": 0, "out": 1.0}]}
    tr = {"c": {"segments": [{"words": [[0, .3, "a"], [.3, .9, "b"], [.95, 1.2, "c."]]}]}}
    ends = [ln.split(",")[2] for ln in captions_ass(e, tr, [0]).splitlines() if ln.startswith("Dialogue")]
    assert max(ends) <= "0:00:01.00", ends  # captions clamp to the segment end
    # captions in the bottom black bar, titles in the top one (user, 2026-11-21), never over the picture
    assert PIC_TOP + PIC_H < CAPTION_Y < CANVAS_H and 0 < TITLE_Y < PIC_TOP, (CAPTION_Y, TITLE_Y)
    ass = captions_ass({**e, "titles": [{"text": "Outpost", "at": 0, "dur": 1}]}, tr, [0])
    caps = [ln for ln in ass.splitlines() if ",Cap," in ln]
    assert f"PlayResY: {CANVAS_H}" in ass and caps and all(f"\\pos({CANVAS_W // 2},{CAPTION_Y})" in ln for ln in caps), ass
    assert f"\\pos({CANVAS_W // 2},{TITLE_Y})" in ass
    # swearing: only the word is muted + beeped, and its caption keeps the first letter (user, 2026-11-21)
    assert censor("clusterfuck,") == "clusterf***," and censor("Damn") == "D***" and censor("dampen") == "dampen"
    sw = {"c": {"sec": 5, "segments": [{"words": [[0.0, 0.3, "oh"], [0.4, 0.8, "shit,"], [0.9, 1.2, "nice"]]}]}}
    sp = bleep_spans({"segments": [{"type": "talk", "clip": "c", "in": 0.2, "out": 1.5}]}, sw, [10.0])
    assert sp == [(10.17, 10.63)], sp  # render time: offset 10 + (0.4 - 0.2), padded 0.03
    assert bleep_spans({"bleep": False, "segments": [{"type": "talk", "clip": "c", "in": 0, "out": 1.5}]}, sw, [0]) == []
    ass_sw = captions_ass({"segments": [{"type": "talk", "clip": "c", "in": 0, "out": 1.5}]}, sw, [0])
    assert "S***" in ass_sw and "SHIT" not in ass_sw
    for st in CAPTION_STYLES:  # every caption style writes valid events in the bottom bar
        a2 = captions_ass({"caption_style": st, "segments": [{"type": "talk", "clip": "c", "in": 0, "out": 1.5}]}, sw, [0])
        assert a2.count(",Cap,") >= 1 and str(CAPTION_Y) in a2, st
    assert ",Cap," not in captions_ass({"captions": False, "segments": [{"type": "talk", "clip": "c", "in": 0, "out": 1.5}]}, sw, [0])
    # keyframes: linear between keys, held outside them
    ke = kf_expr([[0, 1.0], [2, 1.2]], "T")
    assert abs(eval(ke.replace("if(", "_if(").replace("lt(", "_lt(").replace("clip(", "_clip(").replace("T", "1"),
                    {"_if": lambda c, a, b: a if c else b, "_lt": lambda a, b: a < b, "_clip": lambda v, a, b: max(a, min(b, v))}) - 1.1) < 1e-9
    assert keyframes([[2, 1.2], [0, 1.0]]) == [[0.0, 1.0], [2.0, 1.2]] and keyframes([1.0, 1.1]) is None
    assert zooms({"zoom": [[0, 1.0], [1, 1.3]]}) == (1.0, 1.3)
    # two approvals: the cut stage mixes only the voice; the finish must keep the locked cut exactly
    cut = {"version": 3, "segments": [{"type": "talk", "clip": "c", "in": 0.5, "out": 2.0}]}
    apply_cut({"segments": [{"type": "talk", "clip": "c", "in": 0.5, "out": 2.0, "sfx": {"file": "x"}, "transition": "flash"}]}, cut)
    for changed in ({"type": "talk", "clip": "c", "in": 0.6, "out": 2.0}, {"type": "talk", "clip": "d", "in": 0.5, "out": 2.0}):
        try:
            apply_cut({"segments": [changed]}, cut)
            raise AssertionError(f"a changed cut was accepted: {changed}")
        except SystemExit:
            pass
    cv = cut_view({"music": {"file": "m"}, "titles": [1], "segments": [{"type": "talk", "clip": "c", "in": 0, "out": 1, "sfx": {"file": "x"}}]})
    assert "music" not in cv and "titles" not in cv and "sfx" not in cv["segments"][0], cv
    _, vfc, vmix = build_mix({"segments": [], "music": {"file": "m"}}, ROOT, ROOT, ROOT, [], [], "General", finish=False)
    assert vmix == ["[voice]"] and "subtitles" not in vfc[0] and CANVAS_VF in vfc[0], (vfc, vmix)
    import numpy as np
    sr = 22050
    click = np.zeros(sr * 12, dtype=np.float32)
    for i in range(24):  # a 120 BPM click track: beats every 0.5 s
        click[int(i * 0.5 * sr):int(i * 0.5 * sr) + 300] = np.random.default_rng(i).uniform(-1, 1, 300)
    bg = beat_grid(click, sr)
    assert bg and abs(np.median(np.diff(bg)) - 0.5) < 0.03, f"beat grid off: {np.median(np.diff(bg)) if bg else None}"
    st = {"segments": [{"type": "talk", "clip": "c", "in": 1.0, "out": 2.5}]}
    snap_talk(st, {"c": {"sec": 5, "segments": [{"words": [[0.2, 0.9, "a"], [1.05, 1.6, "b"], [2.4, 2.8, "c"], [2.85, 3.1, "d"]]}]}})
    assert st["segments"][0]["in"] == 0.93 and st["segments"][0]["out"] == 2.38, st  # "c" is mostly outside: not included
    st = {"segments": [{"type": "talk", "clip": "c", "in": 0.3, "out": 0.9}]}  # touching words (a real clip)
    snap_talk(st, {"c": {"sec": 5, "segments": [{"words": [[0.0, 0.18, "have"], [0.18, 0.38, "here"], [0.38, 0.66, "okay"], [0.66, 1.2, "huge"]]}]}})
    assert st["segments"][0]["in"] == 0.38 and st["segments"][0]["out"] == 0.66, st  # exactly on the word edges
    st = {"segments": [{"type": "talk", "clip": "c", "in": 0.3, "out": 1.0}, {"type": "talk", "clip": "c", "in": 2.4, "out": 3.1, "lead": 1.5}]}
    snap_talk(st, {"c": {"sec": 5, "segments": [{"words": [[0.2, 0.9, "a"], [2.4, 2.8, "c"]]}]}})
    assert st["segments"][0]["out"] == st["segments"][1]["in"] == 0.92, st  # no replayed footage between cuts
    import tempfile
    with tempfile.TemporaryDirectory() as td:  # approved = locked until a newer (non-approval) note reopens it
        ed = Path(td) / "C" / "edits" / "v"
        ed.mkdir(parents=True)
        (Path(td) / "C" / "notes").mkdir()
        (ed / "approved.json").write_text('{"version": 2}')
        nf = Path(td) / "C" / "notes" / "v.jsonl"
        nf.write_text(json.dumps({"ts": time.time() + 5, "text": "Approved!"}) + "\n")
        try:
            locked(ed)
            raise AssertionError("approved video was not locked")
        except SystemExit:
            pass
        nf.write_text(nf.read_text() + json.dumps({"ts": time.time() + 5, "text": "one more change"}) + "\n")
        locked(ed)  # reopened: no exit
        (ed / "cut.json").write_text(json.dumps({"version": 1, "segments": []}))  # a "recut" note reopens the cut
        assert cut_lock(ed)["version"] == 1
        nf.write_text(nf.read_text() + json.dumps({"ts": time.time() + 5, "text": "Recut: the intro runs long"}) + "\n")
        assert cut_lock(ed) == {} and not (ed / "cut.json").exists() and (ed / "cut.v1.json").exists()
    assert (PIC_H, PIC_TOP) == (810, 555), (PIC_H, PIC_TOP)
    with tempfile.TemporaryDirectory() as td:  # 9:16 canvas: a 4:3 render is padded, a 9:16 one is copied untouched
        a, b, c = (Path(td) / f"{x}.mp4" for x in "abc")
        run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"testsrc=size={W}x{H}:rate={FPS}:duration=0.5", "-f", "lavfi",
             "-i", "anullsrc=r=48000:cl=stereo", "-shortest", *venc(19), "-c:a", "aac", str(a)])
        to_916(a, b)
        assert probe(b)["res"] == f"{CANVAS_W}x{CANVAS_H}", probe(b)
        to_916(b, c)
        assert b.read_bytes() == c.read_bytes(), "a 9:16 render must be copied, not re-encoded"
        for t in sorted(TRANSITIONS):  # every transition plays over the first frames and keeps the length exactly
            r = run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"testsrc=size={W}x{H}:rate={FPS}:duration=1",
                     "-vf", f"{transition_vf(t)},setsar=1,format=yuv420p", "-f", "framemd5", "-"])
            assert sum(1 for ln in r.stdout.splitlines() if ln and not ln.startswith("#")) == FPS, f"{t} changed the frame count"
    mt = LIB / "music/yt-audio-library/haxhigeaszy - Mountain Time.mp3"
    if mt.exists():  # 113 s track that fades out: the loop seam must sit before the fade
        assert 100 <= music_body_end(mt) <= 111, music_body_end(mt)
    seg_e = {"segments": [{"type": "talk", "clip": "a", "in": 0, "out": 2.1}, {"type": "photo", "photo": "p", "dur": 2.8}]}
    snap_to_beats(seg_e, None, {"a": {"sec": 9}}, [0.5 * i for i in range(20)])
    assert abs(2.1 + seg_e["segments"][1]["dur"] - 5.0) < 1e-6, "photo end should land on the 5.0 s beat"
    assert clean_reply('Here\'s a one-sentence summary for a video editor, under 25 words: “A visit to a brewery.”') == "A visit to a brewery."
    shared = re.findall(r"^- \*\*(L\d+) \[all\]", read_text(APP / "LESSONS.md"), re.M)
    assert [x.split(":")[0][2:] for x in lessons_for("zz-no-such-profile")] == shared, "lesson scoping broke"
    assert limit_resources(), "CPU cap could not be applied"  # user rule: 90 % CPU, below-normal priority
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import planner
    import clipper
    import editops
    import starter
    PR.selftest()
    starter.selftest()
    from unittest import mock
    with mock.patch(__name__ + ".ALERTS_ON", ROOT / ".pipeline" / "no-such-switch"), mock.patch.object(urllib.request, "urlopen") as u:
        assert push("t", "m") is False and not u.called, "no phone alerts while the app is closed"
    with mock.patch(__name__ + ".push", lambda *a, **k: (a, k)):
        a, k = notify_job({"id": 7, "cmd": ["render", "SomeProfile/edits/some-video"]}, True)
        assert "SomeProfile" not in json.dumps([a, k]) and "some-video" not in json.dumps([a, k]), "no names in phone alerts"
    one = {"segments": [{"type": "talk", "clip": "c", "in": 0, "out": 1.5}]}
    sw1 = {"c": {"segments": [{"words": [[0.1, 0.5, "hello"]]}]}}
    assert "&H001A7AF0" in captions_ass(one, sw1, [0], {**PR.DEFAULT, "accent": "#F07A1A"}), "a profile accent reaches the captions"
    assert "&H001A7AF0" not in captions_ass(one, sw1, [0]) and "Archivo" in captions_ass(one, sw1, [0])
    planner.selftest()
    clipper.selftest()
    editops.selftest()
    print("selftest ok")


if __name__ == "__main__":
    limit_resources()  # every CLI run, queue worker and job: stays under CPU_CAP (user rule)
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "prep" and len(sys.argv) == 4:
        prep(sys.argv[2], sys.argv[3])
    elif cmd == "render" and len(sys.argv) == 3:
        render(sys.argv[2])
    elif cmd == "map" and len(sys.argv) == 3:  # (re)build the concept map + clips.md for a prepped video
        ed = (ROOT / sys.argv[2]).resolve()
        footage = re.search(r"^footage: (.+)$", read_text(ed / "clips.md"), re.M).group(1).strip()
        trs = json.loads(read_text(ed / "transcripts.json"))
        build_map(ed, (ROOT / footage).resolve(), trs, ed.parent.parent.name)
        write_clips_md(ed, (ROOT / footage).resolve(), trs, ed.parent.parent.name)
    elif cmd == "ingest" and len(sys.argv) == 4:  # ingest <video> <Client>: a video uploaded into the editor
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import editops
        editops.ingest(sys.argv[2], sys.argv[3])
    elif cmd == "clip" and len(sys.argv) in (4, 5):  # clip <video> <Client> [--force]: long video -> up to 7 moment shorts
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import clipper
        clipper.clip(sys.argv[2], sys.argv[3], force=sys.argv[4:] == ["--force"])
    elif cmd == "learn" and len(sys.argv) in (2, 3):  # learn [Profile]: approved edits -> style/learned.json + guide.md
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import planner, core
        for c in sys.argv[2:] or [c for c in core.niches() if (ROOT / c / "edits").is_dir()]:
            planner.learn(c)
    elif cmd == "plan" and len(sys.argv) in (3, 4):  # plan <edit dir> [--force]: the local planner writes edit.json
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import planner
        planner.plan(sys.argv[2], force=sys.argv[3:] == ["--force"])
    elif cmd == "cut" and len(sys.argv) == 4:  # cut <edit dir> <N>: the user approved cut vN -> lock it, queue the finish
        approve_cut(sys.argv[2], int(sys.argv[3]))
    elif cmd == "join" and len(sys.argv) == 3:  # join <long-form edit dir>: its sections' latest renders as one video
        join(sys.argv[2])
    elif cmd == "finalize" and len(sys.argv) == 4:  # finalize <edit dir> <version the user approved>
        finalize(sys.argv[2], int(sys.argv[3]))
    elif cmd == "queue" and sys.argv[2:] == ["status"]:  # agents and the app share one queue
        print(queue_status())
    elif cmd == "queue" and sys.argv[2:] == ["pause"]:  # finish the running job, start no new one
        queue_edit(lambda q: q.__setitem__("paused", True))
        print("paused: the running job finishes, nothing new starts. `queue resume` runs it again.")
    elif cmd == "queue" and (len(sys.argv) >= 4 or sys.argv[2:] == ["resume"]):  # queue render <dir> [<dir>...] (shown on the dashboard)
        queue(sys.argv[2:])
    elif cmd == "phone":  # phone setup | phone test (alerts + Tailscale address)
        phone(sys.argv[2:])
    elif cmd == "canvas" and len(sys.argv) == 3:  # approved final -> 9:16 canvas again
        canvas(sys.argv[2])
    elif cmd == "stems" and len(sys.argv) == 3:
        stems(sys.argv[2])
    elif cmd == "metrics" and len(sys.argv) == 3:
        backfill_metrics(sys.argv[2])
    elif cmd == "test":
        selftest()
    else:
        sys.exit(__doc__)

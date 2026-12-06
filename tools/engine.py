"""AexoEdits engine: the local API + the app's screens (app/dist).

    venv\\Scripts\\python.exe tools\\engine.py        -> http://127.0.0.1:8766

Data and rules come from tools/core.py, plus summaries for the app:
/api/overview (what's going on, what needs you, what to do next, what's done), /api/coordinator (is Claude active).
This machine only for now; the phone comes in stage 2 (Tailscale).
"""
import json, os, re, subprocess, sys, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core as D  # noqa: E402
import profiles as PR  # noqa: E402
from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402


def write_json(p, obj):
    __import__("pipeline").write_json(p, obj)  # atomic; pipeline is imported lazily here


ROOT = D.ROOT
PORT = int(__import__("os").environ.get("AEXO_ENGINE_PORT", 8766))  # another port only for a test engine beside the app
DIST = D.APP / "app" / "dist"
CLAUDE = Path.home() / ".claude" / "projects"
app = FastAPI(title="AexoEdits engine", docs_url=None, redoc_url=None)
ALLOWED = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
if __import__("os").environ.get("AEXO_DEV"):  # `npm run dev`: vite on 5173 proxies to us (any other site on 5173 is not trusted)
    ALLOWED |= {"localhost:5173", "127.0.0.1:5173"}


PHONE = ROOT / ".pipeline" / "phone.json"


def phone_cfg():
    return D.load(PHONE) if PHONE.exists() else {}


def tailnet_ok(request):
    """Requests through `tailscale serve` arrive on loopback with a *.ts.net Host and Tailscale's identity headers.
    Only the owner's devices pass (phone.json "user" = the Tailscale account this PC is signed in with)."""
    host = request.headers.get("host", "")
    own = (phone_cfg().get("url") or "").split("//", 1)[-1].strip("/")
    if not host.endswith(".ts.net") or (own and host != own):  # only this PC's own tailnet name
        return False
    login = request.headers.get("tailscale-user-login", "")
    if not login:  # no identity = not from a signed-in tailnet device (e.g. Funnel): refuse
        return False
    cfg = phone_cfg()
    if not cfg.get("user"):  # the owner is the account this PC is signed in to Tailscale with, never "whoever came first"
        import pipeline as P
        url, cfg["user"] = P.tailscale_self()
        if not cfg["user"]:
            return False
        PHONE.parent.mkdir(exist_ok=True)
        P.write_json(PHONE, cfg)
    return login == cfg["user"]


@app.middleware("http")
async def guard(request: Request, call_next):
    """This PC, or the owner's own devices over Tailscale. Only our own screens may change things."""
    if request.client and request.client.host not in ("127.0.0.1", "::1"):
        return JSONResponse({"error": "local only"}, 403)  # never listens beyond loopback, but be sure
    host = request.headers.get("host", "")
    remote = host.endswith(".ts.net")
    if remote and not tailnet_ok(request):
        return JSONResponse({"error": "not your device"}, 403)
    if not remote and host not in ALLOWED:  # blocks DNS rebinding: a web page can't reach us under another name
        return JSONResponse({"error": "unknown host"}, 403)
    # GETs too: another site (any port on localhost counts as "same-site") must not embed or probe our files.
    # Top-level navigation is fine (the page can't read it); no header = curl / agents.
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none") \
            and request.headers.get("sec-fetch-mode") != "navigate":
        return JSONResponse({"error": "forbidden origin"}, 403)
    if request.method != "GET":
        origin = request.headers.get("origin", "")
        ok_host = remote or host in ALLOWED
        ok_origin = not origin or origin.split("//", 1)[-1] in ALLOWED or origin.split("//", 1)[-1] == host
        if not (ok_host and ok_origin):
            return JSONResponse({"error": "forbidden origin"}, 403)
    return await call_next(request)


def reply(res):
    code, payload = res
    return JSONResponse(payload if isinstance(payload, dict) else {"result": payload}, code)


# ---------------------------------------------------------------- summaries

_cache = {"t": 0, "data": None}


def data():
    """core.data(), cached for 2 s (it reads every plan, map and render)."""
    if time.time() - _cache["t"] > 2 or _cache["data"] is None:
        _cache.update(t=time.time(), data=D.data())
    return _cache["data"]


def overview():
    d, s = data(), D.system()
    q = s["queue"]
    vids = []
    for v in d["videos"]:
        latest = v["renders"][-1] if v["renders"] else None
        vids.append({"client": v["client"], "vid": v["vid"], "title": v["title"], "type": v["type"], "stage": v["stage"],
                     "next": v["next"], "final": v["final"], "footage": v["footage"],
                     "latest": latest and {"name": latest["name"], "url": latest["url"], "sec": latest["sec"], "I": latest["I"],
                                           "mtime": latest["mtime"]},
                     "renders": len(v["renders"]), "notes": len(v["notes"]), "score": (v.get("moment") or {}).get("score"),
                     "updated": max([e["t"] for e in v["events"]], default=0)})
    attention, nextup = [], []
    norm = lambda c: [x.replace("\\", "/") for x in c]  # noqa: E731
    for i in q["items"]:
        later_ok = any(j["status"] == "done" and norm(j["cmd"]) == norm(i["cmd"]) and j.get("ended", 0) > i.get("ended", 0)
                       for j in q["items"])
        gone = len(i["cmd"]) > 1 and not (ROOT / i["cmd"][1]).exists()  # e.g. a folder renamed since
        if i["status"] == "failed" and time.time() - i.get("ended", 0) < 86400 and not later_ok and not gone:
            attention.append({"kind": "failed", "text": f"{i['cmd'][0]} failed: {i['cmd'][-1] if len(i['cmd']) > 1 else ''}",
                              "detail": i.get("result", ""), "id": i["id"]})
    if q.get("waiting"):
        attention.append({"kind": "waiting", "text": f"Queue {q['waiting']}"})
    for g in s.get("gpu_others", []):
        attention.append({"kind": "gpu", "text": f"GPU clash risk: {g}"})
    for v in vids:
        if v["stage"] == "review":
            attention.append({"kind": "review", "text": f"{v['title']}: {v['latest']['name']} is ready to review",
                              "client": v["client"], "vid": v["vid"], "route": v.get("route")})
        elif v["stage"] in ("notes", "replanned"):
            nextup.append({"kind": "claude", "text": v["next"], "client": v["client"], "vid": v["vid"], "title": v["title"], "route": v.get("route")})
        elif v["stage"] in ("new", "planned"):
            nextup.append({"kind": "you", "text": v["next"], "client": v["client"], "vid": v["vid"], "title": v["title"], "route": v.get("route")})
        elif v["stage"] in ("finishing", "prepped"):
            nextup.append({"kind": "auto", "text": v["next"], "client": v["client"], "vid": v["vid"], "title": v["title"], "route": v.get("route")})
    done = sorted([{"what": f"{v['title']} final", "t": v["updated"], "client": v["client"], "vid": v["vid"], "file": v["final"], "route": v.get("route")}
                   for v in vids if v["stage"] == "approved"], key=lambda x: -x["t"])
    by_client = {}
    for p in sorted(p for p in ROOT.iterdir() if (p / "edits").is_dir() and not p.name.startswith(("_", "."))):  # empty profiles too
        by_client[p.name] = {"client": p.name, "label": d["niches"].get(p.name, {}).get("label", p.name), "videos": 0, "approved": 0, "review": 0, "working": 0}
    for v in vids:
        c = by_client.setdefault(v["client"], {"client": v["client"], "label": d["niches"].get(v["client"], {}).get("label", v["client"]),
                                               "videos": 0, "approved": 0, "review": 0, "working": 0})
        c["videos"] += 1
        c["approved"] += v["stage"] == "approved"
        c["review"] += v["stage"] == "review"
        c["working"] += v["stage"] not in ("approved", "review", "dropped")
    return {"t": time.time(), "videos": vids, "attention": attention, "next": nextup, "done": done[:30],
            "clients": list(by_client.values()), "queue": q, "jobs": s["jobs"], "gpu": s["gpu"], "ollama": s["ollama"],
            "cpu": s["cpu"], "ram_used": s["ram_used"], "ram_total": s["ram_total"], "adobe": s["adobe"],
            "gpu_others": s["gpu_others"], "coordinator": coordinator(),
            "lessons": len(d["lessons"]), "library": d["library"]}


SETTINGS = ROOT / ".pipeline" / "settings.json"


def settings():
    """App settings kept in the work folder. coordinator: show whether an AI coordinator (Claude Code) is working here;
    off by default (it reads Claude's session files and the process list), on for installs from before the split."""
    import paths
    return {"coordinator": paths.legacy(), **(D.load(SETTINGS) if SETTINGS.exists() else {})}


@app.get("/api/health")
def api_health():
    """First-run check (Home setup and Settings): what this PC has, in plain words, with what to do when it's missing.
    level: ok | warn (works, slower or without extras) | bad (renders can't run)."""
    import glob, importlib.util, shutil, urllib.request, pipeline as P
    out = []

    def row(key, label, level, text, fix=""):
        out.append({"key": key, "label": label, "level": level, "text": text, "fix": fix})
    ff = shutil.which(P.FFMPEG) or (Path(P.FFMPEG).exists() and P.FFMPEG)
    row("ffmpeg", "Video tools (ffmpeg)", "ok" if ff else "bad", "found" if ff else "missing: nothing can render",
        "" if ff else "Run setup.ps1 again, or install ffmpeg (winget install Gyan.FFmpeg) and restart AexoEdits.")
    g = D.gpu()
    row("gpu", "Graphics card", "ok" if g else "warn", f"{g['name']}: fast renders and transcripts" if g else
        "no NVIDIA card: renders and transcripts run on the CPU (slower, same result)")
    has_w = importlib.util.find_spec("faster_whisper") is not None
    cache = Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface") / "hub"
    model = bool(glob.glob(str(cache / "models--*large-v3-turbo*")))
    row("whisper", "Speech to text", "ok" if has_w and model else "warn" if has_w else "bad",
        "ready" if has_w and model else "downloads its model (about 1.6 GB) on the first video" if has_w else "not installed: videos can't be transcribed",
        "" if has_w else "Run setup.ps1 again.")
    try:
        with urllib.request.urlopen(P.OLLAMA.replace("/generate", "/tags"), timeout=2) as r:
            names = {m["name"] for m in json.load(r).get("models", [])}
        miss = [m for m in (P.VLM, P.TEXT_MODEL) if m not in names]
        row("ollama", "Local AI (titles, frame notes)", "warn" if miss else "ok",
            "ready" if not miss else f"missing {', '.join(miss)}: basic mode (no AI titles or frame notes)",
            f"In a terminal: ollama pull {' && ollama pull '.join(miss)}" if miss else "")
    except (OSError, ValueError):
        row("ollama", "Local AI (titles, frame notes)", "warn", "not running: basic mode (no AI titles or frame notes)",
            "Optional. Install Ollama from ollama.com, then start it.")
    free = shutil.disk_usage(ROOT).free / 1e9
    row("disk", "Space in the work folder", "ok" if free > 20 else "warn" if free > 5 else "bad", f"{free:.0f} GB free in {ROOT}",
        "" if free > 20 else "Free some space, or pick a work folder on a bigger drive in Settings > Paths.")
    return {"rows": out, "ready": all(r["level"] != "bad" for r in out)}


@app.get("/api/settings")
def api_settings():
    return settings()


@app.post("/api/settings")
async def api_settings_set(request: Request):
    import pipeline as P
    b = await request.json()
    cur = settings()
    if isinstance(b.get("coordinator"), bool):
        cur["coordinator"] = b["coordinator"]
    SETTINGS.parent.mkdir(exist_ok=True)
    P.write_json(SETTINGS, cur)
    return cur


def coordinator():
    """Is Claude (the coordinator) working on this project? From Claude Code's own session files: no API, no cost."""
    if not settings()["coordinator"]:
        return {"state": "off", "last": 0, "app_running": False}
    import psutil
    proj = CLAUDE / re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))
    files = sorted(proj.glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if proj.is_dir() else []
    last = files[-1].stat().st_mtime if files else 0
    running = any((p.info["name"] or "").lower() in ("claude.exe", "claude") for p in psutil.process_iter(["name"]))
    age = time.time() - last if last else None
    state = "offline" if not running else "active" if age is not None and age < 120 else "idle"
    return {"state": state, "last": last, "app_running": running}


# ---------------------------------------------------------------- routes

@app.get("/api/overview")
def api_overview():
    return overview()


@app.get("/api/video/{client}/{vid}")
def api_video(client: str, vid: str):
    v = next((x for x in data()["videos"] if x["client"] == client and x["vid"] == vid), None)
    if not v:
        return JSONResponse({"error": "unknown video"}, 404)
    return {**v, "recommend": D.recommend(v, D.catalog(), PR.get(client).get("free_only", True))}


@app.post("/api/clear")
async def api_clear(request: Request):
    """Recycle the render videos of a DROPPED edit (user rule: dropped = not used or worked on any more). Plans, notes
    and metrics stay, so the history still reads. Files go to the Recycle Bin, never deleted outright."""
    import pipeline as P
    b = await request.json()
    row = next((v for v in overview()["videos"] if v["client"] == b.get("client") and v["vid"] == b.get("vid")), None)
    if not row:
        return JSONResponse({"error": "unknown video"}, 404)
    if row["stage"] != "dropped":
        return JSONResponse({"error": "only a dropped edit can be cleared: drop it first"}, 409)
    vid = row["vid"]
    files = sorted((ROOT / row["client"] / "renders" / vid).glob("*.mp4"))
    size = sum(p.stat().st_size for p in files)
    for p in files:
        P.trash(p)
    return {"result": f"moved {len(files)} render video(s), {size / 1e6:.0f} MB, to the Recycle Bin; plans and notes kept", "files": len(files)}


@app.get("/api/system")
def api_system():
    return D.system()


@app.get("/api/library")
def api_library():
    return {"summary": data()["library"], "rows": D.catalog()}


@app.get("/api/lessons")
def api_lessons():
    return data()["lessons"]


@app.get("/api/coordinator")
def api_coordinator():
    return coordinator()


@app.get("/api/phone")
def api_phone():
    """Phone setup status (for the System page): alerts topic, private address, owner."""
    c = phone_cfg()
    return {"configured": bool(c.get("topic")), "topic": c.get("topic"), "url": c.get("url"), "user": c.get("user")}


# ---------------------------------------------------------------- assets: fonts, import, approved downloads

LIBDIR = ROOT / "Assets"
LICENSES = LIBDIR / "licenses.json"
DOWNLOADS = ROOT / ".pipeline" / "downloads.json"
ASSET_EXT = {".wav", ".mp3", ".aif", ".aiff", ".flac", ".ogg", ".m4a", ".mp4", ".mov", ".m4v", ".webm", ".png", ".jpg", ".jpeg",
             ".cube", ".ttf", ".otf", ".zip"}
LICENSE_MODES = {"client": ("free, no attribution (per you)", True), "personal": ("personal use only", False),
                 "unknown": ("unknown origin", False)}
# from CLAUDE.md: OFL/Apache are client-safe; Envato needs a per-project registration; Space Age is personal-use only
FONT_LICENSE = __import__("pipeline").FONT_LICENSE  # one list for the Library, the editor and render
_dl = {}
_dl_lock = threading.Lock()


def record_license(rel, mode, source=""):
    recs = D.load(LICENSES) if LICENSES.exists() else {}
    name, ok = LICENSE_MODES.get(mode, LICENSE_MODES["unknown"])
    recs[rel] = {"license": name + (f" ({source})" if source else ""), "ok": ok, "source": source, "ts": time.time()}
    write_json(LICENSES, recs)


def recatalog():
    import subprocess
    subprocess.Popen([str(D.PY), "-I", str(D.APP / "tools" / "catalog.py")], cwd=ROOT, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def asset_dest(kind, category, name):
    name = re.sub(r"[^\w .()\-]", "_", Path(name).name)[:120]
    category = re.sub(r"[^\w\-]", "-", category.lower())[:40] or "misc"
    if Path(name).suffix.lower() in (".ttf", ".otf"):
        d = ROOT / "Assets" / "fonts" / "imports"
    else:
        d = LIBDIR / {"music": "music", "sfx": "sfx", "vfx": "vfx", "luts": "luts"}.get(kind, "sfx") / "imports" / category
    d.mkdir(parents=True, exist_ok=True)
    dest, i = d / name, 1
    while dest.exists():
        dest, i = d / f"{Path(name).stem} ({i}){Path(name).suffix}", i + 1
    return dest


@app.get("/api/fonts")
def api_fonts():
    out = []
    for fam in sorted(p for p in (ROOT / "Assets" / "fonts").iterdir() if p.is_dir() and p.name != "_zips"):
        files = sorted(f for f in fam.rglob("*") if f.suffix.lower() in (".ttf", ".otf"))
        if not files:
            continue
        lic, ok = next(((n, o) for pat, n, o in FONT_LICENSE if re.search(pat, fam.name, re.I)), ("unknown: check before client use", False))
        out.append({"family": fam.name.replace("_", " "), "license": lic, "ok": ok,
                    "files": [{"name": f.stem, "url": "/f/" + f.relative_to(ROOT).as_posix(),
                               "path": f.relative_to(LIBDIR).as_posix()} for f in files[:12]]})  # path: what a plan names
    return out


@app.post("/api/assets/import")
async def api_assets_import(request: Request, kind: str = "sfx", category: str = "misc", license: str = "unknown", name: str = ""):
    """Bring in your own assets (from the PC or the phone), sorted into the library with the licence you choose."""
    if Path(name).suffix.lower() not in ASSET_EXT or license not in LICENSE_MODES:
        return JSONResponse({"error": "that file type isn't an asset (audio, video, image, font, LUT or zip)"}, 400)
    dest = asset_dest(kind, category, name)
    tmp = dest.with_name(dest.name + ".part")
    try:
        await receive(request, tmp, 4 * 1024 ** 3)
    except ValueError as ex:
        return JSONResponse({"error": str(ex)}, 413 if "GB" in str(ex) else 400)
    tmp.replace(dest)
    rel = dest.relative_to(LIBDIR).as_posix() if dest.is_relative_to(LIBDIR) else dest.relative_to(ROOT).as_posix()
    record_license(rel, license, "imported by you")
    recatalog()
    return {"result": f"added {dest.name}", "path": dest.relative_to(ROOT).as_posix()}


def guess_license(host):
    host = host.lower()
    if host.endswith("pixabay.com"):
        return "client", "Pixabay: free, no attribution"
    if host.endswith("mixkit.co"):
        return "client", "Mixkit: free, no attribution (sound effects; check music licences)"
    if host.endswith("freesound.org"):
        return "unknown", "Freesound: only CC0 sounds are client-safe; check the page"
    if "sonniss" in host:
        return "client", "Sonniss GDC bundle: free, no attribution"
    return "unknown", "unknown site: check the licence before client use"


def safe_url(url):
    import socket
    from urllib.parse import urlparse
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return None
    try:  # never let a link point the engine at this PC or the private network
        if any(private_ip(info[4][0]) for info in socket.getaddrinfo(u.hostname, None)):
            return None
    except (OSError, ValueError):
        return None
    return u


def private_ip(addr):
    import ipaddress
    ip = ipaddress.ip_address(addr.split("%")[0])
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip in ipaddress.ip_network("100.64.0.0/10")


def fetch(req, timeout):
    """urlopen that checks every redirect hop with safe_url (a public link can't bounce us onto this PC or the LAN)."""
    import http.client, socket, urllib.error, urllib.request

    class Checked(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, rq, fp, code, msg, headers, newurl):
            if not safe_url(newurl):
                raise urllib.error.URLError("the link redirects to a private address")
            return super().redirect_request(rq, fp, code, msg, headers, newurl)

    # The name is looked up again when connecting, so a site could switch its DNS to a private address after safe_url
    # passed it. Check the address actually connected to instead.
    # shortcut: a system HTTP proxy on the LAN is refused too; allow it if someone needs one.
    def checked_connection(*a, **kw):
        sock = socket.create_connection(*a, **kw)
        if private_ip(sock.getpeername()[0]):  # before TLS or the request: nothing is sent to that address
            sock.close()
            raise OSError("the link points at a private address")
        return sock

    def pinned(base):
        class Conn(base):
            def __init__(self, *a, **kw):
                super().__init__(*a, **kw)
                self._create_connection = checked_connection
        return Conn

    class Pin:
        def do_open(self, http_class, rq, **kw):
            return super().do_open(pinned(http_class), rq, **kw)

    class Http(Pin, urllib.request.HTTPHandler): pass

    class Https(Pin, urllib.request.HTTPSHandler): pass
    return urllib.request.build_opener(Checked, Http, Https).open(req, timeout=timeout)


@app.post("/api/assets/inspect")
async def api_assets_inspect(request: Request):
    """Before anything downloads: size, type, file name, site and a licence guess (user rule: approve first, data plan)."""
    import urllib.request
    from urllib.parse import unquote as uq
    url = str((await request.json()).get("url", "")).strip()
    u = safe_url(url)
    if not u:
        return JSONResponse({"error": "use a public http(s) link"}, 400)
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0 AexoEdits"})
    try:
        r = fetch(req, 15)
    except OSError:
        r = fetch(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 AexoEdits", "Range": "bytes=0-0"}), 15)
    ctype = (r.headers.get("Content-Type") or "").split(";")[0]
    size = int(r.headers.get("Content-Length") or 0)
    if r.headers.get("Content-Range"):
        size = int(r.headers["Content-Range"].split("/")[-1] or 0)
    cd = r.headers.get("Content-Disposition") or ""
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', cd)
    name = uq(m.group(1)) if m else uq(Path(r.url.split("?")[0]).name) or "download"
    mode, note = guess_license(u.hostname)
    ok_type = Path(name).suffix.lower() in ASSET_EXT and not ctype.startswith("text/html")
    return {"url": r.url, "name": name, "size": size, "type": ctype, "host": u.hostname, "license": mode, "license_note": note,
            "allowed": ok_type, "why": "" if ok_type else "that link is a web page or not an asset file: open the site and copy the direct file link"}


def month_bytes():
    items = D.load(DOWNLOADS, []) if DOWNLOADS.exists() else []
    m = time.strftime("%Y-%m")
    return sum(i.get("done", 0) for i in items if time.strftime("%Y-%m", time.localtime(i.get("started", 0))) == m)


def run_download(item):
    import urllib.request
    try:
        r = fetch(urllib.request.Request(item["url"], headers={"User-Agent": "Mozilla/5.0 AexoEdits"}), 30)
        dest = asset_dest(item["kind"], item["category"], item["name"])
        tmp = dest.with_name(dest.name + ".part")
        t0, done = time.time(), 0
        with open(tmp, "wb") as f:
            while chunk := r.read(1 << 16):
                f.write(chunk)
                done += len(chunk)
                el = max(0.001, time.time() - t0)
                item.update(done=done, speed=done / el, eta=(item["size"] - done) / (done / el) if item["size"] else None)
                if done > 4 * 1024 ** 3:
                    raise OSError("larger than 4 GB")
        tmp.replace(dest)
        rel = dest.relative_to(LIBDIR).as_posix() if dest.is_relative_to(LIBDIR) else dest.relative_to(ROOT).as_posix()
        record_license(rel, item["license"], item["host"])
        item.update(status="done", dest=dest.relative_to(ROOT).as_posix(), ended=time.time(), eta=0)
        recatalog()
    except OSError as e:
        item.update(status="failed", error=str(e)[:200], ended=time.time())
    finally:
        with _dl_lock:
            items = D.load(DOWNLOADS, []) if DOWNLOADS.exists() else []
            items = [i for i in items if i["id"] != item["id"]] + [{k: v for k, v in item.items()}]
            write_json(DOWNLOADS, items[-200:])


@app.post("/api/assets/download")
async def api_assets_download(request: Request):
    """Download one approved asset (the user clicked Download after seeing size, site and licence)."""
    b = await request.json()
    url, name = str(b.get("url", "")), str(b.get("name", ""))
    u = safe_url(url)
    if not u or Path(name).suffix.lower() not in ASSET_EXT or b.get("license") not in LICENSE_MODES:
        return JSONResponse({"error": "inspect the link first"}, 400)
    item = {"id": f"{time.time():.3f}", "url": url, "name": name, "host": u.hostname, "size": int(b.get("size") or 0),
            "kind": str(b.get("kind", "sfx")), "category": str(b.get("category", "downloads")), "license": b["license"],
            "status": "downloading", "done": 0, "speed": 0, "eta": None, "started": time.time()}
    _dl[item["id"]] = item
    threading.Thread(target=run_download, args=(item,), daemon=True).start()
    return {"result": "downloading", "id": item["id"]}


@app.get("/api/assets/downloads")
def api_assets_downloads():
    saved = D.load(DOWNLOADS, []) if DOWNLOADS.exists() else []
    live = {i["id"]: i for i in saved} | {k: v for k, v in _dl.items()}
    return {"items": sorted(live.values(), key=lambda i: -i["started"])[:30], "month_mb": round(month_bytes() / 1e6, 1)}


# ---------------------------------------------------------------- long videos -> moment shorts (phase 5)

LONG_EXT = {".mp4", ".mov", ".m4v", ".mkv"}
MAX_LONG = 8 * 1024 ** 3


async def receive(request, tmp, limit=None):
    """Stream an upload into tmp. ValueError (tmp removed) when it's too big, empty or the connection drops."""
    from starlette.requests import ClientDisconnect
    limit, size = limit or MAX_LONG, 0
    try:
        with open(tmp, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise ValueError(f"larger than {limit // 2**30} GB")
                f.write(chunk)
        if not size:
            raise ValueError("the upload was empty (interrupted?)")
    except ClientDisconnect:
        tmp.unlink(missing_ok=True)
        raise ValueError("the upload was interrupted: try again")
    except (ValueError, OSError):
        tmp.unlink(missing_ok=True)
        raise
    return size


def client_ok(client):
    return bool(D.SAFE.match(client)) and (ROOT / client / "edits").is_dir()


def long_ok(rel):
    """A video inside the project, outside app state/git/envs: what the moment finder may read."""
    p = D.inside_root(rel)
    if not p or not p.is_file() or p.suffix.lower() not in LONG_EXT:
        return None
    if any(part.startswith(".") or part in ("venv", "node_modules", "app", "tools") for part in p.relative_to(ROOT).parts):
        return None
    return p


@app.post("/api/clip/upload")
async def api_clip_upload(request: Request, client: str = "", name: str = ""):
    """A long video from the PC or the phone lands in <client>/long/ (never overwriting), then the moment finder runs
    in the queue: transcribe, rate, plan up to 7 shorts, queue their cuts. Streamed to disk, 8 GB at most."""
    name = Path(name).name
    if not client_ok(client):
        return JSONResponse({"error": "unknown client"}, 404)
    if not D.SAFE.match(name) or Path(name).suffix.lower() not in LONG_EXT:
        return JSONResponse({"error": "pick a video (mp4, mov, m4v, mkv) with a plain file name"}, 400)
    d = ROOT / client / "long"
    d.mkdir(exist_ok=True)
    dest, i = d / name, 1
    while dest.exists():
        dest, i = d / f"{Path(name).stem} ({i}){Path(name).suffix}", i + 1
    tmp = dest.with_name(dest.name + ".part")
    try:
        await receive(request, tmp)
    except ValueError as ex:
        if not any(d.iterdir()):  # nothing kept: no empty folder left behind either
            d.rmdir()
        return JSONResponse({"error": str(ex)}, 413 if "GB" in str(ex) else 400)
    tmp.replace(dest)
    rel = dest.relative_to(ROOT).as_posix()
    D.spawn_queue("clip", rel, client)
    return {"result": f"added {dest.name}; finding its moments in the queue", "path": rel}


FOOTAGE_EXT = LONG_EXT | {".jpg", ".jpeg", ".png", ".heic"}


@app.post("/api/footage/upload")
async def api_footage_upload(request: Request, client: str = "", folder: str = "", name: str = ""):
    """One clip or photo of a dropped footage folder -> <profile>/footage/<folder>/<name> (never overwriting; same
    guards as the long-video upload). /api/footage/prep then plans one short from the whole folder."""
    name = Path(name).name
    if not client_ok(client):
        return JSONResponse({"error": "unknown profile"}, 404)
    if not D.SAFE.match(folder) or not D.SAFE.match(name) or Path(name).suffix.lower() not in FOOTAGE_EXT:
        return JSONResponse({"error": "clips (mp4, mov, m4v, mkv) or photos (jpg, png, heic) with plain names only"}, 400)
    d = ROOT / client / "footage" / folder
    d.mkdir(parents=True, exist_ok=True)
    dest = d / name
    if dest.exists():
        return {"result": f"{name} is already there", "path": dest.relative_to(ROOT).as_posix()}
    tmp = dest.with_name(dest.name + ".part")
    try:
        await receive(request, tmp)
    except ValueError as ex:
        for x in (d, d.parent):  # nothing kept: no empty folders left behind either
            if x.is_dir() and not any(x.iterdir()):
                x.rmdir()
        return JSONResponse({"error": str(ex)}, 413 if "GB" in str(ex) else 400)
    tmp.replace(dest)
    if dest.suffix.lower() == ".heic":  # many ffmpeg builds can't read HEIC in a render: convert now, or say so plainly
        import pipeline as P
        jpg = dest.with_suffix(".jpg")
        r = subprocess.run([P.FFMPEG, "-v", "error", "-y", "-i", str(dest), "-frames:v", "1", "-q:v", "2", str(jpg)],
                           capture_output=True, creationflags=D.NOWIN, timeout=120)
        dest.unlink(missing_ok=True)
        if r.returncode or not jpg.exists():
            jpg.unlink(missing_ok=True)
            return JSONResponse({"error": f"{name}: this HEIC photo can't be read here. Save it as JPG first (on the iPhone: "
                                          "Settings > Camera > Formats > Most Compatible)"}, 400)
        dest, name = jpg, jpg.name
    return {"result": f"added {name}", "path": dest.relative_to(ROOT).as_posix()}


@app.post("/api/footage/prep")
async def api_footage_prep(request: Request):
    """Plan one short from an uploaded footage folder: transcripts, concept map, the planner, then its cut render."""
    b = await request.json()
    client, folder = str(b.get("client", "")), str(b.get("folder", ""))
    if not client_ok(client):
        return JSONResponse({"error": "unknown profile"}, 404)
    d = ROOT / client / "footage" / folder
    if not D.SAFE.match(folder) or not d.is_dir() or not any(x.suffix.lower() in LONG_EXT for x in d.iterdir()):
        return JSONResponse({"error": "no clips in that footage folder"}, 404)
    D.spawn_queue("prep", d.relative_to(ROOT).as_posix(), client)
    return {"result": f"{folder}: transcribing and planning in the queue; the cut shows up for review"}


@app.post("/api/clip")
async def api_clip(request: Request):
    """Find the moments of a long video that is already in the project."""
    b = await request.json()
    client, rel = str(b.get("client", "")), str(b.get("path", ""))
    if not client_ok(client):
        return JSONResponse({"error": "unknown client"}, 404)
    if not long_ok(rel):
        return JSONResponse({"error": "not a video inside the project"}, 404)
    D.spawn_queue("clip", rel, client)
    return {"result": "finding its moments in the queue"}


@app.get("/api/clips")
def api_clips(client: str = ""):
    """Every long video clipped for a client: how many moments, their scores and edits (from clips/*/moments.json)."""
    if not client_ok(client):
        return JSONResponse({"error": "unknown client"}, 404)
    out = []
    for f in sorted((ROOT / client / "clips").glob("*/moments.json")):
        m = D.load(f)
        out.append({"video": m.get("video"), "sec": m.get("sec"), "rated": m.get("rated"), "cap": m.get("cap"), "ts": m.get("ts"),
                    "moments": [{"vid": c.get("vid"), "start": c["start"], "end": c["end"], "score": c["score"], "reasons": c["reasons"][:4]}
                                for c in m.get("chosen", [])]})
    return sorted(out, key=lambda x: -(x["ts"] or 0))


# ---------------------------------------------------------------- the editor (phase 7)

MAX_PLAN = 1_000_000   # bytes: a saved plan is text; anything larger is not a plan
PLAN_KEYS = {"title", "footage", "plan", "max_sec", "free_only", "titles", "caption_fixes", "youtube", "music", "ambience",
             "segments", "captions", "caption_style", "bleep", "sfx", "overlays", "beat_sync", "editor", "moment", "content_type"}
SEG_KEYS = {"type", "clip", "photo", "in", "out", "dur", "zoom", "x", "y", "cover", "vol", "vol_keys", "sfx", "transition",
            "fade_out", "captions", "lead", "tail", "ambience"}
_edit_lock = threading.Lock()


def edit_dir(client, vid):
    if not (client_ok(client) and D.SAFE.match(vid)):
        return None
    d = ROOT / client / "edits" / vid
    return d if (d / "edit.json").is_file() else None


def edit_ctx(d):
    e = D.load(d / "edit.json")
    return {"transcripts": D.load(d / "transcripts.json"), "free_only": e.get("free_only", False)}


def clean_plan(new, old):
    """What the app may save: known keys only, the footage never changes (it decides which files render may read)."""
    if not isinstance(new, dict) or not isinstance(new.get("segments"), list) or not new["segments"]:
        raise ValueError("a plan needs segments")
    p = {k: v for k, v in new.items() if k in PLAN_KEYS}
    p["footage"] = old.get("footage")
    p["free_only"] = old.get("free_only", p.get("free_only", False)) or p.get("free_only", False)  # never loosened here
    p["segments"] = [{k: v for k, v in s.items() if k in SEG_KEYS} for s in new["segments"] if isinstance(s, dict)]
    return p


def save_plan(client, vid, d, plan, why):
    """Check like render does, keep the old plan in history (undo), log the change for learning, reopen a locked cut
    when the picture edit changed (a "recut" note, the app's own rule)."""
    import editops as E
    import pipeline as P
    try:  # user rule: an approved video is locked (dropped ones too) until a newer note reopens it
        P.locked(d)
    except SystemExit as ex:
        return 409, {"error": str(ex)}
    old = D.load(d / "edit.json")
    plan = clean_plan(plan, old)
    problem = E.check(plan, edit_ctx(d), d)
    if problem:
        return 400, {"error": problem.replace("edit.json problems:", "").strip()}
    hist = d / "history"
    hist.mkdir(exist_ok=True)
    stamp = f"{time.time():.3f}"
    write_json((hist / f"{stamp}.json"), old)
    for f in sorted(hist.glob("*.json"))[:-50]:  # the last 50 steps of undo
        f.unlink()
    write_json((d / "edit.json"), plan)
    cut_changed = any(json.dumps([{k: s.get(k) for k in P.CUT_KEYS} for s in x.get("segments", [])]) !=
                      json.dumps([{k: s.get(k) for k in P.CUT_KEYS} for s in plan["segments"]]) for x in (old,))
    reopened = False
    if cut_changed and (d / "cut.json").exists():
        D.add_note({"client": client, "vid": vid, "text": "recut: the picture edit was changed in the editor"})
        reopened = True
    with open(d / "handedits.jsonl", "a", encoding="utf-8") as f:  # exactly what the user changed: `learn` reads it
        f.write(json.dumps({"ts": time.time(), "why": why[:500], "cut_changed": cut_changed, "changes": E.diff(old, plan)},
                           ensure_ascii=False) + "\n")
    _cache["data"] = None
    return 200, {"result": "saved", "plan": plan, "cut_reopened": reopened, "undo": len(list(hist.glob("*.json")))}


@app.get("/api/edit/{client}/{vid}")
def api_edit_get(client: str, vid: str):
    """Everything the editor screen needs: the plan, the timeline, the spoken words on the render clock, the lock."""
    import editops as E
    d = edit_dir(client, vid)
    if not d:
        return JSONResponse({"error": "unknown video"}, 404)
    e, tr = D.load(d / "edit.json"), D.load(d / "transcripts.json")
    tl = E.timeline(e)
    # every clip's words on its own clock: the preview places captions even while edits are unsaved
    clipwords = {c: [w for seg in t.get("segments", []) for w in seg.get("words", [])] for c, t in tr.items()}
    clips = {c: {"sec": t.get("sec"), "url": f"/api/proxy?path={(e.get('footage', '') + '/' + c)}"} for c, t in tr.items()}
    used = [long_ok(f"{e.get('footage', '')}/{c}") for c in dict.fromkeys(x.get("clip") for x in e["segments"] if x.get("clip"))]
    threading.Thread(target=prefetch_proxies, args=([p for p in used if p],), daemon=True).start()
    rdir = ROOT / client / "renders" / vid
    vers = sorted((int(re.sub(r"\D", "", p.name.split(".")[0]) or 0) for p in rdir.glob("v*.mp4")), reverse=True)
    return {"plan": e, "timeline": [{"start": round(a, 3), "end": round(b, 3), "i": i} for a, b, i in tl],
            "total": round(E.total(e), 3), "clipwords": clipwords, "clips": clips, "cut_locked": (d / "cut.json").exists(),
            "undo": len(list((d / "history").glob("*.json"))) if (d / "history").is_dir() else 0,
            "footage": e.get("footage"), "latest": f"/f/{client}/renders/{vid}/v{vers[0]}.mp4" if vers else None,
            "styles": list(__import__("pipeline").CAPTION_STYLES), "positions": list(__import__("pipeline").OVERLAY_POS),
            "transitions": sorted(__import__("pipeline").TRANSITIONS), "logo": PR.get(client)["logo"]}


@app.post("/api/edit/{client}/{vid}/save")
async def api_edit_save(client: str, vid: str, request: Request):
    d = edit_dir(client, vid)
    if not d:
        return JSONResponse({"error": "unknown video"}, 404)
    raw = await request.body()
    if len(raw) > MAX_PLAN:
        return JSONResponse({"error": "plan too large"}, 413)
    try:
        b = json.loads(raw)
    except ValueError:
        return JSONResponse({"error": "not JSON"}, 400)
    with _edit_lock:
        try:
            code, out = save_plan(client, vid, d, b.get("plan"), str(b.get("why", "edited in the editor")))
        except ValueError as ex:
            return JSONResponse({"error": str(ex)}, 400)
    return JSONResponse(out, code)


@app.post("/api/edit/{client}/{vid}/ops")
async def api_edit_ops(client: str, vid: str, request: Request):
    """Buttons in the editor send ops (the same ones the instruction box produces)."""
    import editops as E
    d = edit_dir(client, vid)
    if not d:
        return JSONResponse({"error": "unknown video"}, 404)
    b = await request.json()
    with _edit_lock:
        try:
            p, done, _ = E.apply(D.load(d / "edit.json"), b.get("ops"), edit_ctx(d))
            code, out = save_plan(client, vid, d, p, "; ".join(done))
        except (E.OpError, ValueError) as ex:
            return JSONResponse({"error": str(ex)}, 400)
    return JSONResponse({**out, "done": done} if code == 200 else out, code)


@app.post("/api/edit/{client}/{vid}/instruct")
async def api_edit_instruct(client: str, vid: str, request: Request):
    """Plain words -> the local model proposes ops -> checked and applied like buttons. Nothing is saved when any
    proposed change fails its checks; the answer says what was done and what isn't possible."""
    import editops as E
    d = edit_dir(client, vid)
    if not d:
        return JSONResponse({"error": "unknown video"}, 404)
    text = str((await request.json()).get("text", ""))
    loop = __import__("asyncio").get_running_loop()
    try:
        ops, unsupported = await loop.run_in_executor(None, lambda: E.instruct(text, D.load(d / "edit.json"), PR.guide_for(client, text)))
    except E.OpError as ex:
        return JSONResponse({"error": str(ex)}, 400)
    except OSError as ex:
        return JSONResponse({"error": f"the local model isn't reachable ({ex}). Is Ollama running?"}, 502)
    if not ops:
        return {"result": "nothing I can do with that", "done": [], "unsupported": unsupported, "ops": []}
    with _edit_lock:
        try:
            p, done, _ = await loop.run_in_executor(None, lambda: E.apply(D.load(d / "edit.json"), ops, edit_ctx(d)))
            code, out = save_plan(client, vid, d, p, f"instruction: {text}")
        except (E.OpError, ValueError) as ex:
            return JSONResponse({"error": str(ex), "ops": ops, "unsupported": unsupported}, 400)
    return JSONResponse({**out, "done": done, "ops": ops, "unsupported": unsupported} if code == 200 else out, code)


@app.post("/api/edit/{client}/{vid}/undo")
def api_edit_undo(client: str, vid: str):
    d = edit_dir(client, vid)
    if not d or not (d / "history").is_dir():
        return JSONResponse({"error": "nothing to undo"}, 404)
    import pipeline as P
    try:  # same rule as a save: an approved or dropped video stays as it is until a note reopens it
        P.locked(d)
    except SystemExit as ex:
        return JSONResponse({"error": str(ex)}, 409)
    with _edit_lock:
        steps = sorted((d / "history").glob("*.json"))
        if not steps:
            return JSONResponse({"error": "nothing to undo"}, 404)
        old, back = D.load(d / "edit.json"), json.loads(steps[-1].read_text(encoding="utf-8"))
        (d / "edit.json").write_text(steps[-1].read_text(encoding="utf-8"), encoding="utf-8")
        steps[-1].unlink()
    cut = lambda x: json.dumps([{k: s.get(k) for k in P.CUT_KEYS} for s in x.get("segments", [])])
    if cut(old) != cut(back) and (d / "cut.json").exists():
        D.add_note({"client": client, "vid": vid, "text": "recut: the picture edit was changed in the editor (undo)"})
    _cache["data"] = None
    return {"result": "undone", "plan": D.load(d / "edit.json"), "undo": len(steps) - 1}


@app.post("/api/edit/{client}/{vid}/render")
def api_edit_render(client: str, vid: str):
    d = edit_dir(client, vid)
    if not d:
        return JSONResponse({"error": "unknown video"}, 404)
    D.spawn_queue("render", f"{client}/edits/{vid}")
    return {"result": "rendering in the queue"}


@app.post("/api/edit/upload")
async def api_edit_upload(request: Request, client: str = "", name: str = ""):
    """A video into the editor (PC or phone): <client>/uploads/<name>, then transcribed into a new editor project and its
    cut rendered, all in the queue. Same guards as the long-video upload."""
    name = Path(name).name
    if not client_ok(client):
        return JSONResponse({"error": "unknown client"}, 404)
    if not D.SAFE.match(name) or Path(name).suffix.lower() not in LONG_EXT:
        return JSONResponse({"error": "pick a video (mp4, mov, m4v, mkv) with a plain file name"}, 400)
    d = ROOT / client / "uploads"
    d.mkdir(exist_ok=True)
    dest, i = d / name, 1
    while dest.exists():
        dest, i = d / f"{Path(name).stem} ({i}){Path(name).suffix}", i + 1
    tmp = dest.with_name(dest.name + ".part")
    try:
        await receive(request, tmp)
    except ValueError as ex:
        if not any(d.iterdir()):
            d.rmdir()
        return JSONResponse({"error": str(ex)}, 413 if "GB" in str(ex) else 400)
    tmp.replace(dest)
    rel = dest.relative_to(ROOT).as_posix()
    D.spawn_queue("ingest", rel, client)
    return {"result": f"added {dest.name}; it opens in the editor once it's transcribed", "path": rel}


@app.get("/api/assets/search")
def api_assets_search(q: str = "", kind: str = "sfx", client: str = ""):
    import editops as E
    if kind not in ("sfx", "music") or len(q) > 200:
        return JSONResponse({"error": "bad request"}, 400)
    free = PR.get(client)["free_only"] if D.SAFE.match(client or "-") else True  # unknown: client-safe only
    return E.search(q, kind, free)


@app.post("/api/edit/{client}/{vid}/saveas")
async def api_edit_saveas(client: str, vid: str, request: Request):
    """Save as: the plan (as it is in the editor) becomes a new project under another name, for this or another client.
    Same footage and transcript; no renders, notes, approval or cut lock: a fresh project to keep editing."""
    import pipeline as P
    d = edit_dir(client, vid)
    if not d:
        return JSONResponse({"error": "unknown video"}, 404)
    b = await request.json()
    to_client = str(b.get("client") or client)
    name = P.slug(str(b.get("name", "")))[:60]
    if not client_ok(to_client):
        return JSONResponse({"error": "unknown client"}, 404)
    if not name or not D.SAFE.match(name):
        return JSONResponse({"error": "give the copy a name (letters, numbers, dashes)"}, 400)
    nd = ROOT / to_client / "edits" / name
    if nd.exists():
        return JSONResponse({"error": f"{to_client}/edits/{name} already exists: pick another name"}, 409)
    try:
        plan = clean_plan(b.get("plan") or D.load(d / "edit.json"), D.load(d / "edit.json"))
    except ValueError as ex:
        return JSONResponse({"error": str(ex)}, 400)
    import editops as E
    problem = E.check(plan, edit_ctx(d), d)
    if problem:
        return JSONResponse({"error": problem.replace("edit.json problems:", "").strip()}, 400)
    nd.mkdir(parents=True)
    plan["title"] = str(b.get("title") or name.replace("-", " "))[:100]
    plan.pop("moment", None)
    for f in ("transcripts.json", "clips.md", "map.json", "excluded.json"):
        if (d / f).exists():
            (nd / f).write_bytes((d / f).read_bytes())
    write_json((nd / "edit.json"), plan)
    _cache["data"] = None
    return {"result": f"saved as {to_client}/edits/{name}", "client": to_client, "vid": name,
            "path": f"{to_client}/edits/{name}/edit.json"}


@app.post("/api/paths")
async def api_paths_set(request: Request):
    """Settings -> Paths -> Change folder: remember another work folder (used from the next start). Nothing is moved."""
    import paths
    raw = str((await request.json()).get("work", "")).strip().strip('"')
    p = Path(raw).expanduser()
    if not raw or not p.is_absolute():
        return JSONResponse({"error": "give a full folder path, like D:\\AexoEdits"}, 400)
    p = p.resolve()
    if p != D.APP and p.is_relative_to(D.APP):
        return JSONResponse({"error": "pick a folder outside the app's own folder"}, 400)
    try:
        p.mkdir(parents=True, exist_ok=True)
        probe = p / ".aexo-write-test"
        probe.write_text("ok")
        probe.unlink()
    except OSError as ex:
        return JSONResponse({"error": f"can't write there ({ex.strerror or ex})"}, 400)
    paths.set_work_dir(p)
    return {"result": f"work folder set to {p}. Restart AexoEdits to use it (your current work stays in {ROOT}).", "work": str(p)}


@app.get("/api/paths")
def api_paths():
    """Where everything lives (Settings page): project-relative, with Open buttons in the app."""
    import os
    rows = [("Work folder", "."), ("Assets (music, sfx, vfx, fonts…)", "Assets"), ("Asset catalog", "Assets/catalog.csv"),
            ("Queue", ".pipeline/queue.json"),
            ("Preview proxies (cache)", ".pipeline/proxies"), ("Sound preview snippets (cache)", ".pipeline/snippets")]
    for c in sorted(d.name for d in ROOT.iterdir() if (d / "edits").is_dir() and not d.name.startswith(("_", "."))):
        rows += [(f"{c}: plans (one folder per video)", f"{c}/edits"), (f"{c}: renders", f"{c}/renders"),
                 (f"{c}: finals to upload", f"{c}/shorts_edited"), (f"{c}: notes", f"{c}/notes"),
                 (f"{c}: editor uploads", f"{c}/uploads"), (f"{c}: long videos", f"{c}/long"), (f"{c}: style + learned", f"{c}/style")]
    logs = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AexoEdits" / "logs"
    return {"root": str(ROOT), "app": str(D.APP), "logs": str(logs),
            "paths": [{"label": l, "path": p, "exists": (ROOT / p).exists(), "abs": str((ROOT / p).resolve())} for l, p in rows]}


# ---------------------------------------------------------------- Settings: manage clients and assets

RESERVED = {"assets", "app", "tools", "styles", "notes", "venv", "graphify-out", "node_modules", "motion", "models"}
CLIENT_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9 _\-]{1,40}$")


def recycle(path):
    """Files or folders to the Recycle Bin (user rule: deletions stay recoverable)."""
    import subprocess
    p = str(Path(path).resolve()).replace("'", "''")
    verb = "DeleteDirectory" if Path(path).is_dir() else "DeleteFile"
    subprocess.run(["powershell", "-NoProfile", "-Command", "Add-Type -AssemblyName Microsoft.VisualBasic; "
                    f"[Microsoft.VisualBasic.FileIO.FileSystem]::{verb}('{p}', 'OnlyErrorDialogs', 'SendToRecycleBin')"],
                   check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=120)


def make_profile(name, label, nich):
    """A new profile folder from the shipped General template, listed in niches.json."""
    import shutil
    for sub in ("edits", "notes", "renders", "style/fonts", "shorts_edited"):
        (ROOT / name / sub).mkdir(parents=True, exist_ok=True)
    for f in ("Archivo/static/Archivo_Condensed-BlackItalic.ttf", "Permanent_Marker/PermanentMarker-Regular.ttf"):  # OFL/Apache
        src = LIBDIR / "fonts" / f
        if src.exists():
            shutil.copy2(src, ROOT / name / "style" / "fonts" / src.name)
    tpl = PR.TEMPLATE / "style"  # the shipped General profile: settings + the generalised guide log
    for f in ("profile.json", "guide.md"):
        if (tpl / f).is_file():
            shutil.copy2(tpl / f, ROOT / name / "style" / f)
    pj = ROOT / name / "style" / "profile.json"
    if pj.is_file():
        pj.write_text(json.dumps({**json.loads(pj.read_text(encoding="utf-8")), "label": label or name}, indent=1, ensure_ascii=False), encoding="utf-8")
    nich[name] = {"label": label or name, "types": {"short-form": "Short form", "long-form": "Long form"}}
    write_json(D.NICHES, nich)


@app.get("/api/clients")
def api_clients():
    nich = D.niches()
    out = []
    for d in sorted(p for p in ROOT.iterdir() if (p / "edits").is_dir() and not p.name.startswith(("_", "."))):
        vids = [v for v in (d / "edits").iterdir() if v.is_dir()]
        out.append({"client": d.name, "label": nich.get(d.name, {}).get("label", d.name), "videos": len(vids),
                    "approved": sum(1 for v in vids if (v / "approved.json").exists()), "path": d.name,
                    "guide": f"{d.name}/style/guide.md" if (d / "style" / "guide.md").is_file() else ""})
    return out


@app.post("/api/clients")
async def api_clients_post(request: Request):
    """add {name, label} | label {name, label} | remove {name, confirm = the name typed again}."""
    import shutil
    b = await request.json()
    act, name, label = str(b.get("action", "")), str(b.get("name", "")).strip(), str(b.get("label", "")).strip()[:60]
    nich = D.niches()
    if act == "add":
        if not CLIENT_NAME.match(name) or not D.SAFE.match(name) or name.lower() in RESERVED:
            return JSONResponse({"error": "use letters, numbers, spaces or dashes (2-41), starting with a letter"}, 400)
        if (ROOT / name).exists() or any(k.lower() == name.lower() for k in nich):
            return JSONResponse({"error": f"{name} already exists"}, 409)
        make_profile(name, label, nich)
        _cache["data"] = None
        return {"result": f"profile {name} added (starts from the General guide)", "path": name}
    if not client_ok(name):
        return JSONResponse({"error": "unknown client"}, 404)
    if act == "label":
        nich.setdefault(name, {"types": {"short-form": "Short form"}})["label"] = label or name
        write_json(D.NICHES, nich)
        _cache["data"] = None
        return {"result": "renamed"}
    if act == "remove":
        if b.get("confirm") != name:
            return JSONResponse({"error": "type the client's name to confirm"}, 400)
        busy = [i for i in D.queue_items() if i["status"] in ("queued", "running") and name in " ".join(i["cmd"])]
        if busy:
            return JSONResponse({"error": f"{len(busy)} job(s) for {name} are in the queue: wait or remove them first"}, 409)
        recycle(ROOT / name)
        nich.pop(name, None)
        write_json(D.NICHES, nich)
        _cache["data"] = None
        return {"result": f"{name} moved to the Recycle Bin (restore it from there if needed)"}
    return JSONResponse({"error": "unknown action"}, 400)


@app.get("/api/profile/{client}/guide")
def api_guide(client: str):
    if not client_ok(client):
        return JSONResponse({"error": "unknown profile"}, 404)
    return {"text": D.read(PR.guide_path(client)), "path": f"{client}/style/guide.md", "settings": PR.get(client)}


@app.post("/api/profile/{client}/guide")
async def api_guide_save(client: str, request: Request):
    """The guide log, edited in the app. Learned blocks may be edited too; the next `learn` rewrites only those."""
    if not client_ok(client):
        return JSONResponse({"error": "unknown profile"}, 404)
    text = (await request.json()).get("text")
    if not isinstance(text, str) or len(text) > 200_000:
        return JSONResponse({"error": "the guide must be text, up to 200 KB"}, 400)
    p = PR.guide_path(client)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.replace(chr(13) + chr(10), chr(10)), encoding="utf-8")
    return {"result": "guide saved"}


def asset_rel(path):
    """A catalogued asset (media inside Assets, not the catalog's own files, not fonts). Library-relative path or None."""
    p = (LIBDIR / str(path)).resolve()
    if not p.is_relative_to(LIBDIR.resolve()) or not p.is_file() or p.suffix.lower() not in ASSET_EXT - {".zip", ".ttf", ".otf"}:
        return None
    rel = p.relative_to(LIBDIR.resolve()).as_posix()
    return None if rel.split("/")[0] in ("fonts", "_downloads") else rel


def catalog_rows():
    import csv
    with open(LIBDIR / "catalog.csv", encoding="utf-8") as f:
        r = csv.DictReader(f)
        return r.fieldnames, list(r)


def write_catalog(fields, rows):
    import csv
    tmp = LIBDIR / "catalog.csv.part"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    tmp.replace(LIBDIR / "catalog.csv")


@app.post("/api/assets/manage")
async def api_assets_manage(request: Request):
    """classify {path, ok, note?}: client-safe or not (your call wins over the rules) | remove {path, force?}: to the
    Recycle Bin, refused while a plan uses it unless force."""
    b = await request.json()
    act = str(b.get("action", ""))
    rel = asset_rel(b.get("path", ""))
    if not rel:
        return JSONResponse({"error": "not an asset in the library"}, 404)
    fields, rows = catalog_rows()
    key = lambda r: r["path"].replace("\\", "/")  # noqa: E731
    if act == "classify":
        ok = bool(b.get("ok"))
        note = str(b.get("note", "")).strip()[:120]
        recs = D.load(LICENSES) if LICENSES.exists() else {}
        recs[rel] = {"license": note or ("client-safe (set by you)" if ok else "not client-safe (set by you)"), "ok": ok,
                     "source": "set in Settings", "ts": time.time()}
        write_json(LICENSES, recs)
        for r in rows:  # the catalog row now, the full rebuild in the background
            if key(r) == rel:
                r["license"], r["safe"] = recs[rel]["license"], str(ok)
        write_catalog(fields, rows)
        _cache["data"] = None
        return {"result": f"{Path(rel).name}: {'client-safe' if ok else 'not client-safe'}", "path": rel, "ok": ok}
    if act == "remove":
        used = [p.parent.name for p in ROOT.glob("*/edits/*/edit.json") if rel in D.read(p).replace("\\\\", "/")]
        if used and not b.get("force"):
            return JSONResponse({"error": f"used by {len(used)} plan(s): {', '.join(used[:5])}", "used": used}, 409)
        recycle(LIBDIR / rel)
        write_catalog(fields, [r for r in rows if key(r) != rel])
        recs = D.load(LICENSES) if LICENSES.exists() else {}
        if recs.pop(rel, None) is not None:
            write_json(LICENSES, recs)
        _cache["data"] = None
        return {"result": f"{Path(rel).name} moved to the Recycle Bin"}
    return JSONResponse({"error": "unknown action"}, 400)


SNIPPETS = ROOT / ".pipeline" / "snippets"


@app.get("/api/preview")
def api_preview(path: str):
    """A sound or music preview that starts at once: the first 15 s of a library file as a small mp3 (cached).
    Library audio only. (Some library files are 11-minute WAVs over 20 MB: the raw file took long to start.)"""
    import hashlib
    import pipeline as P
    p = (LIBDIR / path).resolve()
    if not p.is_relative_to(LIBDIR.resolve()) or not p.is_file() or p.suffix.lower() not in {".wav", ".mp3", ".aif", ".aiff", ".flac", ".ogg", ".m4a"}:
        return JSONResponse({"error": "not a sound in the library"}, 404)
    out = SNIPPETS / (hashlib.sha1(f"{p}|{p.stat().st_mtime}".encode()).hexdigest()[:20] + ".mp3")
    if not out.exists():
        SNIPPETS.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".part.mp3")
        P.run([P.FFMPEG, "-v", "error", "-y", "-t", "15", "-i", str(p), "-vn", "-ac", "2", "-ar", "44100", "-b:a", "128k",
               "-af", "afade=t=out:st=14:d=1", str(tmp)])
        tmp.replace(out)
    return FileResponse(out, media_type="audio/mpeg")


PROXIES = ROOT / ".pipeline" / "proxies"
_proxy_lock = threading.Lock()


def make_proxy(p):
    """A light copy of a source clip (540 p, keyframe every 0.5 s, GPU encode where there is one), cached by file + date."""
    import hashlib
    import pipeline as P
    out = PROXIES / (hashlib.sha1(f"{p}|{p.stat().st_mtime}".encode()).hexdigest()[:20] + ".mp4")
    with _proxy_lock:
        if not out.exists():
            PROXIES.mkdir(parents=True, exist_ok=True)
            tmp = out.with_suffix(".part.mp4")
            P.run([P.FFMPEG, "-v", "error", "-y", "-i", str(p), "-vf", "scale=-2:540,fps=30,format=yuv420p", *P.venc(30), "-g", "15",
                   "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(tmp)])
            tmp.replace(out)
            files = sorted(PROXIES.glob("*.mp4"), key=lambda f: f.stat().st_atime)  # a cache: 5 GB at most, oldest go first
            size = sum(f.stat().st_size for f in files)
            for f in files:
                if size <= 5 * 1024 ** 3 or f == out:
                    break
                size -= f.stat().st_size
                f.unlink(missing_ok=True)
    return out


def prefetch_proxies(paths):
    """Opening a project makes every clip's proxy in the background, so Play doesn't wait for one clip after another."""
    for p in paths:
        try:
            make_proxy(p)
        except (OSError, RuntimeError):
            pass


@app.get("/api/proxy")
def api_proxy(path: str):
    """The light copy of a source clip for the editor's live preview (never the source itself). Videos inside the
    project only; photos are served as they are by /f/."""
    p = long_ok(path)
    if not p:
        return JSONResponse({"error": "not a video inside the project"}, 404)
    return FileResponse(make_proxy(p), media_type="video/mp4")


# ---------------------------------------------------------------- Adobe hand-off and hand edits coming back

@app.post("/api/adobe")
async def api_adobe(request: Request):
    """Premiere XML + captions SRT + After Effects titles script for one rendered version."""
    import adobe
    b = await request.json()
    client, vid, n = str(b.get("client", "")), str(b.get("vid", "")), int(b.get("version", 0))
    if not (D.SAFE.match(client) and D.SAFE.match(vid)) or not (ROOT / client / "renders" / vid / f"v{n}.edit.json").exists():
        return JSONResponse({"error": "no such version"}, 404)
    loop = __import__("asyncio").get_running_loop()
    try:
        o = await loop.run_in_executor(None, lambda: adobe.export(f"{client}/edits/{vid}", n))
    except (OSError, RuntimeError, KeyError, ValueError) as e:
        return JSONResponse({"error": f"export failed: {e}"}, 500)
    return {"result": f"{o['clips']} clips, {o['cues']} captions", "folder": f"{client}/renders/{vid}",
            "files": [p.relative_to(ROOT).as_posix() for p in (o["xml"], o["srt"], o["jsx"])]}


def measure_hand_edit(client, vid, n, prev):
    """Numbers for an imported hand edit, compared with the version it came from; written into its plan text so the
    editor and Claude can read what changed. Pings the phone."""
    import pipeline as P
    rdir = ROOT / client / "renders" / vid
    mp4 = rdir / f"v{n}.mp4"
    try:
        info = P.probe(mp4)
        lufs = P.clip_lufs(mp4)
        pm = D.load(rdir / f"v{prev}.metrics.json")
        lines = [f"Hand edit from Adobe, imported {time.strftime('%Y-%m-%d %H:%M')} (based on v{prev}).",
                 f"- Length {pm.get('sec', '?')} s -> {info['sec']:.1f} s" + (f" ({info['sec'] - pm['sec']:+.1f} s)" if pm.get("sec") else ""),
                 f"- Loudness {pm.get('I', '?')} -> {lufs} LUFS"]
        plan = D.load(rdir / f"v{n}.edit.json")
        plan["plan"] = "\n".join(lines)
        (rdir / f"v{n}.edit.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
        (rdir / f"v{n}.metrics.json").write_text(json.dumps({"sec": round(info["sec"], 2), "I": lufs, "segments": [], "hand_edit": True}),
                                                 encoding="utf-8")
        P.push(f"Hand edit measured: v{n}", "See what changed in the app.", "/#work", tags="scissors", priority=2)
    except Exception as e:  # noqa: BLE001 - keep the imported file; just say measuring failed
        (rdir / f"v{n}.handedit-error.txt").write_text(str(e), encoding="utf-8")


@app.post("/api/handedit")
async def api_handedit(request: Request, client: str, vid: str, name: str = "hand-edit.mp4"):
    """Bring a version exported from Premiere/After Effects back in as the next version (user rule: a new version,
    measured and compared, not a note)."""
    if not (D.SAFE.match(client) and D.SAFE.match(vid)) or not (ROOT / client / "edits" / vid).is_dir():
        return JSONResponse({"error": "unknown video"}, 404)
    if Path(name).suffix.lower() not in (".mp4", ".mov", ".m4v"):
        return JSONResponse({"error": "export an .mp4 or .mov from Adobe"}, 400)
    rdir = ROOT / client / "renders" / vid
    rdir.mkdir(parents=True, exist_ok=True)
    have = [int(re.sub(r"\D", "", p.name.split(".")[0]) or 0) for p in rdir.glob("v*.edit.json")]
    prev, n = max(have, default=0), max(have, default=0) + 1
    plan = D.load(rdir / f"v{prev}.edit.json") if prev else {}
    plan.update(hand_edit=True, plan=f"Hand edit from Adobe ({name}), measuring…")
    try:  # claim vN first, so a render finishing meanwhile takes the next number instead of the same one
        with open(rdir / f"v{n}.edit.json", "x", encoding="utf-8") as f:
            f.write(json.dumps(plan, indent=1))
    except FileExistsError:
        return JSONResponse({"error": "a render just took that version number: try again"}, 409)
    tmp = rdir / f"v{n}.mp4.part"
    try:
        await receive(request, tmp)
    except (ValueError, OSError) as ex:
        (rdir / f"v{n}.edit.json").unlink(missing_ok=True)
        return JSONResponse({"error": str(ex)}, 413 if "GB" in str(ex) else 400)
    tmp.replace(rdir / f"v{n}.mp4")
    threading.Thread(target=measure_hand_edit, args=(client, vid, n, prev), daemon=True).start()
    return {"result": f"saved as v{n}; measuring it now", "version": n}


@app.post("/api/phone/setup")
def api_phone_setup():
    """Settings -> Phone -> Set up: the same as `pipeline.py phone setup` (alerts topic + Tailscale address/owner)."""
    import contextlib, io, pipeline as P
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        P.phone(["setup"])
    return {"result": "phone set up" + ("" if phone_cfg().get("url") else ": alerts work; sign in to Tailscale for buttons and links")}


@app.post("/api/phone/test")
def api_phone_test():
    import pipeline as P
    return {"result": "sent" if P.push("AexoEdits is connected", "Alerts from your PC will arrive here.", "/#home", tags="wave")
            else "not sent: run phone setup first, or no internet"}


@app.post("/api/phone/approve")
async def api_phone_approve(request: Request):
    """Approve button on a phone alert: the alert carries only the queue job id (no names go through ntfy)."""
    import pipeline as P
    jid = (await request.json()).get("id")
    it = next((i for i in D.queue_items() if i.get("id") == jid and i["cmd"][0] == "render" and len(i["cmd"]) > 1), None)
    if not it:
        return JSONResponse({"error": "no such render job"}, 404)
    client, vid, v, _ = P.render_of(it)
    _cache["data"] = None
    return reply(D.add_note({"client": client, "vid": vid, "version": v, "text": "approved (from phone)"}))


@app.get("/api/stamp")
def api_stamp():
    return {"stamp": D.stamp()}


@app.get("/api/build")
def api_build():
    """When the app's screens were last built: open pages reload themselves when it changes (desktop and phone)."""
    p = DIST / "index.html"
    return {"build": p.stat().st_mtime if p.exists() else 0}


@app.get("/api/doc")
def api_doc(path: str):
    """A text file from the project (style bibles, briefs, lessons) for the in-app reader."""
    p, base = D.inside_root(path), ROOT
    if not p and path.split("/")[0] in ("Styles", "notes", "LESSONS.md", "README.md", "AGENTS.md", "PRIVACY.md", "THIRD_PARTY.md", "CHANGELOG.md"):  # the app's own docs
        q = (D.APP / path).resolve()
        p, base = (q if q.is_relative_to(D.APP) and q.exists() else None), D.APP
    hidden = p and any(part.startswith(".") or part in ("venv", "node_modules") for part in p.relative_to(base).parts)
    if not p or hidden or p.suffix.lower() not in (".md", ".txt", ".json") or p.stat().st_size > 2_000_000:
        return JSONResponse({"error": "not a readable doc"}, 404)  # dot folders hold phone.json and .git: never shown
    return {"path": path, "text": p.read_text(encoding="utf-8", errors="replace")}


@app.post("/api/notes")
async def api_notes(request: Request):
    _cache["data"] = None
    return reply(D.add_note(await request.json()))


DRAW_PROMPT = ("This is one frame from a video edit. Someone drew red marks on it to point at a problem. In one short sentence, "
               "say what the red marks point at (the object, person, text or area) and where it is in the frame (top, bottom, left, "
               "right, centre). Describe only what is under or circled by the red marks.")


@app.post("/api/annotate")
async def api_annotate(request: Request):
    """Draw-on-frame: grab the exact frame from the render, lay the drawing on top, let the local vision model turn the
    marks into one line of text (user's idea: the free model does the looking, Claude only reads the text).
    The drawing is saved for the user in <client>/notes/drawings/. Returns {text, image}."""
    import base64, subprocess, tempfile
    import pipeline as P
    b = await request.json()
    client, vid, version, t = str(b.get("client", "")), str(b.get("vid", "")), int(b.get("version", 0)), float(b.get("t", 0))
    png = str(b.get("png", ""))
    if not (D.SAFE.match(client) and D.SAFE.match(vid)) or not png.startswith("data:image/png;base64,"):
        return JSONResponse({"error": "bad request"}, 400)
    rdir = ROOT / client / "renders" / vid
    src = rdir / f"v{version}.mp4"
    if not src.exists():  # the 4:3 render was cleaned up: the final (9:16) is what the user is watching
        appr = D.load(ROOT / client / "edits" / vid / "approved.json")
        src = ROOT / appr["final"] if appr.get("version") == version and appr.get("final") else src
    if not src.exists():
        return JSONResponse({"error": "that version's video is gone"}, 404)
    w, h = int(b.get("w", 0)), int(b.get("h", 0))
    if not (100 <= w <= 4000 and 100 <= h <= 4000):
        return JSONResponse({"error": "bad size"}, 400)
    out = ROOT / client / "notes" / "drawings"
    out.mkdir(parents=True, exist_ok=True)
    name = f"{vid}-v{version}-{t:07.2f}s-{int(time.time())}.png"
    with tempfile.TemporaryDirectory() as td:
        marks = Path(td) / "marks.png"
        marks.write_bytes(base64.b64decode(png.split(",", 1)[1]))
        # the player shows the video "contained" in the element: same fit + centring here, then the marks on top
        P.run([P.FFMPEG, "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(src), "-i", str(marks), "-frames:v", "1", "-filter_complex",
               f"[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black[f];[f][1:v]overlay=0:0",
               str(out / name)])
    text = ""
    if P.running_job():  # the GPU belongs to the running job: keep the drawing, skip the model
        text = "(drawing saved; the GPU was busy, so no description)"
    else:
        try:
            text = P.clean_reply(P.ollama(DRAW_PROMPT, images=[base64.b64encode((out / name).read_bytes()).decode()], n=90))
        except OSError:
            text = "(drawing saved; the local model is not running)"
        finally:
            try:  # user rule: unload right after use
                urllib_req = P.urllib.request
                urllib_req.urlopen(urllib_req.Request(P.OLLAMA, data=json.dumps({"model": P.VLM, "keep_alive": 0}).encode(),
                                                      headers={"Content-Type": "application/json"}), timeout=5).read()
            except OSError:
                pass
    rel = (out / name).relative_to(ROOT).as_posix()
    return {"text": text, "image": f"/f/{rel}", "path": rel}


@app.post("/api/queue")
async def api_queue(request: Request):
    return reply(D.queue_action(await request.json()))


@app.post("/api/open")
async def api_open(request: Request):
    return reply(D.open_folder(await request.json()))


@app.post("/api/job")
async def api_job(request: Request):
    b = await request.json()
    return reply(D.job_action(int(b.get("pid", 0)), str(b.get("action", ""))))


@app.post("/api/ollama/unload")
async def api_unload(request: Request):
    b = await request.json()
    return reply(D.ollama_unload(str(b.get("model", ""))))


@app.get("/f/{rel:path}")
def files(rel: str):
    p = D.inside_root(rel)
    hidden = p and any(part.startswith(".") or part in ("venv", "node_modules") for part in p.relative_to(ROOT).parts)
    if not p or not p.is_file() or hidden:  # app state, git and environments are never served
        return JSONResponse({"error": "not found"}, 404)
    return FileResponse(p)  # supports byte ranges, so videos seek


# everything the app loads is its own (bundled fonts, same-origin API); React sets inline styles, drawings are data: urls
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "media-src 'self' blob:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; "
       "frame-ancestors 'self'; form-action 'self'")


@app.middleware("http")
async def fresh_page(request: Request, call_next):
    # the page and service worker always revalidate, so a new build shows on the next load (assets are hashed)
    r = await call_next(request)
    if request.url.path in ("/", "/index.html", "/sw.js"):
        r.headers["Cache-Control"] = "no-cache"
    r.headers["X-Content-Type-Options"] = "nosniff"
    if r.headers.get("content-type", "").startswith("text/html"):
        r.headers["Content-Security-Policy"] = CSP
    return r


if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="app")


def crash_log():
    """Crashes go to C: (%LOCALAPPDATA%/AexoEdits/logs/engine.log) so they survive a D: drive drop: hard faults through
    faulthandler, uncaught exceptions in the main thread and in workers (job threads)."""
    import faulthandler, os, threading, traceback
    d = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AexoEdits" / "logs"
    d.mkdir(parents=True, exist_ok=True)
    f = open(d / "engine.log", "a", encoding="utf-8", buffering=1)
    faulthandler.enable(f)

    def write(kind, et, ev, tb):
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {kind}: " + "".join(traceback.format_exception(et, ev, tb)))
    sys.excepthook = lambda et, ev, tb: write("crash", et, ev, tb)
    threading.excepthook = lambda a: write(f"thread {a.thread.name if a.thread else '?'} crashed", a.exc_type, a.exc_value, a.exc_traceback)
    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} engine start (pid {os.getpid()})" + chr(10))


if __name__ == "__main__":
    import uvicorn
    if sys.stdout is None:  # pythonw (no console): uvicorn's logging needs a stream
        log = open(ROOT / ".pipeline" / "engine.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
    crash_log()
    if not any((p / "edits").is_dir() for p in ROOT.iterdir() if not p.name.startswith(("_", "."))):
        make_profile("General", "General", D.niches())  # first start on a clean install: one profile to drop videos into
    print("cpu:", D.cpu_cap(), flush=True)  # the engine and the workers it starts share the 90 % CPU cap (user rule)
    if "--no-supervise" not in sys.argv:  # a test engine beside the app leaves the queue to the app's engine
        threading.Thread(target=D.supervise, daemon=True).start()  # the engine keeps the queue worker alive
    # proxy_headers off: the guard must see the real peer (always loopback; tailscale serve connects locally)
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning", proxy_headers=False)

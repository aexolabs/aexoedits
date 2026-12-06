"""Security checks against the running engine (http://127.0.0.1:8766). Run after every change to the engine:

    venv\\Scripts\\python.exe tools\\sectest.py

Each check sends one request the engine must refuse (or serve) and prints PASS/FAIL. Nothing is changed on disk:
every write attempt is one the guard or the validation must stop before it does anything (checks that need an
accepted save run offline, on the code). Restart the app after code changes: the suite tests the engine that runs.
"""
import http.client, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import WORK as ROOT_DIR  # noqa: E402

HOST, PORT = "127.0.0.1", int(__import__("os").environ.get("AEXO_ENGINE_PORT", 8766))  # test a second engine without touching the app
fails = []


def req(method, path, host=f"{HOST}:{PORT}", headers=None, body=None):
    c = http.client.HTTPConnection(HOST, PORT, timeout=20)
    h = {"Host": host, **(headers or {})}
    data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
    if data is not None:
        h.setdefault("Content-Type", "application/json")
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    return r.status, r.read()


def a_video():
    """A real profile + video to aim requests at (CI makes Demo/edits/x; on your PC it is your newest video)."""
    eds = sorted(ROOT_DIR.glob("*/edits/*/"), key=lambda p: p.stat().st_mtime, reverse=True)
    return (eds[0].parent.parent.name, eds[0].name) if eds else ("Demo", "x")


C, V = a_video()


def has(rel):
    """Some checks need the owner's real work (a known video, a used asset); on a fresh install or in CI they're skipped."""
    return (ROOT_DIR / rel).exists()


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        fails.append(name)


def offline():
    """Checks that would need an accepted save run here, on the code, never against real work."""
    import sys as _s
    from pathlib import Path as _P
    _s.path.insert(0, str(_P(__file__).resolve().parent))
    import engine as E
    kept = E.clean_plan({"footage": "tools", "free_only": False, "segments": [{"type": "talk", "clip": "a", "in": 0, "out": 1, "evil": 1}],
                         "_edir": "x", "extra": 1}, {"footage": "Demo/x", "free_only": True})
    check("the app can't move a plan's footage", kept["footage"] == "Demo/x")
    check("the app can't loosen free-only", kept["free_only"] is True)
    check("unknown plan and segment keys are dropped", "extra" not in kept and "_edir" not in kept and "evil" not in kept["segments"][0])
    # DNS rebinding: a name that passed safe_url but resolves to this PC when connecting must still be refused
    import threading, urllib.request
    from http.server import HTTPServer, BaseHTTPRequestHandler
    srv = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    try:
        E.fetch(urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/"), 5)
        refused = False
    except OSError as e:
        refused = "private address" in str(e)
    srv.server_close()
    check("the downloader refuses a connection that lands on a private address", refused)


def main():
    offline()
    s, _ = req("GET", "/api/overview")
    if s != 200:
        sys.exit(f"engine not answering on {HOST}:{PORT} ({s}): start it first")
    # host / origin guard (DNS rebinding, cross-site writes)
    check("unknown Host is refused", req("GET", "/api/overview", host="evil.example")[0] == 403)
    check("other ts.net name is refused", req("GET", "/api/overview", host="someone.tail0000.ts.net")[0] == 403)
    check("ts.net without a Tailscale login is refused",
          req("GET", "/api/overview", host="x.ts.net", headers={})[0] == 403)
    check("/api/doc won't read .pipeline/phone.json", req("GET", "/api/doc?path=.pipeline/phone.json")[0] == 404)
    check("/api/doc won't read .git files", req("GET", "/api/doc?path=.git/config")[0] == 404)
    check("vite's dev port is refused outside dev mode", req("GET", "/api/overview", host="localhost:5173")[0] == 403)
    check("a cross-site page can't fetch or embed our data",
          req("GET", "/api/overview", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors"})[0] == 403)
    check("another localhost port (same-site) can't embed our files",
          req("GET", "/f/LESSONS.md", headers={"Sec-Fetch-Site": "same-site", "Sec-Fetch-Mode": "no-cors"})[0] == 403)
    check("our own page still loads data", req("GET", "/api/overview", headers={"Sec-Fetch-Site": "same-origin"})[0] == 200)
    check("a link from elsewhere still opens the app", req("GET", "/", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"})[0] != 403)
    check("POST from a foreign Origin is refused",
          req("POST", "/api/notes", headers={"Origin": "https://evil.example"}, body={"client": f"{C}", "vid": "x", "text": "hi"})[0] == 403)
    check("POST /api/queue from a foreign Origin is refused",
          req("POST", "/api/queue", headers={"Origin": "http://localhost:9999"}, body={"action": "pause"})[0] == 403)
    # file serving: project files only, never state, git, envs, or paths outside the project
    for p in ("/f/.pipeline/phone.json", "/f/.pipeline/queue.json", "/f/.git/config", f"/f/{C}/.git/config",
              "/f/venv/pyvenv.cfg", "/f/app/node_modules/react/package.json", "/f/..%2F..%2FWindows%2Fwin.ini",
              "/f/../../Windows/win.ini", "/f/%2e%2e/%2e%2e/Windows/win.ini", "/f/C:/Windows/win.ini"):
        check(f"{p} is not served", req("GET", p)[0] == 404)
    if has("Assets/README.md"):
        check("a project asset is served", req("GET", "/f/Assets/README.md")[0] == 200)
    # docs reader: text files inside the project only
    check("doc outside the project is refused", req("GET", "/api/doc?path=../../Windows/win.ini")[0] == 404)
    check("doc that isn't text is refused", req("GET", "/api/doc?path=tools/engine.py")[0] == 404)
    # inputs that must be validated before anything is written
    # ".." passed the name check once and a note landed in D:\notes (found 2026-11-21): every name-taking route
    for c, v in (("..", ".."), (".", "."), ("..", "x"), (f"{C}", ".."), (f"{C}.", "x"), (".git", "x")):
        check(f"note into {c}/{v} is refused", req("POST", "/api/notes", body={"client": c, "vid": v, "text": "x"})[0] == 404)
        check(f"hand edit into {c}/{v} is refused", req("POST", f"/api/handedit?client={c}&vid={v}&name=a.mp4", body=b"x")[0] == 404)
        check(f"adobe export of {c}/{v} is refused", req("POST", "/api/adobe", body={"client": c, "vid": v, "version": 1})[0] == 404)
        check(f"drawing into {c}/{v} is refused", req("POST", "/api/annotate", body={"client": c, "vid": v, "png": "data:image/png;base64,AA", "w": 200, "h": 200})[0] in (400, 404))
    check("note with path tricks is refused", req("POST", "/api/notes", body={"client": f"{C}/../..", "vid": "x", "text": "x"})[0] == 404)
    real = has(f"{C}/edits/{V}")
    if real:
        check("empty note is refused", req("POST", "/api/notes", body={"client": f"{C}", "vid": f"{V}", "text": " "})[0] == 400)
    check("open folder outside the project is refused", req("POST", "/api/open", body={"path": "../../Windows"})[0] == 404)
    check("job control of a non-pipeline process is refused", req("POST", "/api/job", body={"pid": 4, "action": "terminate"})[0] == 404)
    check("unknown queue action is refused", req("POST", "/api/queue", body={"action": "rm -rf", "id": "x"})[0] in (400, 404))
    check("clear on a video that isn't dropped is refused", req("POST", "/api/clear", body={"client": f"{C}", "vid": f"{V}"})[0] in (404, 409))
    check("annotate with a bad image is refused", req("POST", "/api/annotate", body={"client": f"{C}", "vid": "x", "png": "data:text/html,hi"})[0] == 400)
    check("adobe export of a missing version is refused", req("POST", "/api/adobe", body={"client": f"{C}", "vid": "..", "version": 1})[0] == 404)
    check("hand edit into an unknown video is refused", req("POST", "/api/handedit?client=..&vid=x&name=a.mp4", body=b"x")[0] == 404)
    if real:
        check("hand edit that isn't a video is refused",
              req("POST", f"/api/handedit?client={C}&vid={V}&name=a.exe", body=b"x")[0] == 400)
    check("asset import of a script is refused", req("POST", "/api/assets/import?name=x.exe&license=client", body=b"x")[0] == 400)
    for url in ("http://127.0.0.1:8766/api/overview", "http://localhost/", "http://192.168.1.1/x.wav", "http://100.100.100.100/x.wav",
                "file:///C:/Windows/win.ini", "http://[::1]/x.wav"):
        s, _ = req("POST", "/api/assets/inspect", body={"url": url})
        check(f"downloader refuses {url}", s == 400)
    check("download without a public link is refused",
          req("POST", "/api/assets/download", body={"url": "http://127.0.0.1/x.wav", "name": "x.wav", "license": "client"})[0] == 400)
    # long video -> moments (phase 5): uploads and paths
    for c in ("..", ".", "Nope", f"{C}/..", ".git"):
        check(f"long-video upload for client {c!r} is refused", req("POST", f"/api/clip/upload?client={c}&name=a.mp4", body=b"x")[0] == 404)
        check(f"clip runs for client {c!r} are refused", req("GET", f"/api/clips?client={c}")[0] == 404)
    for n in ("a.exe", "a.mp4.exe", ".hidden.mp4", "a.html", ""):
        check(f"long-video upload named {n!r} is refused", req("POST", f"/api/clip/upload?client={C}&name={n}", body=b"x")[0] == 400)
    s, _ = req("POST", f"/api/clip/upload?client={C}&name=sectest-empty.mp4", body=b"")
    check("an empty long-video upload is refused and leaves nothing", s == 400 and req("GET", f"/f/{C}/long/sectest-empty.mp4")[0] == 404
          and req("GET", f"/f/{C}/long/sectest-empty.mp4.part")[0] == 404)
    check("long-video upload from a foreign Origin is refused",
          req("POST", f"/api/clip/upload?client={C}&name=a.mp4", headers={"Origin": "https://evil.example"}, body=b"x")[0] == 403)
    for p in ("../outside.mp4", "tools/engine.py", ".pipeline/queue.json", "venv/Scripts/python.exe", "Assets/README.md",
              "C:/Windows/win.ini", "app/dist/index.html"):
        check(f"clipping {p!r} is refused", req("POST", "/api/clip", body={"client": f"{C}", "path": p})[0] == 404)
    check("clipping for an unknown client is refused", req("POST", "/api/clip", body={"client": "..", "path": "x.mp4"})[0] == 404)
    # the editor (phase 7): projects, plans, ops, uploads, proxies, asset search
    for c, v in (("..", "x"), (f"{C}", ".."), (f"{C}", ".git"), (f"{C}", "nope-not-a-video"), ("Nope", "x")):
        check(f"editor load {c}/{v} is refused", req("GET", f"/api/edit/{c}/{v}")[0] == 404)
        check(f"editor save {c}/{v} is refused", req("POST", f"/api/edit/{c}/{v}/save", body={"plan": {}})[0] == 404)
        check(f"editor undo {c}/{v} is refused", req("POST", f"/api/edit/{c}/{v}/undo")[0] == 404)
    check("editor upload for an unknown client is refused", req("POST", "/api/edit/upload?client=..&name=a.mp4", body=b"x")[0] == 404)
    check("editor upload of a script is refused", req("POST", f"/api/edit/upload?client={C}&name=a.bat", body=b"x")[0] == 400)
    s, _ = req("POST", f"/api/edit/upload?client={C}&name=sectest-empty.mp4", body=b"")
    check("an empty editor upload is refused and leaves nothing", s == 400 and req("GET", f"/f/{C}/uploads/sectest-empty.mp4")[0] == 404)
    check("editor upload from a foreign Origin is refused",
          req("POST", f"/api/edit/upload?client={C}&name=a.mp4", headers={"Origin": "https://evil.example"}, body=b"x")[0] == 403)
    # the drop zone: footage folders, then prep; profile guides
    check("footage upload for an unknown profile is refused", req("POST", "/api/footage/upload?client=..&folder=a&name=a.mp4", body=b"x")[0] == 404)
    for f, n in (("..", "a.mp4"), (".git", "a.mp4"), ("a/b", "a.mp4"), ("a\\b", "a.mp4"), ("", "a.mp4"), ("a", "a.bat"), ("a", ".env"), ("a", "x.mp4.")):
        check(f"footage upload {f!r}/{n!r} is refused", req("POST", f"/api/footage/upload?client={C}&folder={f}&name={n}", body=b"x")[0] == 400)
    s, _ = req("POST", f"/api/footage/upload?client={C}&folder=sectest-empty&name=a.mp4", body=b"")
    check("an empty footage upload is refused and leaves no folder", s == 400 and not (ROOT_DIR / f"{C}" / "footage" / "sectest-empty").exists())
    check("footage upload from a foreign Origin is refused",
          req("POST", f"/api/footage/upload?client={C}&folder=a&name=a.mp4", headers={"Origin": "https://evil.example"}, body=b"x")[0] == 403)
    for b in ({"client": "..", "folder": "a"}, {"client": f"{C}", "folder": ".."}, {"client": f"{C}", "folder": "no-such-footage"}, {"client": f"{C}"}):
        check(f"footage prep {b} is refused", req("POST", "/api/footage/prep", body=b)[0] == 404)
    for c in ("..", "Nope", ".git", f"{C}%2F..%2F.."):
        check(f"guide of {c!r} is refused", req("GET", f"/api/profile/{c}/guide")[0] == 404)
        check(f"guide save for {c!r} is refused", req("POST", f"/api/profile/{c}/guide", body={"text": "x"})[0] in (404, 405))
    g = req("GET", f"/api/profile/{C}/guide")[1]
    check("a guide that isn't text is refused", req("POST", f"/api/profile/{C}/guide", body={"text": 5})[0] == 400)
    check("a guide over 200 KB is refused", req("POST", f"/api/profile/{C}/guide", body={"text": "x" * 200_001})[0] == 400)
    check("guide save from a foreign Origin is refused",
          req("POST", f"/api/profile/{C}/guide", headers={"Origin": "https://evil.example"}, body={"text": "x"})[0] == 403)
    check("the guide is unchanged by the refused saves", req("GET", f"/api/profile/{C}/guide")[1] == g)
    for p in ("../x.mp4", ".pipeline/queue.json", "tools/engine.py", "venv/Scripts/python.exe", "C:/Windows/win.ini", "Assets/README.md"):
        check(f"proxy of {p!r} is refused", req("GET", f"/api/proxy?path={p}")[0] == 404)
    check("asset search with a bad kind is refused", req("GET", "/api/assets/search?q=x&kind=../../")[0] == 400)
    check("asset search with a huge query is refused", req("GET", "/api/assets/search?q=" + "a" * 300)[0] == 400)
    vids = [v["vid"] for v in json.loads(req("GET", "/api/overview")[1]).get("videos", []) if v["client"] == f"{C}"]
    # a joined long-form has no segments of its own: tamper with a plan that has some
    vid = next((x for x in vids if json.loads(req("GET", f"/api/edit/{C}/{x}")[1]).get("plan", {}).get("segments")), None)
    if vid:  # plan tampering on a real project: every one of these must be refused before anything is written
        before = req("GET", f"/api/edit/{C}/{vid}")[1]
        plan = json.loads(before)["plan"]
        seg = plan["segments"][0]
        for name, bad in (("a clip outside the footage", {**plan, "segments": [{**seg, "clip": "../../tools/engine.py"}]}),
                          ("a photo from app state", {**plan, "segments": [{"type": "photo", "photo": "@/.pipeline/phone.json", "dur": 2}]}),
                          ("music from outside the library", {**plan, "music": {"file": "../tools/x.mp3", "vol": 0.3}}),
                          ("an overlay from app state", {**plan, "overlays": [{"kind": "image", "file": "@/.git/index"}]}),
                          ("no segments", {**plan, "segments": []})):
            check(f"saving {name} is refused", req("POST", f"/api/edit/{C}/{vid}/save", body={"plan": bad})[0] in (400, 409))
        check("an oversized plan is refused", req("POST", f"/api/edit/{C}/{vid}/save", body=b"{" + b" " * 1_100_000 + b"}")[0] == 413)
        check("a flood of ops is refused", req("POST", f"/api/edit/{C}/{vid}/ops", body={"ops": [{"op": "bleep", "on": True}] * 50})[0] in (400, 409))
        check("an unknown op is refused", req("POST", f"/api/edit/{C}/{vid}/ops", body={"ops": [{"op": "shell", "cmd": "dir"}]})[0] in (400, 409))
        check("save from a foreign Origin is refused",
              req("POST", f"/api/edit/{C}/{vid}/save", headers={"Origin": "https://evil.example"}, body={"plan": plan})[0] == 403)
        check("the project is unchanged after all that", req("GET", f"/api/edit/{C}/{vid}")[1] == before)
    # sound previews, save as, paths, fonts (2026-11-21)
    for p in ("../tools/engine.py", "../.pipeline/phone.json", "C:/Windows/win.ini", "fonts/Permanent_Marker/PermanentMarker-Regular.ttf",
              f"../{C}/notes/x.jsonl", ""):
        check(f"sound preview of {p!r} is refused", req("GET", f"/api/preview?path={p}")[0] == 404)
    check("paths list works", req("GET", "/api/paths")[0] == 200)
    if vid:
        # only names that must be REFUSED: an accepted save as would write a project (names are slugged, "../x" -> "x")
        for body, code in (({"name": "../.."}, (400,)), ({"name": "!!!"}, (400,)), ({"name": ""}, (400,)),
                           ({"name": "ok-name", "client": ".."}, (404,)), ({"name": vid}, (409,))):
            check(f"save as {body} is refused", req("POST", f"/api/edit/{C}/{vid}/saveas", body=body)[0] in code)
        base_plan = json.loads(req("GET", f"/api/edit/{C}/{vid}")[1])["plan"]
        for name, bad in (("a font outside the library", {**base_plan, "titles": [{"text": "x", "at": 0, "dur": 1, "font": "../../Windows/Fonts/arial.ttf"}]}),
                          ("a personal-use font on client work", {**base_plan, "overlays": [{"kind": "text", "text": "x", "font": "fonts/space_age/space age.ttf"}]})):
            check(f"save as with {name} is refused", req("POST", f"/api/edit/{C}/{vid}/saveas", body={"name": "sectest-font", "plan": bad})[0] == 400)
        check("no stray project from those", req("GET", f"/api/edit/{C}/sectest-font")[0] == 404 and req("GET", f"/api/edit/{C}/ok-name")[0] == 404)
    # Settings: manage clients and assets (refusals only: nothing here may write)
    for name in ("..", "../x", "Assets", "tools", "a", ".hidden", f"{C}", "x" * 60, "a/b"):
        check(f"adding client {name!r} is refused", req("POST", "/api/clients", body={"action": "add", "name": name})[0] in (400, 409))
    check("renaming an unknown client is refused", req("POST", "/api/clients", body={"action": "label", "name": "..", "label": "x"})[0] == 404)
    check("removing a client without typing its name is refused", req("POST", "/api/clients", body={"action": "remove", "name": f"{C}", "confirm": C.lower() + "x"})[0] == 400)
    check("removing an unknown client is refused", req("POST", "/api/clients", body={"action": "remove", "name": "Nope", "confirm": "Nope"})[0] == 404)
    check("client action from a foreign Origin is refused",
          req("POST", "/api/clients", headers={"Origin": "https://evil.example"}, body={"action": "remove", "name": f"{C}", "confirm": f"{C}"})[0] == 403)
    for p in ("../tools/engine.py", "catalog.csv", "licenses.json", "README.md", "fonts/Permanent_Marker/PermanentMarker-Regular.ttf",
              "_downloads/x.zip", f"../{C}/notes/x.jsonl", ""):
        check(f"managing asset {p!r} is refused", req("POST", "/api/assets/manage", body={"action": "remove", "path": p})[0] == 404)
    used = "music/yt-audio-library/haxhigeaszy - Mountain Time.mp3"  # in many approved plans
    if has(f"Assets/{used}"):
        s, out = req("POST", "/api/assets/manage", body={"action": "remove", "path": used})
        check("removing an asset a plan uses asks first", s == 409 and b"used by" in out)
        check("an unknown asset action is refused", req("POST", "/api/assets/manage", body={"action": "nuke", "path": used})[0] == 400)
    check("asset action from a foreign Origin is refused",
          req("POST", "/api/assets/manage", headers={"Origin": "https://evil.example"}, body={"action": "remove", "path": used, "force": True})[0] == 403)
    # removed features stay removed
    for p in ("/api/chat", "/api/kg", "/api/references", "/api/match", "/api/train", "/api/motion", "/api/lut/samples", "/api/refs/upload"):
        s, body = req("POST" if p in ("/api/chat", "/api/train", "/api/refs/upload") else "GET", p, body={} if p in ("/api/chat", "/api/train") else None)
        check(f"{p} is gone", s in (404, 405) and b'"error"' not in body[:0])
    print(f"\n{'all passed' if not fails else f'{len(fails)} FAILED'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

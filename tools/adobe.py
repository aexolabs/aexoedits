"""Adobe hand-off for a rendered version, so the editor can tweak by hand:

    venv\\Scripts\\python.exe tools\\adobe.py <edit dir> <N>

writes next to the render (renders\\<video>\\):
  vN.premiere.xml   FCP7 XML (Premiere: File > Import): a 9:16 sequence (1080x1920) with the 4:3 picture centred, as rendered;
                    clips with in/out, push-in zooms as Scale keyframes,
                    photos, b-roll covers on V2, talk audio on A1, music on A2, sound effects on A3 at their rendered spots,
                    titles as sequence markers. Ducking, captions styling and the limiter are not in the XML (they are mixing).
  vN.captions.srt   the spoken words as captions (Premiere: import, then drag onto the timeline as captions)
  vN.titles.jsx     After Effects: File > Scripts > Run Script File builds a comp with the titles/end card as text layers
Approximation: footage is placed on a 30 fps timeline; check sync on 29.97 fps clips once in Premiere.
"""
import json, re, sys
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline as P  # noqa: E402

FPS = 30
# sizes come from P.CANVAS_W/H and P.PIC_H at call time: export() sets them from the plan's format (9:16 short or 16:9 long-form)
_fps, _dims = {}, {}


def fr(s):
    return int(round(float(s) * FPS))


def url(p):
    return "file://localhost/" + quote(Path(p).resolve().as_posix(), safe="/:")


def src_info(p):
    if p not in _dims:
        r = P.run([P.FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                   "-of", "json", str(p)])
        s = (json.loads(r.stdout).get("streams") or [{}])[0]
        num, den = (s.get("r_frame_rate", "30/1").split("/") + ["1"])[:2]
        _dims[p] = (int(s.get("width", P.CANVAS_W)), int(s.get("height", P.CANVAS_H)), float(num) / float(den or 1))
    return _dims[p]


class XML:
    def __init__(self):
        self.files, self.n = {}, 0

    def file(self, p, still=False):
        p = Path(p)
        if p in self.files:
            return f'<file id="{self.files[p]}"/>'
        fid = f"file-{len(self.files) + 1}"
        self.files[p] = fid
        w, h, rate = src_info(p)
        ntsc = "TRUE" if abs(rate - round(rate)) > 0.01 else "FALSE"
        dur = 108000 if still else fr(P.probe(p)["sec"] or 0)
        audio = "" if still or not P.probe(p)["audio"] else "<audio><channelcount>2</channelcount></audio>"
        return (f'<file id="{fid}"><name>{escape(p.name)}</name><pathurl>{url(p)}</pathurl>'
                f'<rate><timebase>{round(rate)}</timebase><ntsc>{ntsc}</ntsc></rate><duration>{dur}</duration>'
                f'<media><video><samplecharacteristics><width>{w}</width><height>{h}</height></samplecharacteristics></video>{audio}</media></file>')

    def motion(self, p, zoom, length):
        """Scale so the source fills the 1080x810 picture (landscape sources: the canvas edges crop the sides, as in the
        render), times the plan's zoom, keyframed start -> end."""
        # shortcut: a portrait source spills into the black bars here (the render crops it); add a Crop effect if that comes up
        w, h, _ = src_info(p)
        base = 100 * max(P.CANVAS_W / w, P.PIC_H / h)
        z0, z1 = P.zooms({"zoom": zoom or 1.0})  # also zoom keyframes: their first and last value
        keys = f'<keyframe><when>0</when><value>{base * z0:.2f}</value></keyframe><keyframe><when>{max(1, length)}</when><value>{base * z1:.2f}</value></keyframe>'
        return (f'<filter><effect><name>Basic Motion</name><effectid>basic</effectid><effectcategory>motion</effectcategory>'
                f'<effecttype>motion</effecttype><mediatype>video</mediatype><parameter><parameterid>scale</parameterid><name>Scale</name>'
                f'<valuemin>0</valuemin><valuemax>1000</valuemax><value>{base * z0:.2f}</value>{keys}</parameter></effect></filter>')

    def clip(self, name, p, start, end, src_in, still=False, zoom=None, video=True):
        self.n += 1
        f = self.file(p, still)
        mot = self.motion(p, zoom, end - start) if video else ""
        return (f'<clipitem id="ci-{self.n}"><name>{escape(name)}</name><enabled>TRUE</enabled><duration>{end - start}</duration>'
                f'<rate><timebase>{FPS}</timebase><ntsc>FALSE</ntsc></rate><start>{start}</start><end>{end}</end>'
                f'<in>{src_in}</in><out>{src_in + end - start}</out>{f}{mot}</clipitem>')


def pieces(edir, rdir, n, off=0.0):
    """[(plan, metrics, edit dir, start on the timeline)] for vN: itself, or for a joined long-form ("sections") each
    section's joined version, one after another (the long-form's own segments list is empty)."""
    plan = json.loads((rdir / f"v{n}.edit.json").read_text(encoding="utf-8"))
    met = json.loads(P.read_text(rdir / f"v{n}.metrics.json") or "{}")
    if not plan.get("sections"):
        return [(plan, met, edir, off)]
    out = []
    for sec, part in zip(plan["sections"], plan["parts"]):
        part = P.ROOT / part
        sub = pieces((P.ROOT / sec).resolve(), part.parent, int(re.search(r"v(\d+)", part.name).group(1)), off)
        out += sub
        off += float(sub[-1][1].get("sec") or P.probe(part)["sec"])
    return out


def export(edit_dir, n, out=None):
    edir = (P.ROOT / edit_dir).resolve()
    client, vid = edir.parent.parent.name, edir.name
    rdir = P.ROOT / client / "renders" / vid
    top = json.loads((rdir / f"v{n}.edit.json").read_text(encoding="utf-8"))
    P.set_format(top.get("format"))  # 16:9 long-form = a 1920x1080 sequence; reset after (the engine imports this module once)
    try:
        return _export(edir, rdir, n, f"{vid} v{n}", Path(out) if out else rdir)
    finally:
        P.set_format()


def _export(edir, rdir, n, title, odir):
    SEQ_W, SEQ_H = P.CANVAS_W, P.CANVAS_H
    x = XML()
    v1, v2, a1, a2, a3, markers, cues, titles = [], [], [], [], [], [], [], []
    total = 0.0
    for plan, met, pdir, off in pieces(edir, rdir, n):
        src = (P.ROOT / plan["footage"]).resolve()
        if not src.is_dir():  # the source folder may have been marked "done" since
            alt = src.with_name("done " + src.name)
            src = alt if alt.is_dir() else src
        msegs = met.get("segments", [])
        t = 0.0
        for i, s in enumerate(plan["segments"]):
            dur = float(s["dur"]) if s.get("type") == "photo" else float(s["out"]) - float(s["in"])
            start = off + (float(msegs[i]["start"]) if i < len(msegs) and "start" in msegs[i] else t)
            a, b = fr(start), fr(start + dur)
            if s.get("type") == "photo":
                p = Path(s["photo"]) if Path(s["photo"]).is_absolute() else P.photo_path(src, s["photo"])
                v1.append(x.clip(p.name, p, a, b, 0, still=True, zoom=s.get("zoom")))
            else:
                p = src / s["clip"]
                v1.append(x.clip(s["clip"], p, a, b, fr(s["in"]), zoom=s.get("zoom")))
                if s.get("vol", 1) > 0 and P.probe(p)["audio"]:
                    a1.append(x.clip(s["clip"], p, a, b, fr(s["in"]), video=False))
                for c in s.get("cover", []):
                    cp = src / c["clip"]
                    v2.append(x.clip(c["clip"], cp, fr(start + c["at"]), fr(start + c["at"] + c["dur"]), fr(c["in"]), zoom=c.get("zoom")))
            t = start + dur - off
        plen = t  # this piece's length on the timeline
        total = max(total, off + plen)
        if plan.get("music"):
            mp = P.LIB / plan["music"]["file"]
            mlen = min(plen, P.probe(mp)["sec"] - plan["music"].get("start", 0))
            a2.append(x.clip(mp.name, mp, fr(off), fr(off + mlen), fr(plan["music"].get("start", 0)), video=False))
        sfx_files = {Path(s["sfx"]["file"]).name: P.LIB / s["sfx"]["file"] for s in plan["segments"] if "sfx" in s}
        for sx in met.get("sfx", []):
            p = sfx_files.get(sx["file"])
            if p and p.exists():
                a3.append(x.clip(p.name, p, fr(off + sx["at"]), fr(off + sx["at"] + min(P.probe(p)["sec"] or 1, 4)), 0, video=False))
        titles += [{**tt, "at": off + tt["at"]} for tt in plan.get("titles", [])]

        # captions: the spoken words, three at a time, on the render's clock
        tr = json.loads(P.read_text(pdir / "transcripts.json") or "{}")
        fixes = {k.lower(): v for k, v in plan.get("caption_fixes", {}).items()}
        for i, s in enumerate(plan["segments"]):
            if s.get("type", "talk") != "talk" or s.get("clip") not in tr:
                continue
            start = off + (float(msegs[i]["start"]) if i < len(msegs) and "start" in msegs[i] else 0)
            words = [[start + w[0] - s["in"], start + min(w[1], s["out"]) - s["in"], fixes.get(w[2].strip(".,").lower(), w[2])]
                     for seg in tr[s["clip"]]["segments"] for w in seg["words"] if w[0] >= s["in"] - 0.05 and w[1] <= s["out"] + 0.05]
            words = [w for w in words if w[2].strip()]
            cues += [(c[0][0], c[-1][1], " ".join(w[2] for w in c)) for c in P.chunk_words(words)]

    markers = "".join(f'<marker><name>{escape(re.sub(r"{[^}]*}", "", tt["text"]).replace(chr(92) + "N", " "))}</name><comment>title</comment>'
                      f'<in>{fr(tt["at"])}</in><out>{fr(tt["at"] + tt["dur"])}</out></marker>' for tt in titles)
    track = lambda items: f"<track>{''.join(items)}</track>"  # noqa: E731
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4"><sequence id="seq-1">'
           f'<name>{escape(title)}</name><duration>{fr(total)}</duration><rate><timebase>{FPS}</timebase><ntsc>FALSE</ntsc></rate>{markers}'
           f'<media><video><format><samplecharacteristics><rate><timebase>{FPS}</timebase><ntsc>FALSE</ntsc></rate>'
           f'<width>{SEQ_W}</width><height>{SEQ_H}</height><pixelaspectratio>square</pixelaspectratio></samplecharacteristics></format>'
           f'{track(v1)}{track(v2)}</video><audio>{track(a1)}{track(a2)}{track(a3)}</audio></media></sequence></xmeml>\n')
    (odir / f"v{n}.premiere.xml").write_text(xml, encoding="utf-8")
    stamp = lambda s: f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d},{int(round(s % 1 * 1000)) % 1000:03d}"  # noqa: E731
    (odir / f"v{n}.captions.srt").write_text("".join(f"{k}\n{stamp(a)} --> {stamp(max(b, a + 0.2))}\n{text}\n\n"
                                                    for k, (a, b, text) in enumerate(cues, 1)), encoding="utf-8")

    # After Effects: titles / end card as text layers in a comp of the sequence's size and length, placed where the render
    # has them (shorts: titles in the top black bar, the end card centred; the SRT's captions go in the bottom bar in Premiere)
    prof = P.PR.get(edir.parent.parent.name)  # the profile's title colour and font, not one channel's
    acc = prof["accent"].lstrip("#")
    rgb = ", ".join(f"{int(acc[i:i + 2], 16) / 255:.2f}" for i in (0, 2, 4)) if re.fullmatch(r"[0-9A-Fa-f]{6}", acc) else "1, 1, 1"
    font = json.dumps(prof["title_font"].replace(" ", "") + "-Regular")  # AE wants the PostScript name
    js = [f'var comp = app.project.items.addComp({json.dumps(title + " titles")}, {SEQ_W}, {SEQ_H}, 1, {total:.2f}, {FPS});']
    for tt in titles:
        text = re.sub(r"{[^}]*}", "", tt["text"]).replace("\\N", "\r")  # a real line break: json.dumps writes it as \\r
        rot = "" if tt.get("center") else 'l.property("Rotation").setValue(-4);'
        js.append(f'(function(){{var l = comp.layers.addText({json.dumps(text)}); var d = l.property("Source Text").value; d.fontSize = {64 if tt.get("center") else 110};'
                  f' d.fillColor = [{rgb}]; d.font = {font}; l.property("Source Text").setValue(d);'
                  f' l.inPoint = {tt["at"]:.2f}; l.outPoint = {tt["at"] + tt["dur"]:.2f};'
                  f' l.property("Position").setValue([{SEQ_W / 2:.0f}, {SEQ_H / 2 if tt.get("center") else P.TITLE_Y:.0f}]);'  # top bar, like the render
                  f' {rot}'
                  f' var o = l.property("Opacity"); o.setValueAtTime({tt["at"]:.2f}, 0); o.setValueAtTime({tt["at"] + 0.15:.2f}, 100);'
                  f' o.setValueAtTime({tt["at"] + tt["dur"] - 0.25:.2f}, 100); o.setValueAtTime({tt["at"] + tt["dur"]:.2f}, 0);}})();')
    js.append("comp.openInViewer();")
    (odir / f"v{n}.titles.jsx").write_text("// AexoEdits: titles for " + title + "\n" + "\n".join(js) + "\n", encoding="utf-8")
    return {"xml": odir / f"v{n}.premiere.xml", "srt": odir / f"v{n}.captions.srt", "jsx": odir / f"v{n}.titles.jsx",
            "clips": x.n, "cues": len(cues), "sec": round(total, 2)}


def selftest():
    """Exports the newest short and the newest 16:9 long-form in the work folder into a temp folder (never next to
    the real renders, which may be open in Premiere)."""
    import tempfile, xml.dom.minidom
    found = {}
    for pf in sorted(P.ROOT.glob("*/renders/*/v*.edit.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        plan = json.loads(pf.read_text(encoding="utf-8"))
        kind = "long" if plan.get("format") == "16:9" else "short"
        edir = pf.parents[2] / "edits" / pf.parent.name
        if kind not in found and edir.is_dir() and (plan.get("sections") or plan.get("segments")):
            found[kind] = (edir.relative_to(P.ROOT), int(pf.name.split(".")[0][1:]))
    if "short" not in found:
        print("adobe selftest skipped: no rendered video in the work folder")
        return
    with tempfile.TemporaryDirectory() as tmp:
        out = export(*found["short"], out=tmp)
        xml.dom.minidom.parse(str(out["xml"]))  # well-formed
        assert out["clips"] > 0, out
        srt = out["srt"].read_text(encoding="utf-8")
        assert not srt or (srt.startswith("1\n00:") and " --> " in srt)
        assert "<width>1080</width><height>1920</height>" in out["xml"].read_text(encoding="utf-8"), "sequence must be 9:16"
        assert ", 1080, 1920, 1," in out["jsx"].read_text(encoding="utf-8"), "titles comp must be 9:16"
        if "long" in found:  # a joined long-form: its sections' clips, 16:9
            lf = export(*found["long"], out=tmp)
            assert lf["clips"] > 0 and "<width>1920</width><height>1080</height>" in lf["xml"].read_text(encoding="utf-8"), lf
            assert P.CANVAS_H == 1920, "export must reset the format"
    print("adobe selftest ok:", out["clips"], "clips,", out["cues"], "captions,", out["sec"], "s", "+ long-form" if "long" in found else "")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        selftest()
    elif len(sys.argv) == 3:
        o = export(sys.argv[1], int(sys.argv[2]))
        print(f"wrote {o['xml'].name}, {o['srt'].name}, {o['jsx'].name}: {o['clips']} clips, {o['cues']} captions, {o['sec']} s")
    else:
        print(__doc__)

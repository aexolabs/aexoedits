"""The starter pack that ships with AexoEdits: sound effects and music beds synthesised here (our own work,
released CC0), plus CC0 packs the user adds (Kenney). Nothing here needs attribution.

  venv\\Scripts\\python.exe tools\\starter.py build                     # Assets/sfx/starter + Assets/music/starter (offline)
  venv\\Scripts\\python.exe tools\\starter.py cc0 <zip> <name> <page>   # a downloaded CC0 pack -> Assets/sfx/cc0/<name>

The user's own library sits beside it and never ships (catalog.csv "ships" column).
"""
import re, sys, wave, zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import APP, WORK  # noqa: E402
ROOT = WORK
LIB = ROOT / "Assets"
OUT = LIB / "sfx" / "starter"
SR = 48000
rng = np.random.default_rng(7)  # fixed seed: the same files on every machine


def t(sec):
    return np.arange(int(sec * SR)) / SR


def env(n, attack, release, curve=3.0):
    """Rise over `attack`, fall over the rest with an exponential-ish tail."""
    x = np.linspace(0, 1, n)
    a = np.clip(x / max(attack, 1e-6), 0, 1)
    r = np.clip((1 - x) / max(release, 1e-6), 0, 1) ** curve
    return a * r


def lowpass(x, cutoff):
    """One-pole low-pass with a cutoff per sample (Hz), so sweeps are possible."""
    c = np.broadcast_to(np.asarray(cutoff, float), x.shape)
    a = 1 - np.exp(-2 * np.pi * c / SR)
    y, out = 0.0, np.empty_like(x)
    for i in range(len(x)):  # shortcut: a python loop (~0.1 s per second of sound); fine for a one-off build
        y += a[i] * (x[i] - y)
        out[i] = y
    return out


def band(x, lo, hi):
    return lowpass(x, hi) - lowpass(x, lo)


def chirp(f0, f1, sec, kind="exp"):
    n = int(sec * SR)
    f = f0 * (f1 / f0) ** np.linspace(0, 1, n) if kind == "exp" else np.linspace(f0, f1, n)
    return np.sin(2 * np.pi * np.cumsum(f) / SR)


def noise(sec):
    return rng.standard_normal(int(sec * SR))


def whoosh(sec, lo=300, hi=4000, peak=0.55):
    n = int(sec * SR)
    x = np.linspace(0, 1, n)
    sweep = lo + (hi - lo) * np.sin(np.pi * np.clip(x / (peak * 2), 0, 1) ** 1.2)
    return lowpass(noise(sec), sweep) * env(n, peak, 1 - peak, 2)


def riser(sec):
    n = int(sec * SR)
    x = np.linspace(0, 1, n)
    return (0.6 * chirp(120, 1600, sec) * x ** 2 + 0.5 * lowpass(noise(sec), 200 + 7000 * x ** 2) * x ** 1.5) * env(n, 0.97, 0.03, 1)


def impact(sec, f0=70, f1=32, click=0.5):
    n = int(sec * SR)
    body = chirp(f0, f1, sec) * env(n, 0.002, 0.998, 6)
    snap = lowpass(noise(sec), 3000) * env(n, 0.001, 0.04, 2) * click
    return body + snap


def pop(f0=420, f1=980, sec=0.09):
    n = int(sec * SR)
    return chirp(f0, f1, sec) * env(n, 0.03, 0.97, 4)


def click(sec=0.03, lo=1500, hi=6000):
    n = int(sec * SR)
    return band(noise(sec), lo, hi) * env(n, 0.01, 0.99, 8) * 3


def ding(freqs=(880, 1320), sec=0.9):
    n = int(sec * SR)
    return sum(np.sin(2 * np.pi * f * t(sec)) / (k + 1) for k, f in enumerate(freqs)) * env(n, 0.005, 0.995, 5)


def sparkle(sec=1.2, notes=7):
    n = int(sec * SR)
    out = np.zeros(n)
    for k in range(notes):
        at = int(k / notes * n * 0.7)
        f = rng.choice([2093, 2349, 2637, 3136, 3520, 4186])
        m = min(n - at, int(0.35 * SR))
        out[at:at + m] += np.sin(2 * np.pi * f * t(m / SR)) * env(m, 0.01, 0.99, 6) * 0.5
    return out


def glitch(sec=0.5):
    out = []
    while sum(map(len, out)) < sec * SR:
        m = int(rng.uniform(0.01, 0.06) * SR)
        kind = rng.integers(3)
        seg = (np.sign(np.sin(2 * np.pi * rng.uniform(80, 900) * t(m / SR))) if kind == 0 else
               noise(m / SR) * 0.6 if kind == 1 else np.zeros(m))
        out.append(seg)
    return np.concatenate(out)[:int(sec * SR)]


def drop(sec=1.4):
    n = int(sec * SR)
    return np.tanh(2.5 * chirp(140, 38, sec)) * env(n, 0.01, 0.99, 2)


def tape_stop(sec=0.8):
    n = int(sec * SR)
    f = 330 * (1 - np.linspace(0, 1, n)) ** 2 + 20
    return np.tanh(2 * np.sin(2 * np.pi * np.cumsum(f) / SR)) * env(n, 0.01, 0.99, 1)


def reverse_swell(sec=1.6):
    return impact(sec, 90, 40, 0.8)[::-1] * 0.8 + whoosh(sec, 200, 6000, 0.95)[::] * 0.5


def thud(sec=0.35):
    return impact(sec, 110, 55, 0.2)


def swipe(sec=0.22):
    return whoosh(sec, 800, 7000, 0.4)


def camera(sec=0.25):
    a, b = click(0.03, 800, 5000), click(0.05, 400, 3000)
    out = np.zeros(int(sec * SR))
    out[:len(a)] += a
    out[int(0.09 * SR):int(0.09 * SR) + len(b)] += b
    return out


def typewriter(sec=1.2, keys=9):
    out = np.zeros(int(sec * SR))
    for k in range(keys):
        c = click(0.02, 1200, 5000)
        at = int((k / keys + rng.uniform(0, 0.04)) * sec * SR * 0.9)
        out[at:at + len(c)] += c
    return out


def beep(sec=0.6):
    return np.sin(2 * np.pi * 1000 * t(sec)) * env(int(sec * SR), 0.01, 0.02, 1)


# name -> (category, sound, description words used as tags)
SOUNDS = {
    "whoosh-short": ("whooshes", lambda: whoosh(0.45), "whoosh swoosh fast transition"),
    "whoosh-long": ("whooshes", lambda: whoosh(1.1, 200, 3000), "whoosh swoosh slow wind transition"),
    "whoosh-airy": ("whooshes", lambda: whoosh(0.8, 1200, 9000, 0.4), "whoosh air breath light"),
    "swipe": ("whooshes", swipe, "swipe whip pan quick"),
    "riser-2s": ("risers", lambda: riser(2), "riser build up tension"),
    "riser-4s": ("risers", lambda: riser(4), "riser long build up tension"),
    "reverse-swell": ("risers", reverse_swell, "reverse swell suck in"),
    "impact-boom": ("impacts", lambda: impact(1.8), "impact boom hit cinematic low"),
    "impact-punch": ("impacts", lambda: impact(0.6, 140, 60, 1.0), "impact punch hit"),
    "thud": ("impacts", thud, "thud knock soft hit"),
    "bass-drop": ("impacts", drop, "bass drop sub boom"),
    "pop": ("pops", pop, "pop bubble ui"),
    "pop-low": ("pops", lambda: pop(220, 520, 0.11), "pop low bubble"),
    "pop-high": ("pops", lambda: pop(700, 1600, 0.07), "pop high bubble"),
    "click": ("clicks", click, "click ui tap"),
    "click-soft": ("clicks", lambda: click(0.04, 600, 2500) * 0.7, "click soft tap"),
    "camera-shutter": ("clicks", camera, "camera shutter photo snap"),
    "typewriter": ("clicks", typewriter, "typewriter typing keys text"),
    "ding": ("notifications", ding, "ding notification chime bell"),
    "ding-double": ("notifications", lambda: np.concatenate([ding((988, 1480), 0.25), ding((1319, 1976), 0.9)]), "ding notification double chime"),
    "sparkle": ("shine", sparkle, "sparkle shine twinkle magic"),
    "glitch": ("glitch", glitch, "glitch digital error stutter"),
    "tape-stop": ("glitch", tape_stop, "tape stop slow down record scratch"),
    "beep-censor": ("misc", beep, "beep censor bleep"),
}


def write(path, x):
    x = np.asarray(x, float)
    x = x / (np.abs(x).max() or 1) * 0.89  # peak -1 dBFS
    fade = min(len(x), int(0.004 * SR))
    x[-fade:] *= np.linspace(1, 0, fade)
    pcm = (np.repeat(x[:, None], 2, 1) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def build():
    for name, (cat, make, _) in SOUNDS.items():
        write(OUT / cat / f"{name}.wav", make())
    (OUT / "LICENSE.txt").write_text(LICENSE_TEXT, encoding="utf-8")
    print(f"{len(SOUNDS)} starter sounds -> {OUT.relative_to(ROOT)}")


# ---------------------------------------------------------------- music beds (synthesised, ours, CC0)

NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
NAMES = {0: "C", 1: "C#", 2: "D", 3: "Eb", 4: "E", 5: "F", 6: "F#", 7: "G", 8: "Ab", 9: "A", 10: "Bb", 11: "B"}


def hz(name, octave=4):
    """'A' 4 -> 440 Hz; 'Bb' / 'F#' work too."""
    n = NOTE[name[0]] + (name[1:] == "#") - (name[1:] == "b")
    return 440.0 * 2 ** ((n - 9) / 12 + (octave - 4))


def chord(name):
    """'Am' / 'F' / 'G7' -> note names with octaves (a triad on the root, minor when 'm')."""
    root = name[:2] if name[1:2] in ("#", "b") else name[0]
    r = NOTE[root[0]] + (root[1:] == "#") - (root[1:] == "b")
    steps = [0, 3 if name[len(root):].startswith("m") else 4, 7] + ([10] if name.endswith("7") else [])
    return [(NAMES[(r + k) % 12], 4 + (r + k) // 12) for k in steps]


def tone(f, sec, harmonics=(1,), decay=0.0, attack=0.005):
    x = t(sec)
    w = sum(np.sin(2 * np.pi * f * k * x + k) / k ** 1.3 for k in harmonics)
    e = np.minimum(1, x / attack) * (np.exp(-decay * x) if decay else 1)
    return w * e * env(len(x), 0.001, 0.05, 1)


def add(buf, x, at, gain=1.0):
    i = int(at * SR)
    if i < len(buf):
        m = min(len(x), len(buf) - i)
        buf[i:i + m] += x[:m] * gain


def drums(buf, bpm, bars, kind):
    beat = 60 / bpm
    kick = impact(0.35, 120, 45, 0.15)
    snare = band(noise(0.2), 180, 5000) * env(int(0.2 * SR), 0.005, 0.995, 6) + 0.3 * tone(190, 0.2, decay=25)
    hat = band(noise(0.05), 6000, 16000) * env(int(0.05 * SR), 0.01, 0.99, 6) * 2.5
    swing = 0.03 if kind == "lofi" else 0
    for b in range(bars * 4):
        at = b * beat
        if kind == "four" or b % 4 in (0, 2) or (kind == "lofi" and b % 8 == 7):
            add(buf, kick, at, 0.9)
        if b % 4 in (1, 3):
            add(buf, snare, at + swing, 0.45)
        add(buf, hat, at, 0.25)
        add(buf, hat, at + beat / 2 + swing, 0.18)


def bed(bpm, prog, bars, style):
    """One music bed: chords (pads or keys), bass on the root, drums, an arpeggio on the upbeat one."""
    beat, n = 60 / bpm, int(bars * 4 * 60 / bpm * SR)
    buf = np.zeros(n)
    for b in range(bars):
        notes = chord(prog[b % len(prog)])
        at, bar = b * 4 * beat, 4 * beat
        if style in ("ambient", "cinematic"):
            for nm, o in notes:
                add(buf, tone(hz(nm, o - 1 if style == "cinematic" else o), bar * 1.05, (1, 2, 3), attack=bar * 0.4), at, 0.16)
        else:  # keys: two stabs per bar
            for k in (0, 2.5 if style == "lofi" else 2):
                for nm, o in notes:
                    add(buf, tone(hz(nm, o), beat * 1.5, (1, 2, 4), decay=2.2), at + k * beat, 0.14)
        root = notes[0]
        add(buf, tone(hz(root[0], 2), bar * 0.95, (1, 2), decay=0 if style == "ambient" else 0.6), at, 0.2 if style == "ambient" else 0.35)
        if style == "upbeat":
            for k in range(8):
                nm, o = notes[k % len(notes)]
                add(buf, tone(hz(nm, o + 1), beat * 0.45, (1, 3), decay=9), at + k * beat / 2, 0.09)
        if style == "cinematic" and b % 2 == 1:
            add(buf, impact(1.6, 60, 30, 0.3), at, 0.5)
    if style in ("lofi", "upbeat", "chill"):
        drums(buf, bpm, bars, "four" if style == "upbeat" else "lofi")
    if style == "lofi":  # a rolled-off top and soft hiss
        buf = lowpass(buf, 5200) + 0.004 * lowpass(noise(n / SR), 3000)
    fade = int(1.5 * SR)
    buf[-fade:] *= np.linspace(1, 0, fade)
    return buf


MUSIC = {  # name -> (bpm, chords, bars, style, tags)
    "lofi-sunday": (82, ["F", "Em", "Dm", "C"], 32, "lofi", "lofi chill hip hop relaxed coffee"),
    "upbeat-road": (118, ["C", "G", "Am", "F"], 48, "upbeat", "upbeat happy energetic travel pop"),
    "chill-walk": (96, ["Am", "F", "C", "G"], 36, "chill", "chill easy walking light"),
    "ambient-drift": (70, ["C", "Am", "F", "G"], 24, "ambient", "ambient calm pad soft background"),
    "cinematic-rise": (90, ["Am", "F", "C", "G"], 32, "cinematic", "cinematic epic dramatic trailer"),
}
LICENSE_TEXT = ("These files were synthesised by AexoEdits (tools/starter.py). They are released under CC0 1.0:\n"
                "use them anywhere, for anything, with no attribution. https://creativecommons.org/publicdomain/zero/1.0/\n")


def build_music():
    import shutil, subprocess
    out = LIB / "music" / "starter"
    out.mkdir(parents=True, exist_ok=True)
    ff = shutil.which("ffmpeg")
    for name, (bpm, prog, bars, style, _) in MUSIC.items():
        wav = out / f"{name}.wav"
        write(wav, bed(bpm, prog, bars, style))
        if ff:  # mp3 keeps the pack small
            subprocess.run([ff, "-v", "error", "-y", "-i", str(wav), "-b:a", "192k", str(wav.with_suffix(".mp3"))], check=True)
            wav.unlink()
    (out / "LICENSE.txt").write_text(LICENSE_TEXT, encoding="utf-8")
    print(f"{len(MUSIC)} music beds -> {out.relative_to(ROOT)}")


def add_cc0(zip_path, name, page, license="CC0 1.0 (public domain)"):
    """Unpack a CC0 pack the user downloaded (e.g. Kenney) into Assets/sfx/cc0/<name>, with its licence beside it.
    Audio files only; nothing may land outside that folder."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", name):
        raise SystemExit("name: lowercase letters, numbers and dashes")
    dest = (LIB / "sfx" / "cc0" / name).resolve()
    n = 0
    with zipfile.ZipFile(zip_path) as z:
        for m in z.infolist():
            p = (dest / m.filename).resolve()
            if m.is_dir() or not p.is_relative_to(dest) or p.suffix.lower() not in (".ogg", ".wav", ".mp3", ".flac"):
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(z.read(m))
            n += 1
    (dest / "LICENSE.txt").write_text(f"{name}: {license}\nSource: {page}\n", encoding="utf-8")
    print(f"{n} sounds -> {dest.relative_to(ROOT)}")


# open-licence fonts that ship (each folder carries its licence file); Manrope / Open Sans join once their OFL file is in
SHIP_FONTS = ["Archivo", "Permanent_Marker", "Nunito", "Playfair_Display"]


def pack(out=None):
    """The release's starter pack: every catalog row marked ships (our sounds + music, CC0 packs) and the open fonts,
    each with its licence file. Nothing from the user's own library can get in: the catalog's ships flag decides."""
    import csv
    out = Path(out or APP / "dist" / "AexoEdits-starter-pack.zip")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(LIB / "catalog.csv", encoding="utf-8") as f:
        files = [LIB / r["path"] for r in csv.DictReader(f) if r.get("ships") == "True"]
    files += {q / "LICENSE.txt" for p in files for q in p.parents if q.is_relative_to(LIB) and (q / "LICENSE.txt").is_file()}
    for fam in SHIP_FONTS:
        d = LIB / "fonts" / fam
        if not any(d.glob("*OFL*")) and not (d / "LICENSE.txt").is_file():
            raise SystemExit(f"font {fam} has no licence file: not shipped")
        files += [p for p in d.rglob("*") if p.is_file() and p.suffix.lower() in (".ttf", ".otf", ".txt")]
    files = sorted({p.resolve() for p in files if p.is_file()})
    assert all(p.is_relative_to(LIB.resolve()) for p in files)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, "Assets/" + p.relative_to(LIB.resolve()).as_posix())
    print(f"{len(files)} files, {out.stat().st_size / 1e6:.1f} MB -> {out}")
    return out


def selftest():
    for name, (cat, make, _) in SOUNDS.items():
        x = np.asarray(make(), float)
        assert len(x) > 0.02 * SR and np.isfinite(x).all() and np.abs(x).max() > 0, name
    assert all(k.isascii() and " " not in k for k in SOUNDS)
    assert abs(hz("A") - 440) < 1e-9 and abs(hz("C", 4) - 261.63) < 0.01
    assert chord("Am") == [("A", 4), ("C", 5), ("E", 5)] and chord("C") == [("C", 4), ("E", 4), ("G", 4)]
    assert chord("Em") == [("E", 4), ("G", 4), ("B", 4)] and chord("Bb") == [("Bb", 4), ("D", 5), ("F", 5)]
    x = bed(120, ["C", "G"], 2, "upbeat")
    assert len(x) == int(8 * 0.5 * SR) and np.isfinite(x).all() and np.abs(x).max() > 0
    print("starter selftest ok")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "test"
    if cmd == "cc0" and len(sys.argv) == 5:  # cc0 <zip> <name> <source page>
        add_cc0(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        {"build": lambda: (build(), build_music()), "sounds": build, "music": build_music, "pack": pack, "test": selftest}[cmd]()

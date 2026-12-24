#!/usr/bin/env python3
"""Render a vertical Short from an edit plan (plan.json): shots from the raw footage, narration, captions,
stickers, transitions, filters, face mosaic, original sound where people talk, music ducked under every voice.

Usage (from the project folder):
  python3 <skill>/scripts/render.py plan.json out/short.mp4             # full 1080x1920
  python3 <skill>/scripts/render.py plan.json out/preview.mp4 --preview # half size, fast
  python3 <skill>/scripts/render.py plan.json out/board.jpg --storyboard # one captioned frame per shot
  python3 <skill>/scripts/render.py plan.json out/web --web             # stills + overlays for player/index.html
  python3 <skill>/scripts/render.py plan.json out/line03.mp4 --preview --shots 2-4  # just around line 3 (lines.py preview)

Writes out/short.mp4, out/short.srt (captions) and out/short.timing.json (read by check.py).
The plan format is references/PLAN.md.
"""
import argparse, atexit, concurrent.futures.process, json, math, multiprocessing, os, re, shutil, subprocess, sys, tempfile, zlib
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from scipy.signal import butter, sosfilt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HERE, SR, probe, resolve, sdr_vf  # noqa: E402
import bgm as bgmlib  # noqa: E402
import cover as coverlib  # noqa: E402
import fonts as fontlib  # noqa: E402
import grade as gradelib  # noqa: E402
import sfx as sfxlib  # noqa: E402
import tts  # noqa: E402
import voicefx  # noqa: E402

W0, H0 = 1080, 1920


# ============================== plan ==============================
def load_plan(path):
    plan = json.load(open(path))
    base = os.path.dirname(os.path.abspath(path))
    d = plan
    d.setdefault("size", [W0, H0]); d.setdefault("fps", 30)
    d.setdefault("style", "pop"); d.setdefault("accent", "#ffd640")
    d.setdefault("filter", "none"); d.setdefault("blur_faces", False); d.setdefault("font", "pretendard"); d.setdefault("title_font", d["font"])
    d["voice"] = tts.resolve(d.get("voice") or {})  # a preset id in name ("adam") → its engine / name / speed / pitch
    d["voice"].setdefault("lead", 0.12)
    d.setdefault("music", {"engine": "procedural"})
    if "music_db" not in d: d.setdefault("music_under", 9)  # measured against the voice (mix_audio)
    d.setdefault("beat_sync", False); d.setdefault("cap_y", 0.69)
    return plan, base


def two_lines(text, style):
    """A long one-line caption (written for the narrow `bar` letters) breaks at the space nearest its middle in the wider looks."""
    bare = text.replace("[", "").replace("]", "")
    if style == "bar" or "\n" in text or len(bare) <= 16: return text
    at = [i for i, c in enumerate(text) if c == " " and text[:i].count("[") == text[:i].count("]")]
    if not at: return text
    i = min(at, key=lambda i: abs(i - len(text) / 2)); return text[:i] + "\n" + text[i + 1:]


def cap_beats(s, d, lead):
    """A shot's captions as beats [{text, at, until, style, size, y}]: `caps` (several, timed) or the one `cap`."""
    if s.get("caps"):
        c = [dict(x) for x in s["caps"]]
        for k, x in enumerate(c):
            x.setdefault("at", 0.0); x.setdefault("until", c[k + 1].get("at", d) if k + 1 < len(c) else d)
            x["until"] = min(x["until"], d)
    elif s.get("cap"): c = [{"text": s["cap"], "at": max(0.0, s.get("say_at", lead) - 0.05), "until": d}]
    else: return []
    for x in c:
        x.setdefault("style", s.get("style")); x.setdefault("font", s.get("font")); x.setdefault("size", s.get("cap_size")); x.setdefault("y", s.get("cap_y")); x.setdefault("tag", s.get("tag"))
    return c


def join_loop(plan, base, tl, W, H):
    """`loop: true` with `join: true` on the last shot: that shot is the seconds just before shot 1 in the same clip, in the
    same framing and grade, so the film's end runs into its start as one continuous take."""
    a, z = plan["shots"][0], plan["shots"][-1]
    if not (plan.get("loop") and z.get("join")): return
    d = tl[-1][1]; rate = a.get("rate", 1.0); t_in = a.get("in", 0.0) - d * rate
    if t_in < 0: raise SystemExit(f"join: shot 1 starts {a.get('in', 0)}s into its clip, the last shot needs {d * rate:.1f}s before it")
    first = Shot(a, base, plan, W, H, tl[0][1], plan["fps"]).load(0.0)
    z.update({"src": a["src"], "in": t_in, "rate": rate, "grade": a.get("grade", "auto") if first.table is not None else first.gamma, "filter": first.filter,
              "zoom": [first.z0, first.z0], "focus": first.f0, "focus_end": first.f0})


def hexrgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ============================== audio: voice ==============================
def load_audio(path, mono=True):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1" if mono else "2", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.float32)
    return a if mono else a.reshape(-1, 2)


def narration(plan, base):
    """One trimmed mono clip per shot (None where the shot has no line). Lines are cached per voice + words + seed in
    <project>/cache/voice/, so changing one line re-speaks only that line."""
    v = plan["voice"]; out = [None] * len(plan["shots"]); items = []
    for i, s in enumerate(plan["shots"]):
        if s.get("say_file"):
            out[i] = tts.trim(load_audio(resolve(base, s["say_file"]))); continue
        if not s.get("say"): continue
        sv = tts.resolve(s["say_voice"], v) if s.get("say_voice") else dict(v)  # a second voice for a punchline
        if "say_speed" in s: sv["speed"] = s["say_speed"]
        if "say_pitch" in s: sv["pitch"] = s["say_pitch"]
        sv.pop("lead", None)
        items.append((i, (sv, s["say"], s.get("say_seed", 0))))
    for (i, _), x in zip(items, tts.lines([it for _, it in items], os.path.join(base, "cache", "voice"))):
        out[i] = x
    return out


# ============================== timing ==============================
def timeline(plan, voices):
    v = plan["voice"]; bpm = plan["music"].get("bpm", 100)
    grid = 60.0 / bpm * plan.get("beat_div", 1)
    t = 0.0; tl = []
    for s, vo in zip(plan["shots"], voices):
        vd = len(vo) / SR if vo is not None else 0
        more = voicefx.extra(s.get("voice_fx"), vd or (s["out"] - s.get("in", 0)) / s.get("rate", 1.0)) if s.get("voice_fx") else 0  # a melting voice takes longer
        if vo is not None: vd += more
        d = max(s.get("min", 1.2), vd + s.get("say_at", v["lead"]) + s.get("tail", 0.28) if vo is not None else 0)
        if s.get("speech"):
            d = max(d, (s["out"] - s.get("in", 0)) / s.get("rate", 1.0) + (more if vo is None else 0))
        if "len" in s: d = max(d, s["len"])
        end = t + d
        if plan["beat_sync"]:
            end = math.ceil((end - 0.02) / grid) * grid
        tl.append((t, end - t)); t = end
    return tl


# ============================== audio: mix ==============================
def whoosh(dur=0.34, seed=1):
    rng = np.random.default_rng(seed); n = int(dur * SR); t = np.arange(n) / SR
    x = rng.standard_normal(n); fc = 300 + 5200 * np.sin(np.pi * t / dur) ** 2
    a = np.exp(-2 * np.pi * fc / SR); y = np.zeros(n); s = 0.0
    for i in range(n):
        s = a[i] * s + (1 - a[i]) * x[i]; y[i] = s
    return (y * np.sin(np.pi * t / dur) ** 1.5 * 0.5).astype(np.float32)


def pop_sfx(f0=900):
    n = int(0.12 * SR); t = np.arange(n) / SR
    f = f0 * np.exp(-t * 18) + f0 * 0.42
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 30) * 0.6).astype(np.float32)


def shimmer():
    n = int(0.5 * SR); t = np.arange(n) / SR; y = np.zeros(n)
    for k, f in enumerate([1568, 2093, 2637, 3136]):
        tt = np.clip(t - k * 0.05, 0, None)
        y += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 9) * (t >= k * 0.05)
    return (y * 0.12).astype(np.float32)


def orig_audio(src, t_in, dur, rate):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t_in:.3f}", "-t", f"{dur * rate:.3f}", "-i", src, "-vn",
                          "-af", (f"atempo={rate}," if abs(rate - 1) > 1e-3 and 0.5 <= rate <= 2 else "") + "highpass=f=80",
                          "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32)


def live_voice(s, base, plan, d, parts=False):
    """A shot's own sound for d seconds: people talking are cleaned (`clean`, voicefx.py) and may carry a `voice_fx`; a
    sound kept for itself (`orig` without `speech`: a sizzle, a scrape) is only levelled."""
    src = resolve(base, s["src"]); t_in, rate = s.get("in", 0), s.get("rate", 1.0); fx = s.get("voice_fx") if s.get("speech") else None
    n = int(d * SR)
    if fx: n = min(n, int((s["out"] - t_in) / rate * SR))  # the words only: the effect may stretch them over the rest of the shot
    strength = float(s.get("clean", plan.get("clean", 1.0))) if s.get("speech") else 0.0
    if strength > 0:
        lead = min(t_in / rate, voicefx.CONTEXT); ctx = orig_audio(src, t_in - lead * rate, n / SR + lead + voicefx.CONTEXT, rate); i0 = int(lead * SR)
        raw = voicefx.fit(ctx[i0:i0 + n], n); a = voicefx.clean(ctx, i0, n, strength)
    else:
        raw = orig_audio(src, t_in, n / SR, rate); a = raw / (np.abs(raw).max() + 1e-9) * 0.9 if len(raw) else raw
    k = min(len(a), int(0.03 * SR)); a = a.copy(); a[:k] *= np.linspace(0, 1, k); a[len(a) - k:] *= np.linspace(1, 0, k)
    out = voicefx.apply(a, fx) if fx else a
    return (raw, a, out) if parts else out


def loop_to(x, n, xf=1.0):
    """Repeat x to n samples, joining each repeat with an equal-power crossfade of xf seconds."""
    if len(x) >= n: return x[:n].copy()
    k = min(int(xf * SR), len(x) // 3)
    if k < 2: return np.resize(x, (n,) + x.shape[1:])
    a = np.sqrt(np.linspace(0, 1, k))[:, None]
    out = x.copy()
    while len(out) < n:
        out = np.concatenate([out[:-k], out[-k:] * a[::-1] + x[:k] * a, x[k:]])
    return out[:n].copy()


def mrt2_music(plan, base, m, total):
    """Local AI music (Magenta RealTime 2) from m['prompt'], cached per prompt / seed / length.
    Give m['seconds'] (a little over the film) so re-timing the cut does not regenerate the track."""
    secs = float(m.get("seconds") or math.ceil(total + 1))
    temp, cfg = float(m.get("temperature", 1.1)), float(m.get("cfg", 2.2))
    key = zlib.crc32(f"{m['prompt']}|{m.get('seed', 7)}|{secs}|{m.get('loop_from', 0)}|{temp}|{cfg}".encode())
    path = os.path.join(base, "music", f"mrt2_{key:08x}.wav")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        cmd = [sys.executable, os.path.join(HERE, "music_gen.py"), "--prompt", m["prompt"], "--seconds", str(secs),
               "--seed", str(m.get("seed", 7)), "--temperature", str(temp), "--cfg", str(cfg), "--out", path]
        if m.get("loop_from"): cmd += ["--loop-from", str(m["loop_from"])]
        print("music: Magenta RT 2 —", m["prompt"], flush=True)
        subprocess.run(cmd, check=True)
    return path


def music_track(plan, base, total):
    m = plan["music"]
    eng = m.get("engine", "procedural")
    if m.get("file") or eng == "mrt2":
        src = resolve(base, m["file"]) if m.get("file") else mrt2_music(plan, base, m, total)
        x = load_audio(src, mono=False)
        off = int(m.get("offset", 0) * SR); k = int(0.8 * SR); n = int(total * SR)
        if plan.get("loop"):  # the last 0.8 s blends into the 0.8 s before the start: the replay carries the tune on
            off = max(off, k); pre = x[off - k:off]; x = loop_to(x[off:], n); w = np.sqrt(np.linspace(0, 1, k))[:, None]
            x[-k:] = x[-k:] * w[::-1] + pre * w
        else: x = loop_to(x[off:], n)
    elif eng == "procedural":
        x = bgmlib.make(total, m.get("bpm", 100), m.get("seed", 7), m.get("mood", "bright")).astype(np.float32)
    else:
        raise SystemExit("music: give a file (from music_gen.py, VARCO, a library), engine 'mrt2' with a prompt, or engine 'procedural'")
    f = int(m.get("fade_out", 0 if plan.get("loop") else 1.2) * SR)
    if f and len(x) > f: x[-f:] *= np.linspace(1, 0, f)[:, None]
    return x / (np.abs(x).max() + 1e-9) * 0.85


def boxed(x, k):
    """A k-long moving mean, the same as np.convolve(x, ones(k) / k, "same") but in one pass (that one took minutes on a long film)."""
    c = np.concatenate([[0.0], np.cumsum(x, dtype=np.float64)]); n = len(x); i = np.arange(n) + (k - 1) // 2 + 1
    return (c[np.minimum(i, n)] - c[np.clip(i - k, 0, n)]) / k


def mix_audio(plan, base, shots, tl, voices, work):
    total = tl[-1][0] + tl[-1][1]; n = int(total * SR) + 1
    lead = plan["voice"]["lead"]
    voice = np.zeros(n, np.float32); live = np.zeros(n, np.float32); sfx = np.zeros(n, np.float32)
    for s, (t0, d), vo in zip(shots, tl, voices):
        if vo is None: continue
        if s.get("voice_fx"): vo = voicefx.apply(vo / (np.abs(vo).max() + 1e-9) * 0.9, s["voice_fx"])
        i = int((t0 + s.get("say_at", lead)) * SR); vo = vo[: n - i]
        voice[i:i + len(vo)] += vo / (np.abs(vo).max() + 1e-9) * 0.9
    for i, (s, (t0, d)) in enumerate(zip(shots, tl)):
        vol = s.get("orig", 1.0 if s.get("speech") else 0.0)
        if vol > 0 and s.get("kind") != "photo":
            src = resolve(base, s["src"])
            if probe(src)[3]:
                a = live_voice(s, base, plan, min(d, s["freeze"]["at"]) if s.get("freeze") and not s.get("voice_fx") else d) * vol
                if len(a):
                    j = int(t0 * SR); a = a[: n - j]; live[j:j + len(a)] += a
        tr = s.get("transition", "cut" if i else "none")
        if i and tr in ("whip", "zoom", "punch", "fade"):
            w = whoosh(0.3 if tr != "fade" else 0.5, seed=i); j = int(max(0, t0 - 0.15) * SR)
            sfx[j:j + len(w)] += w[: n - j] * (0.24 if tr != "fade" else 0.1)
        if tr == "flash":
            w = shimmer(); j = int(t0 * SR); sfx[j:j + len(w)] += w[: n - j]
        for st in s.get("stickers", []):
            if st.get("sound", True):
                p = pop_sfx(700 + 300 * (zlib.crc32(st.get("kind", "").encode()) % 3)); j = int((t0 + st.get("at", 0.15)) * SR)
                sfx[j:j + len(p)] += p[: n - j] * 0.22
        for e in s.get("sfx", []):  # `end`: finish on this second instead of starting there (a riser into the cut)
            p = sfxlib.make(e["kind"]) * sfxlib.LEVEL[e["kind"]] * e.get("gain", 1.0)
            j = max(0, int((t0 + (e["end"] - len(p) / SR if "end" in e else e.get("at", 0.0))) * SR))
            p = p[: n - j]; sfx[j:j + len(p)] += p
    if plan.get("title"):
        p = pop_sfx(); j = int(0.15 * SR); sfx[j:j + len(p)] += p * 0.3
    music = music_track(plan, base, total)
    music = np.pad(music, ((0, max(0, n - len(music))), (0, 0)))[:n]
    talk = np.abs(voice) + np.abs(live)
    k = int(0.08 * SR); env = boxed(talk, k); env = np.minimum(1, env / 0.05)
    k = int(0.3 * SR); env = boxed(env, k)
    duck = 1 - plan.get("duck", 0.55) * np.clip(env, 0, 1)
    level = np.ones(n)  # a shot's `music` (0 = the music stops for the joke), 40 ms ramps
    for s, (t0, d) in zip(shots, tl): level[int(t0 * SR):int((t0 + d) * SR)] = s.get("music", 1.0)
    if level.min() < 1 or level.max() > 1:
        k = int(0.04 * SR); level = boxed(np.pad(level, (k, k), mode="edge"), k)[k:-k]
    duck = duck * level
    # what a phone plays: 250 Hz up. A bass-heavy tune measured whole reads loud and is not there on a phone
    sos = butter(4, [250, 7000], "band", fs=SR, output="sos"); on = env > 0.5
    ear = lambda x, w: 20 * math.log10(math.sqrt(float(np.mean(sosfilt(sos, x)[w] ** 2))) + 1e-9) if w.any() else -90.0
    vdb = ear(voice + live, on); here = on & (level > 0.9); here = here if here.any() else on; mdb = ear(music.mean(1) * duck, here)
    gm = 10 ** ((vdb - plan["music_under"] - mdb) / 20) if "music_under" in plan and vdb > -80 < mdb else 10 ** (plan.get("music_db", -12) / 20)
    under = vdb - mdb - 20 * math.log10(gm); hush = float(np.mean(level[: int(total * SR)] < 0.2))
    print(f"music: {under:.1f} dB under the voice on a phone, silent for {hush * 100:.0f} % of the film")
    json.dump({"music_under_db": round(under, 1), "music_silent": round(hush, 3)}, open(os.path.join(work, "mix.json"), "w"))
    mix = music * (gm * duck)[:, None] + (voice + live + sfx)[:, None]
    mix /= max(1.0, np.abs(mix).max() / 0.97)
    p = os.path.join(work, "mix.wav"); sf.write(p, mix[: int(total * SR)], SR)
    return p, total


# ============================== look ==============================
FILTERS = {  # (r, g, b gains), saturation, contrast, lift
    "none": ((1, 1, 1), 1.0, 1.0, 0.0),
    "food": ((1.05, 1.0, 0.93), 1.2, 1.06, 0.01),
    "fresh": ((1.01, 1.0, 0.985), 0.96, 1.03, 0.0),  # after `match`, on clips whose colour is already right (HDR phones)
    "bright": ((1.02, 1.01, 1.0), 1.08, 1.02, 0.04),
    "film": ((1.04, 1.0, 0.92), 0.86, 0.94, 0.06),
    "cool": ((0.95, 1.0, 1.07), 1.02, 1.04, 0.0),
    "mono": ((1, 1, 1), 0.0, 1.08, 0.02),
}


_LUTS = {}


def look(arr, name, gamma=1.0, table=None):
    """Colour look on uint8: per-channel tables (gamma, gains | contrast, lift) around an integer saturation step."""
    gains, sat, con, lift = FILTERS[name]
    key = (name, round(gamma, 3))
    if key not in _LUTS:
        v = np.arange(256, dtype=np.float32) / 255.0
        pre = np.stack([np.clip((v ** (1.0 / gamma)) * g, 0, 1) for g in gains], 1)
        post = np.clip(((v - 0.5) * con + 0.5) * (1 - lift) + lift, 0, 1)
        _LUTS[key] = ((pre * 255 + 0.5).astype(np.uint8), (post * 255 + 0.5).astype(np.uint8))
    pre, post = _LUTS[key]
    if table is not None: pre = np.stack([pre[table[:, c], c] for c in range(3)], 1)  # the clip's correction, in the same lookup
    x = np.empty_like(arr)
    for c in range(3): x[..., c] = pre[arr[..., c], c]
    if sat != 1.0:
        xi = x.astype(np.int32)  # int16 overflows: (255 - y) * 307 > 32767 turned whites black
        y = ((xi[..., 0] * 77 + xi[..., 1] * 150 + xi[..., 2] * 29) >> 8)[..., None]
        xi = y + (((xi - y) * int(sat * 256)) >> 8)
        x = np.clip(xi, 0, 255).astype(np.uint8)
    return post[x]


def auto_gamma(arr, target=0.47):
    m = float(arr.mean()) / 255.0
    return float(np.clip(math.log(max(m, 1e-3)) / math.log(target), 0.8, 1.8)) if m < target - 0.05 else 1.0


# ============================== shots ==============================
def cover(sw, sh, W, H, over=1.0):
    k = max(W / sw, H / sh) * over
    return int(round(sw * k / 2) * 2), int(round(sh * k / 2) * 2)


def ease_out(x): return 1 - (1 - x) ** 3
def smooth(x): return x * x * (3 - 2 * x)


class Shot:
    def __init__(self, s, base, plan, W, H, d, fps):
        self.s, self.W, self.H, self.d, self.fps = s, W, H, d, fps
        self.src = resolve(base, s["src"]); self.photo = s.get("kind") == "photo"
        self.rate = s.get("rate", 1.0)
        self.filter = s.get("filter", plan["filter"]); self.cover = coverlib.spec(s, plan); self.where = base; self.heads = []; self.covered = []
        self.z0, self.z1 = s.get("zoom", [1.0, 1.06]); self.f0 = s.get("focus", [0.5, 0.5]); self.f1 = s.get("focus_end", self.f0)
        self.sharpen = float(s.get("sharpen", plan.get("sharpen", 0.35)))
        self.punch = sorted(s.get("punch", []), key=lambda q: q["at"])
        self.frames = None; self.img = None; self.gamma = 1.0
        self.table = plan.get("_tables", {}).get(self.src) if s.get("grade", "auto") == "auto" else None  # grade.py: this clip matched to the film

    def load(self, extra=0.6):
        W, H = self.W, self.H
        if self.photo:
            im = ImageOps.exif_transpose(Image.open(self.src)).convert("RGB")
            over = max(self.z0, self.z1, 1.0) * 1.15
            self.img = im.resize(cover(im.width, im.height, W, H, over), Image.LANCZOS)
            sample = np.asarray(self.img.resize((64, 112)))
        else:
            sw, sh, sdur = probe(self.src)[:3]
            cw, ch = cover(sw, sh, W, H, 1.0)
            t_in = self.s.get("in", 0.0); need = (self.d + extra) * self.rate
            if t_in + self.d * self.rate > sdur + 0.05:  # stretch rather than freeze
                self.rate = max(0.5, (sdur - t_in - 0.05) / self.d); need = (self.d + extra) * self.rate
            cmd = ["ffmpeg", "-v", "error", "-ss", f"{t_in:.3f}", "-t", f"{need:.3f}", "-i", self.src,
                   "-vf", f"fps={self.fps / self.rate if self.rate < 1 else self.fps},scale={cw}:{ch}:flags=lanczos" + sdr_vf(self.src),
                   "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
            raw = subprocess.run(cmd, capture_output=True, check=True).stdout
            n = len(raw) // (cw * ch * 3)
            if n == 0: raise SystemExit(f"no frames from {self.src} at {t_in}s")
            self.frames = np.frombuffer(raw, np.uint8, n * cw * ch * 3).reshape(n, ch, cw, 3)
            self.src_fps = self.fps / self.rate if self.rate < 1 else self.fps
            sample = self.frames[len(self.frames) // 2][::16, ::16]
        g = self.s.get("grade", "auto")
        self.gamma = (1.0 if self.table is not None else auto_gamma(sample)) if g == "auto" else float(g)
        if self.cover: self.heads = coverlib.tracks([np.asarray(self.img)] * 2 if self.photo else self.frames, self.src_fps * self.rate if not self.photo else 1, self.cover.get("points"))
        return self

    def tone(self, arr, name):
        """The clip's correction (match), then the film's look."""
        return look(arr, name, self.gamma, self.table) if name != "none" or self.gamma != 1.0 or self.table is not None else arr

    def frame_no(self, tt):
        if self.photo: return 0
        if self.s.get("freeze"): tt = min(tt, self.s["freeze"]["at"])
        return min(len(self.frames) - 1, max(0, int(round(tt * self.rate * self.src_fps))))

    def source_at(self, tt, worn=False):
        """The clip's frame at tt. A mosaic is in it; an emoji is put on after the colour (base), or here with `worn`."""
        k = self.frame_no(tt); img = self.img if self.photo else Image.fromarray(self.frames[k])
        if not self.cover: return img
        c = coverlib.heads(self.cover, self.heads, k)
        if self.cover["kind"] == "mosaic": return Image.fromarray(coverlib.mosaic(np.asarray(img), c))
        return coverlib.stamp(img, self.cover, c, tt, self.where) if worn else img

    def base(self, tt, extra_zoom=1.0):
        """The shot's picture at shot time tt (tt may run past d for an overlapping transition)."""
        x = min(1.0, max(0.0, tt / self.d))
        z = (self.z0 + (self.z1 - self.z0) * smooth(x)) * extra_zoom; shake = 0.0
        for p, q in zip([{"at": 0, "zoom": 1.0}] + self.punch, self.punch):  # steps in on the word, a small overshoot
            u = tt - q["at"]
            if u < 0: break
            e = 1 - math.exp(-u * 32) * math.cos(u * 26); z *= 1 + (q.get("zoom", 1.2) / p.get("zoom", 1.2) - 1) * e
            if q.get("shake"): shake = q["shake"] * math.exp(-u * 9)
        fx = self.f0[0] + (self.f1[0] - self.f0[0]) * smooth(x); fy = self.f0[1] + (self.f1[1] - self.f0[1]) * smooth(x)
        img = self.source_at(tt); cw, ch = img.size; W, H = self.W, self.H
        k = min(cw / W, ch / H); bw, bh = W * k / z, H * k / z
        fx += shake * 0.02 * math.sin(tt * 95); fy += shake * 0.014 * math.sin(tt * 79 + 1)
        cx = min(max(fx * cw, bw / 2), cw - bw / 2); cy = min(max(fy * ch, bh / 2), ch - bh / 2)
        fr = img.resize((W, H), Image.BICUBIC, box=(cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2))
        if self.sharpen: fr = fr.filter(ImageFilter.UnsharpMask(radius=2.2 * W / W0, percent=int(self.sharpen * min(1.6, bw and W / bw) * 100), threshold=2))
        arr = np.asarray(fr)
        fz = self.s.get("freeze"); name = fz.get("filter", "mono") if fz and tt >= fz["at"] else self.filter
        arr = self.tone(arr, name); self.covered = []
        if self.cover:
            k = W / bw; c = [((x - cx + bw / 2) * k, (y - cy + bh / 2) * k, z * k) for x, y, z in coverlib.heads(self.cover, self.heads, self.frame_no(tt))]
            self.covered = [[x - z / 2, y - z / 2, x + z / 2, y + z / 2] for x, y, z in c]
            if self.cover["kind"] != "mosaic": arr = np.asarray(coverlib.stamp(Image.fromarray(arr), self.cover, c, tt, self.where))
        return arr


def web_crop(img, W, H, zmin, f0, f1):
    """Crop a still to the part base() can show (a 16:9 clip in a 9:16 Short uses a third of it) and remap the focus
    points, so the player's crop math — the same as base() — lands on the same pixels."""
    cw, ch = img.size; k = min(cw / W, ch / H)
    box, f0, f1 = [0, 0, cw, ch], list(f0), list(f1)
    for ax, (n, full) in enumerate(((cw, W * k), (ch, H * k))):
        win = full / zmin
        cs = [min(max(f[ax] * n, win / 2), n - win / 2) for f in (f0, f1)]
        lo, hi = min(cs) - win / 2, max(cs) + win / 2
        if hi - lo < full:  # never narrower than the zoom-1 window, so the cover scale stays the same
            mid = (lo + hi) / 2; lo, hi = mid - full / 2, mid + full / 2
        lo, hi = max(0, lo), min(n, hi)
        if hi - lo < full: lo, hi = (0, full) if lo == 0 else (n - full, n)
        lo, hi = int(math.floor(lo)), int(math.ceil(hi))
        for f, c in zip((f0, f1), cs): f[ax] = (c - lo) / (hi - lo)
        box[ax], box[ax + 2] = lo, hi
    return img.crop(tuple(box)), f0, f1


# ============================== transitions ==============================
TR_LEN = {"fade": 0.35, "whip": 0.26, "zoom": 0.3, "flash": 0.12, "punch": 0.28, "cut": 0.28, "none": 0}


def hblur(arr, px):
    """Horizontal motion blur: a continuous box of px pixels (running sum, edges held — no wrap, no stepping)."""
    px = int(px)
    if px < 2: return arr
    r = px // 2; w = arr.shape[1]
    x = np.pad(arr.astype(np.float32), ((0, 0), (r, px - 1 - r), (0, 0)), mode="edge")
    c = np.concatenate([np.zeros_like(x[:, :1]), np.cumsum(x, axis=1)], axis=1)
    return ((c[:, px:px + w] - c[:, :w]) / px).astype(np.uint8)


def compose(prev, cur, tr, tt, prev_tt):
    T = TR_LEN.get(tr, 0.28)
    if tt >= T or prev is None or tr in ("none",):
        return cur.base(tt)
    x = tt / T
    if tr in ("cut", "punch"):
        return cur.base(tt, 1 + 0.07 * (1 - ease_out(x)))
    if tr == "flash":
        a = cur.base(tt).astype(np.float32); return (a + (255 - a) * (1 - x) * 0.7).astype(np.uint8)
    if tr == "fade":
        a, b = prev.base(prev_tt).astype(np.float32), cur.base(tt).astype(np.float32)
        return (a * (1 - smooth(x)) + b * smooth(x)).astype(np.uint8)
    if tr == "whip":
        W = cur.W; e = smooth(x); off = int(e * W)
        a, b = prev.base(prev_tt), cur.base(tt)
        out = np.concatenate([a[:, off:], b[:, : off]], axis=1) if off else a
        return hblur(out, int(math.sin(math.pi * x) * W * 0.12))
    if tr == "zoom":
        b = cur.base(tt, 1 + 0.25 * (1 - ease_out(x))).astype(np.float32)
        if x < 0.5:
            a = prev.base(prev_tt, 1 + 0.3 * x).astype(np.float32); b = a * (1 - x * 2) + b * (x * 2)
        return b.astype(np.uint8)
    return cur.base(tt)


# ============================== captions / title / stickers ==============================
def font(weight, size): return fontlib.get("pretendard", weight, size)[0]


def parse_marked(text):
    out, cur, hi = [], "", False
    for c in text:
        if c in "[]":
            if cur: out.append((cur, hi))
            cur, hi = "", c == "["
        else: cur += c
    if cur: out.append((cur, hi))
    return out


CAP_SIZE = {"pop": 80, "box": 64, "clean": 62, "bar": 56, "pen": 84}


def mid(f): return sum(f.getbbox("가늘쏜다")[1::2]) / 2


def narrow(img, q): return img if q == 1 else img.resize((max(1, round(img.width * q)), img.height), Image.LANCZOS)


def ink_on(c): return (28, 24, 28) if 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2] > 110 else (255, 255, 255)


def bar(text, fill, ink, size, face, weight="Bold", pad=0.52, high=1.56):
    """Words on a square-cornered strip, like a label stuck on the picture. `[words]` are heavier in colour."""
    f, _ = fontlib.get(face, weight, size); q = fontlib.FONTS[face].get("squeeze", 1); parts = parse_marked(text)
    w = sum(f.getlength(t) for t, _ in parts); px = size * pad / q; H = round(size * high)
    img = Image.new("RGBA", (int(w + 2 * px), H), fill + (255,)); d = ImageDraw.Draw(img); x = px
    for t, hi in parts:
        d.text((x, H / 2 - mid(f)), t, font=f, fill=tuple(int(c * 0.25 + v * 0.6) for c, v in zip(fill, (200, 0, 90))) if hi else ink); x += f.getlength(t)
    return narrow(img, q)


def with_tag(img, tag, size, face, S):
    """The small white name above a caption (“1. 수프”). The caption itself stays where it was."""
    if not tag: return img
    t = bar(tag, (255, 255, 255), (24, 20, 24), int(size * 0.76), face, "ExtraBold", 0.4, 1.4); top = img.split()[3].point(lambda v: 255 if v > 96 else 0).getbbox()[1]
    up = max(0, t.height + int(7 * S) - top); out = Image.new("RGBA", (max(img.width, t.width), img.height + 2 * up), (0, 0, 0, 0))
    out.alpha_composite(img, ((out.width - img.width) // 2, up)); out.alpha_composite(t, ((out.width - t.width) // 2, up + top - int(7 * S) - t.height)); return out


def caption_image(text, style, accent, S=1.0, size=None, face="pretendard", tag=""):
    if tag: return with_tag(caption_image(text, style, accent, S, size, face), tag, int(min(64, size or CAP_SIZE[style]) * S), face, S)
    q = fontlib.FONTS[face].get("squeeze", 1); size = int((size or CAP_SIZE[style]) * S)
    if style == "bar":
        rows = [bar(l, accent, ink_on(accent), size, face) for l in text.split("\n")]; W = max(r.width for r in rows)
        if W > 860 * S and size > 36 * S: return caption_image(text, style, accent, S, size / S - 3, face)
        img = Image.new("RGBA", (W, sum(r.height for r in rows)), (0, 0, 0, 0)); y = 0
        for r in rows: img.alpha_composite(r, ((W - r.width) // 2, y)); y += r.height
        return img
    weight = {"pop": "ExtraBold", "box": "Bold", "clean": "Bold", "pen": "Bold"}[style]
    f, dy = fontlib.get(face, weight, size); lines = text.split("\n")
    meas = ImageDraw.Draw(Image.new("L", (1, 1)))
    lw = [sum(meas.textlength(t, font=f) for t, _ in parse_marked(l)) for l in lines]
    if max(lw) * q > (770 if style == "box" else 820) * S and size > 36 * S:
        return caption_image(text, style, accent, S, size / S - 4, face)
    stroke = {"pop": int(10 * S), "box": 0, "clean": int(5 * S), "pen": 0}[style]
    pad_x, pad_y = (int(30 * S), int(14 * S)) if style == "box" else (stroke + int(24 * S), stroke + int(16 * S)); pad_x = int(pad_x / q)
    tall = fontlib.FONTS[face].get("line", 1) - 1  # handwriting hangs lower
    lh = int(size * (1.42 if style == "box" else 1.22) * (1 + tall)); pad_y += int(tall * size / 2)
    W = int(max(lw)) + 2 * pad_x + int(20 * S); H = lh * len(lines) + 2 * pad_y
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(img), ImageDraw.Draw(sh)
    for li, l in enumerate(lines):
        x = (W - lw[li]) / 2; y = pad_y + li * lh
        if style == "box":
            r = (x - pad_x * 0.8, y - size * 0.12, x + lw[li] + pad_x * 0.8, y + size * (1.22 + tall * 0.7))
            ds.rounded_rectangle((r[0] + 3 * S, r[1] + 6 * S, r[2] + 3 * S, r[3] + 6 * S), radius=int(18 * S), fill=(0, 0, 0, 90))
            d.rounded_rectangle(r, radius=int(18 * S), fill=(255, 255, 255, 240))
        for t, hi in parse_marked(l):
            if style == "pop":
                ds.text((x + 4 * S, y + dy + 8 * S), t, font=f, fill=(0, 0, 0, 150), stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
                d.text((x, y + dy), t, font=f, fill=accent if hi else (255, 255, 255), stroke_width=stroke, stroke_fill=(24, 22, 28))
            elif style == "box":
                d.text((x, y + dy), t, font=f, fill=tuple(int(c * 0.72) for c in accent) if hi else (28, 26, 32))
                if hi:
                    tw = d.textlength(t, font=f); d.rectangle((x, y + size * (1.02 + tall * 0.7), x + tw, y + size * (1.1 + tall * 0.7)), fill=accent)
            elif style == "pen":  # written straight on the photo, with a thin edge so it reads on any picture
                light = 0.3 * accent[0] + 0.59 * accent[1] + 0.11 * accent[2] > 150; edge = (44, 36, 44) if light else accent if hi else (255, 255, 255)
                ds.text((x, y + dy + 3 * S), t, font=f, fill=(0, 0, 0, 110), stroke_width=int(4 * S), stroke_fill=(0, 0, 0, 110)); d.text((x, y + dy), t, font=f, fill=(255, 255, 255) if hi else accent, stroke_width=max(1, round(4 * S)), stroke_fill=edge)
            else:
                ds.text((x, y + dy + 4 * S), t, font=f, fill=(0, 0, 0, 200), stroke_width=stroke + int(9 * S), stroke_fill=(0, 0, 0, 200))
                d.text((x, y + dy), t, font=f, fill=(255, 255, 255), stroke_width=stroke, stroke_fill=(20, 20, 24))
                if hi:
                    tw = d.textlength(t, font=f); d.rounded_rectangle((x, y + size * 1.08, x + tw, y + size * 1.18), radius=int(3 * S), fill=accent)
            x += d.textlength(t, font=f)
    sh = sh.filter(ImageFilter.GaussianBlur((3 if style == "pen" else 6) * S))
    return narrow(Image.alpha_composite(sh, img), q)


def menu_title(title, S=1.0, face="thin", brackets=True):
    """A shop-sign title: the place on a pastel strip, the name in tall thin letters in [ ], the dish between two stars."""
    f0 = fontlib.FONTS[face]; q = f0.get("squeeze", 1); label = "slim" if q != 1 else face; lines = title["text"].replace("[", "").replace("]", "").split("\n"); size = int(title.get("size", 186) * S)
    if brackets and len(lines) == 1: lines = [f"[{lines[0]}]"]
    gap = 0.16  # between letters, in em
    while True:
        f, _ = fontlib.get(face, "Bold", size); ws = [sum(f.getlength(c) for c in l) + (len(l) - 1) * size * gap for l in lines]
        if max(ws) * q <= 860 * S or size < 60 * S: break
        size -= int(6 * S) or 1
    lh = round(size * 1.16 * f0.get("line", 1)); W = int(max(ws) + size * 0.4)
    img = Image.new("RGBA", (W, lh * len(lines) + size // 3), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        x = (W - ws[i]) / 2; y = size // 6 + lh * (i + 0.5) - mid(f)
        for c in l: d.text((x, y), c, font=f, fill=(255, 255, 255)); x += f.getlength(c) + size * gap
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0)); sh.paste((0, 0, 0, 255), (0, 0), img.split()[3]); sh = Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16 * S)), sh.filter(ImageFilter.GaussianBlur(5 * S))); sh.alpha_composite(img); body = narrow(sh, q)  # thin letters need the dark halo
    kc = hexrgb(title.get("kicker_color", "#c8f1f8")); sc = hexrgb(title.get("sub_color", "#4a2c2a"))
    parts = [bar(title["kicker"], kc, ink_on(kc), int(60 * S), label)] if title.get("kicker") else []
    parts.append(body)
    if title.get("sub"): parts.append(bar(f"★ {title['sub']} ★", sc, hexrgb(title["sub_ink"]) if title.get("sub_ink") else (kc if ink_on(sc)[0] == 255 else ink_on(sc)), int(54 * S), label))
    out = Image.new("RGBA", (max(p.width for p in parts), sum(p.height for p in parts)), (0, 0, 0, 0)); y = 0
    for p in parts: out.alpha_composite(p, ((out.width - p.width) // 2, y)); y += p.height
    return out


def title_image(title, accent, S=1.0, face="pretendard", look="pop"):
    if look == "menu": return menu_title(title, S, face, title.get("brackets", True))
    size = int(title.get("size", 118) * S); fk = font("Bold", int(52 * S)); ft, dy = fontlib.get(face, "Black", size)
    kicker = title.get("kicker", ""); lines = title["text"].split("\n")
    meas = ImageDraw.Draw(Image.new("L", (1, 1)))
    kw = meas.textlength(kicker, font=fk) if kicker else 0
    tw = max(sum(meas.textlength(t, font=ft) for t, _ in parse_marked(l)) for l in lines)
    W = int(max(kw + 80 * S, tw) + 60 * S); lh = int(size * 1.2 * fontlib.FONTS[face].get("line", 1)); top = int(110 * S) if kicker else int(10 * S)
    H = top + lh * len(lines) + int(60 * S)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    kc = hexrgb(title.get("kicker_color", "#76d6a8"))
    if kicker:
        px = (W - kw - 64 * S) / 2
        d.rounded_rectangle((px, 10 * S, px + kw + 64 * S, 92 * S), radius=int(41 * S), fill=kc + (255,))
        d.text((px + 32 * S, 22 * S), kicker, font=fk, fill=tuple(int(c * 0.18) for c in kc))
    for i, l in enumerate(lines):
        lwid = sum(d.textlength(t, font=ft) for t, _ in parse_marked(l)); x = (W - lwid) / 2; y = top + i * lh
        for t, hi in parse_marked(l):
            d.text((x, y + dy), t, font=ft, fill=accent if hi else (255, 255, 255), stroke_width=int(14 * S), stroke_fill=(24, 22, 28))
            x += d.textlength(t, font=ft)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0)); sh.paste((0, 0, 0, 140), (0, 0), img.split()[3])
    sh = sh.filter(ImageFilter.GaussianBlur(10 * S))
    out = Image.new("RGBA", (W, H + int(12 * S)), (0, 0, 0, 0)); out.alpha_composite(sh, (int(4 * S), int(10 * S))); out.alpha_composite(img)
    return out


def star_poly(cx, cy, r_out, r_in, n, rot=-90):
    pts = []
    for i in range(n * 2):
        r = r_out if i % 2 == 0 else r_in; a = math.radians(rot + i * 180 / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


CUTE = ("ribbon", "flower", "smile", "cherry", "crown")  # soft shapes with a white die-cut edge


def cute(kind, n, col):
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(img); c = col + (255,); deep = tuple(int(v * 0.8) for v in col) + (255,); ink = (70, 48, 56, 255)
    P = lambda q: [(x * n, y * n) for x, y in q]
    disc = lambda x, y, r, f: d.ellipse(((x - r) * n, (y - r) * n, (x + r) * n, (y + r) * n), fill=f)
    def soft(q, f, w=0.05): d.polygon(P(q), fill=f); d.line(P(q + q[:2]), fill=f, width=int(n * w), joint="curve")  # rounded corners
    if kind == "ribbon":
        for m in (lambda x: x, lambda x: 1 - x):
            soft([(m(.47), .47), (m(.24), .86), (m(.36), .82), (m(.42), .9), (m(.53), .52)], deep)
            soft([(m(.5), .42), (m(.3), .22), (m(.16), .2), (m(.12), .4), (m(.16), .6), (m(.3), .58)], c, 0.08)
            soft([(m(.42), .42), (m(.26), .34), (m(.23), .42), (m(.27), .49)], deep, 0.02)
        soft([(.45, .34), (.55, .34), (.56, .5), (.44, .5)], c, 0.07)
    elif kind == "flower":
        for a in range(5): disc(.5 + .21 * math.sin(a * 1.2566), .5 - .21 * math.cos(a * 1.2566), .165, c)
        disc(.5, .5, .115, (255, 214, 90, 255))
    elif kind == "smile":
        disc(.5, .5, .37, c); disc(.38, .43, .042, ink); disc(.62, .43, .042, ink); disc(.29, .55, .05, (255, 150, 160, 200)); disc(.71, .55, .05, (255, 150, 160, 200))
        d.arc((.36 * n, .4 * n, .64 * n, .68 * n), 25, 155, fill=ink, width=int(n * .035))
    elif kind == "cherry":
        g = (96, 160, 92, 255)
        for x in (.32, .68): d.line(P([(x, .62), (.44 + x * .1, .38), (.54, .16)]), fill=g, width=int(n * .035), joint="curve")
        soft([(.55, .17), (.7, .1), (.84, .16), (.72, .27)], g, 0.03)
        for x, y in ((.32, .68), (.68, .7)): disc(x, y, .175, c); disc(x - .06, y - .06, .036, (255, 255, 255, 220))
    elif kind == "crown":
        soft([(.16, .74), (.12, .34), (.33, .52), (.5, .24), (.67, .52), (.88, .34), (.84, .74)], c)
        for x, y in ((.12, .31), (.5, .2), (.88, .31)): disc(x, y, .055, deep)
        d.line(P([(.18, .68), (.82, .68)]), fill=deep, width=int(n * .04))
    edge = img.split()[3].filter(ImageFilter.GaussianBlur(n * .022)).point(lambda v: 255 if v > 14 else 0).filter(ImageFilter.GaussianBlur(2))
    out = Image.new("RGBA", (n, n), (0, 0, 0, 0)); out.paste((255, 255, 255, 255), (0, 0), edge); out.alpha_composite(img); return out


def frame_image(fid, W, H):
    """A border over the picture: an id of `frames` in presets.json {kind, color}. The middle stays clear."""
    if fid not in tts.PRESETS["frames"]: raise SystemExit(f"frame {fid!r}: have {', '.join(tts.PRESETS['frames'])}")
    f = tts.PRESETS["frames"][fid]; kind = f["kind"]; k = W / 1080; c = hexrgb(f["color"]); img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img); q = lambda v: int(round(v * k))
    if kind == "line":
        for i, w in ((34, 7), (52, 3)): d.rounded_rectangle((q(i), q(i), W - q(i), H - q(i)), radius=q(26), outline=c + (255,), width=max(1, q(w)))
        return img
    b = {"round": 34, "night": 40}.get(kind, 58); img.paste(c + (255,), (0, 0, W, H)); g = q(29) or 1
    if kind == "check":
        a = np.zeros((H, W), np.float32); a[(np.arange(H) // g) % 2 == 0] += .5; a[:, (np.arange(W) // g) % 2 == 0] += .5
        base = np.array(c, np.float32); px = 255 - (255 - base) * a[..., None]; img = Image.fromarray(np.dstack([px, np.full((H, W), 255)]).astype(np.uint8), "RGBA")
    if kind == "dots":
        for j, y in enumerate(range(g // 2, H + g, g)):
            for x in range(g // 2 + (g if j % 2 else 0), W + g, 2 * g): d.ellipse((x - q(7), y - q(7), x + q(7), y + q(7)), fill=(255, 255, 255, 235))
    hole = Image.new("L", (W * 2, H * 2), 255); ImageDraw.Draw(hole).rounded_rectangle((q(b) * 2, q(b) * 2, (W - q(b)) * 2, (H - q(b)) * 2), radius=q(110 if kind == "night" else 48) * 2, fill=0); hole = hole.resize((W, H), Image.LANCZOS)
    if kind == "night": soft = hole.filter(ImageFilter.GaussianBlur(q(60))); hole = Image.fromarray(np.maximum(np.asarray(hole), (np.asarray(soft) * .8).astype(np.uint8)))
    img.putalpha(hole)
    if kind in ("check", "dots"): ImageDraw.Draw(img).rounded_rectangle((q(b), q(b), W - q(b), H - q(b)), radius=q(48), outline=(255, 255, 255, 255), width=max(1, q(6)))
    return img


def sticker_image(st, S=1.0):
    """Code-drawn stickers (sparkle, heart, star, puffy, arrow, circle, burst, label, and the CUTE ones). Drawn 3x and reduced for clean edges."""
    kind = st.get("kind", "sparkle"); size = int(st.get("size", 170) * S); col = hexrgb(st.get("color", "#ffd640"))
    k = 3; n = size * k; img = Image.new("RGBA", (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    ink = (24, 22, 28, 255); lw = max(3, int(n * 0.05))
    if kind == "sparkle":
        d.polygon(star_poly(n / 2, n / 2, n * 0.48, n * 0.12, 4), fill=col + (255,), outline=ink, width=lw)
    elif kind == "star":
        d.polygon(star_poly(n / 2, n / 2 + n * 0.04, n * 0.46, n * 0.2, 5), fill=col + (255,), outline=ink, width=lw)
    elif kind == "puffy":  # a soft pastel star, no ink line
        d.line(star_poly(n / 2, n / 2 + n * 0.03, n * 0.34, n * 0.19, 5) * 2, fill=(255, 255, 255, 235), width=int(n * 0.22), joint="curve")
        d.polygon(star_poly(n / 2, n / 2 + n * 0.03, n * 0.34, n * 0.19, 5), fill=col + (255,)); d.line(star_poly(n / 2, n / 2 + n * 0.03, n * 0.34, n * 0.19, 5) * 2, fill=col + (255,), width=int(n * 0.13), joint="curve")
    elif kind == "heart":
        pts = [(n / 2 + n * 0.42 * (16 * math.sin(t) ** 3) / 17, n * 0.47 - n * 0.42 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 17)
               for t in np.linspace(0, 2 * math.pi, 120)]
        d.polygon(pts, fill=col + (255,), outline=ink, width=lw)
    elif kind == "circle":
        d.ellipse((lw * 2, lw * 2, n - lw * 2, n - lw * 2), outline=col + (255,), width=lw * 2)
    elif kind == "arrow":
        a = [(0.08, 0.42), (0.6, 0.42), (0.6, 0.2), (0.94, 0.5), (0.6, 0.8), (0.6, 0.58), (0.08, 0.58)]
        d.polygon([(x * n, y * n) for x, y in a], fill=col + (255,), outline=ink, width=lw)
    elif kind in ("burst", "label"):
        text = st.get("text", "!"); f = font("Black", int(n * (0.22 if kind == "burst" else 0.42)))
        tw = d.textlength(text, font=f)
        if kind == "burst":
            d.polygon(star_poly(n / 2, n / 2, n * 0.49, n * 0.38, 14, rot=0), fill=col + (255,), outline=ink, width=lw)
            d.text((n / 2 - tw / 2, n / 2 - f.size * 0.62), text, font=f, fill=ink)
        else:
            img = Image.new("RGBA", (int(tw + n * 0.4), int(f.size * 1.7)), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
            d.rounded_rectangle((lw, lw, img.width - lw, img.height - lw), radius=img.height // 2, fill=col + (255,), outline=ink, width=lw)
            d.text((n * 0.2, img.height / 2 - f.size * 0.62), text, font=f, fill=ink)
    elif kind in CUTE: img = cute(kind, n, col)
    out = img.resize((max(1, img.width // k), max(1, img.height // k)), Image.LANCZOS)
    return out.rotate(st.get("rot", 0), resample=Image.BICUBIC, expand=True) if st.get("rot") else out


def inset_image(p, base, plan, S=1.0):
    """A small second picture over the shot: {src, in, x, y, w, ratio, focus, at, dur} — a still of a clip at `in`, or a photo."""
    src = resolve(base, p["src"]); w = int(p.get("w", 300) * S); h = int(w * p.get("ratio", 1.12)); fx, fy = p.get("focus", [0.5, 0.5])
    if src.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".heic")): im = ImageOps.exif_transpose(Image.open(src)).convert("RGB"); table = None
    else:
        sw, sh = probe(src)[:2]; table = plan.get("_tables", {}).get(src)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{p.get('in', 0):.3f}", "-i", src, "-frames:v", "1", "-vf", f"scale={sw}:{sh}" + sdr_vf(src), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        if len(raw) < sw * sh * 3: raise SystemExit(f"inset: no frame in {p['src']} at {p.get('in', 0)}s")
        im = Image.frombytes("RGB", (sw, sh), raw[: sw * sh * 3])
    k = min(im.width / w, im.height / h) / p.get("zoom", 1.0); bw, bh = w * k, h * k; cx = min(max(fx * im.width, bw / 2), im.width - bw / 2); cy = min(max(fy * im.height, bh / 2), im.height - bh / 2)
    im = im.resize((w, h), Image.LANCZOS, box=(cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2))
    return Image.fromarray(look(np.asarray(im), plan["filter"], 1.0, table)).convert("RGBA")


def pop_scale(t):
    if t <= 0: return 0.0
    if t >= 0.24: return 1.0
    x = t / 0.24
    return 0.8 + 0.28 * math.sin(x * math.pi * 0.62) / math.sin(math.pi * 0.62) - 0.08 * max(0, (x - 0.62) / 0.38)


def paste(frame, im, cx, cy, scale=1.0, alpha=1.0, rot=0.0):
    if scale <= 0.01 or alpha <= 0.01: return None
    if scale != 1.0: im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BICUBIC)
    if rot: im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
    if alpha < 1.0:
        im = im.copy(); im.putalpha(im.split()[3].point(lambda v: int(v * alpha)))
    x, y = int(cx - im.width / 2), int(cy - im.height / 2)
    frame.alpha_composite(im, (max(0, x), max(0, y)), (max(0, -x), max(0, -y)))
    bb = im.split()[3].point(lambda v: 255 if v > 96 else 0).getbbox() or (0, 0, im.width, im.height)
    return [x + bb[0], y + bb[1], x + bb[2], y + bb[3]]  # the ink, not the padding


def gauge_track(shots, tl):
    """`gauge` per shot → (start time, from, to) steps; it stays up until a shot says null."""
    out = []; cur = None
    for i, (s, (t0, d)) in enumerate(zip(shots, tl)):
        if "gauge" in s:
            new = s["gauge"]; out.append((i, t0 + s.get("gauge_at", 0.12), cur if cur is not None else new, new)); cur = new
    return out


def gauge_image(g, val, tg, S=1.0):
    """The running gauge (a game HP bar): label, bar, number. Green → amber → red (blinks under 10); over 100 it bursts pink."""
    w, h = int(g.get("width", 620) * S), int(74 * S); k = 2; img = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    over = val > 100.5; col = (255, 92, 150) if over else (92, 214, 120) if val > 50 else (255, 190, 50) if val > 20 else (255, 72, 60)
    if val < 10 and int(tg * 5) % 2: col = (255, 170, 160)
    d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), radius=h * k // 2, fill=(20, 18, 26, 225))
    f = font("Black", int(38 * S * k)); lab = g.get("label", "체력"); num = f"{int(round(val))}%"
    y = (h * k - f.size * 1.2) / 2; lw = d.textlength(lab, font=f); nw = d.textlength("100%", font=f); pad = int(28 * S * k)
    d.text((pad, y), lab, font=f, fill=(255, 255, 255)); d.text((w * k - pad - d.textlength(num, font=f), y), num, font=f, fill=col)
    x0, x1 = pad + lw + 18 * S * k, w * k - pad - nw - 18 * S * k; y0, y1 = h * k * 0.3, h * k * 0.7; r = int((y1 - y0) / 2)
    d.rounded_rectangle((x0, y0, x1, y1), radius=r, fill=(70, 66, 82))
    v = min(1.0, max(0.0, val / 100))
    if v > 0.004: d.rounded_rectangle((x0, y0, max(x0 + 2 * r, x0 + (x1 - x0) * v), y1), radius=r, fill=col)
    return img.resize((w, h), Image.LANCZOS)


# ============================== build ==============================
def master(wav):
    """The filter that brings the mix to -14 LUFS. loudnorm in one pass misses on a short film (one of 16 s came out at -15.8): measure, add what is missing, twice."""
    # loudnorm runs at 192 kHz: say 48k or the AAC is 96 kHz, which messengers (KakaoTalk) play at half speed
    chain = lambda g: f"loudnorm=I=-14:TP=-2.0:LRA=11,aresample=48000,volume={g:.2f}dB,afade=t=in:d=0.03,alimiter=limit={0.76 if g < 0.5 else 0.68}:level=disabled:attack=2:release=60"  # pushed harder, the AAC overshoots more
    g = 0.0
    for _ in range(2):
        r = subprocess.run(["ffmpeg", "-nostats", "-i", wav, "-af", chain(g) + ",ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r)
        if not m or not -40 < float(m[-1]) or abs(float(m[-1]) + 14) < 0.4: break
        g = min(4.0, max(-4.0, g - 14 - float(m[-1])))
    return chain(g)


def mux(video, wav, out):
    """The finished picture (ffmpeg input arguments) and the mix → out: -14 LUFS, peaks held, AAC 48 kHz."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", *video, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-aac_pns", "0",  # noise substitution once threw a +10 dB click into a clean mix
                    "-af", master(wav), "-ar", "48000",
                    "-movflags", "+faststart", "-shortest", out], check=True)


def _run_draw(part): return _draw(part)  # a pool can only call a module-level name; the forked child inherits _draw


def build(plan_path, out, preview=False, storyboard=False, web=None, only=None, jobs=0, sound=False, clean=False):
    """only=(a, b): render shots a..b (1-based) — a short clip around a changed line, same mix, same transitions."""
    plan, base = load_plan(plan_path)
    W, H = plan["size"]; fps = plan["fps"]
    if preview or storyboard or web: W, H = W // 2, H // 2
    S = W / W0; shots = plan["shots"]; accent = hexrgb(plan["accent"])
    face = plan["font"]; words = {}  # font → the letters it has to draw
    def need(f, *t): words[f] = words.get(f, "") + "".join(x or "" for x in t)
    for s in shots:
        for c in cap_beats(s, 9.0, 0): need(c["font"] or face, c["text"], c["tag"])
        need("pretendard", *[st.get("text", "") for st in s.get("stickers", [])])
    menu = plan.get("title_style") == "menu"; need("slim" if menu and fontlib.FONTS[plan["title_font"]].get("squeeze") else plan["title_font"] if menu else "pretendard", plan.get("title", {}).get("kicker"), plan.get("title", {}).get("sub") if menu else "", plan.get("outro", {}).get("sub"), "★" if menu and plan.get("title", {}).get("sub") else "")
    need("pretendard", plan.get("gauge", {}).get("label"))
    need(plan["title_font"], plan.get("title", {}).get("text")); need(face if menu else plan["title_font"], plan.get("outro", {}).get("text"))
    for f, t in words.items():
        miss = fontlib.missing(t, f)
        if miss: raise SystemExit(f"the font '{f}' has no {''.join(miss)} — reword, or another font (fonts.py)")
    voices = narration(plan, base)
    tl = timeline(plan, voices); total = tl[-1][0] + tl[-1][1]
    print("match:" if plan.get("match", True) else "match: off", flush=True)
    plan["_tables"] = gradelib.match(plan, base)
    join_loop(plan, base, tl, W, H)
    print(f"{len(shots)} shots, {total:.2f}s")
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    work = tempfile.mkdtemp(prefix="vlog_shorts_"); atexit.register(shutil.rmtree, work, True)
    lead = plan["voice"]["lead"]; style = plan["style"]
    if clean:  # the picture and the voices alone, at the same cuts: the editor page draws the words and plays the music itself
        for k in ("title", "outro"): plan.pop(k, None)
        plan.pop("music_db", None); plan["music_under"] = 90
        plan.pop("frame", None); [s.pop(k, None) for s in shots for k in ("stickers", "insets", "sfx")]
    beats = [[] if clean else cap_beats(s, d, lead) for s, (_, d) in zip(shots, tl)]
    for b in beats:
        for c in b: c["text"] = two_lines(c["text"], c["style"] or style)
    bimg = [[caption_image(c["text"], c["style"] or style, accent, S, c["size"] or plan.get("cap_size"), c["font"] or face, c["tag"]) for c in b] for b in beats]
    caps = [b[-1] if b else None for b in bimg]  # the web player shows one caption a shot: the last beat
    gauge = plan.get("gauge"); gtr = gauge_track(shots, tl) if gauge else []
    title = plan.get("title"); tlook = plan.get("title_style", "pop"); timg = title_image(title, accent, S, plan["title_font"], tlook) if title else None
    outro = plan.get("outro"); oimg = caption_image(outro["text"], "bar", accent, S, outro.get("size", 64), face) if outro and tlook == "menu" else title_image({"text": outro["text"], "kicker": outro.get("sub", ""), "size": outro.get("size", 96),
                                                  "kicker_color": outro.get("color", plan["accent"])}, accent, S, plan["title_font"]) if outro else None
    stick = [[sticker_image(st, S) for st in s.get("stickers", [])] for s in shots]
    small = [[inset_image(p, base, plan, S) for p in s.get("insets", [])] for s in shots]
    border = frame_image(plan["frame"], W, H) if plan.get("frame") else None
    boxes = {"captions": [], "title": None, "stickers": []}

    def overlay(fr, si, tt, record=False):
        t0, d = tl[si]; s = shots[si]; tg = t0 + tt
        if border is not None and (si == 0 or plan.get("frame_on", "first") == "all"): fr.alpha_composite(border)
        for p, im in zip(s.get("insets", []), small[si]):
            lt = tt - p.get("at", 0.5)
            if 0 < lt < p.get("dur", 99): paste(fr, im, p.get("x", 0.2) * W, p.get("y", 0.2) * H, pop_scale(lt))
        if timg is not None and tg < title.get("until", 2.4):
            a = 1.0 if tg < title["until"] - 0.2 else max(0, (title["until"] - tg) / 0.2)
            b = paste(fr, timg, W / 2, title.get("y", 0.27) * H, pop_scale(tg - 0.1), a)
            if record and b and boxes["title"] is None and pop_scale(tg - 0.1) >= 1: boxes["title"] = b
        for st, im in zip(s.get("stickers", []), stick[si]):
            lt = tt - st.get("at", 0.15); dur = st.get("dur", d - st.get("at", 0.15))
            if 0 < lt < dur:
                a = min(1.0, (dur - lt) / 0.15); wob = st.get("wobble", 6) * math.sin(lt * 5.5)
                b = paste(fr, im, st.get("x", 0.8) * W, st.get("y", 0.3) * H + 4 * S * math.sin(lt * 3.1), pop_scale(lt) * (1 + 0.03 * math.sin(lt * 7)), a, wob)
                if record and b and lt > 0.3: boxes["stickers"].append({"shot": si, "box": b})
        step = next((g for g in reversed(gtr) if g[0] <= si), None)
        if step and step[3] is not None:
            u = min(1.0, max(0.0, (tg - step[1]) / 0.55)); val = step[2] + (step[3] - step[2]) * smooth(u)
            hit = math.exp(-max(0.0, tg - step[1]) * 7) if tg >= step[1] and step[2] != step[3] else 0
            wob = 5 * S * math.sin(tg * 70) * (1 if val > 100.5 or hit > 0.05 else 0) * max(hit, 0.35 if val > 100.5 else 0)
            b = paste(fr, gauge_image(gauge, val, tg, S), W / 2 + wob, gauge.get("y", 0.115) * H, 1 + 0.08 * hit)
            if record and b and hit < 0.02 and boxes.get("gauge") is None: boxes["gauge"] = b
        for ci, (c, im) in enumerate(zip(beats[si], bimg[si])):
            if not c["at"] - 0.001 <= tt < c["until"]: continue
            ps = max(0.8, pop_scale(tt - c["at"] + 0.02)) if s.get("caps") else pop_scale(tt - c["at"])
            b = paste(fr, im, W / 2, (c["y"] or plan["cap_y"]) * H, ps, min(1.0, (c["until"] - tt) / 0.08) if c["until"] >= d else 1.0)
            if record and b and ps >= 1: boxes["captions"].append({"shot": si, "beat": ci, "box": b, "text": c["text"]})
        if oimg is not None and si == len(shots) - 1 and tt > d - outro.get("dur", 1.4):
            lt = tt - (d - outro.get("dur", 1.4))
            paste(fr, oimg, W / 2, outro.get("y", 0.42) * H, pop_scale(lt))

    if web:
        os.makedirs(web, exist_ok=True)
        def save(im, name, q=82):
            path = os.path.join(web, name)
            (im.convert("RGB").save(path, quality=q) if name.endswith(".jpg") else im.save(path, optimize=True)); return name
        doc = {"topic": plan.get("topic", ""), "size": [W, H], "total": total, "lead": lead,
               "lang": plan["voice"].get("lang", "ko"), "speed": plan["voice"]["speed"],
               "music": {k: plan["music"].get(k) for k in ("mood", "bpm", "seed")}, "music_db": plan.get("music_db", -10),
               "title": dict(img=save(timg, "title.png"), until=title.get("until", 2.4), y=title.get("y", 0.27)) if timg else None,
               "outro": dict(img=save(oimg, "outro.png"), dur=outro.get("dur", 1.4), y=outro.get("y", 0.42)) if oimg else None,
               "shots": []}
        for si, (s, (t0, d)) in enumerate(zip(shots, tl)):
            cur = Shot(s, base, plan, W, H, d, fps).load(0.1)
            z0, z1 = cur.z0, cur.z1
            src = cur.source_at(min(d * 0.5, d - 0.05), worn=True)  # the source frame; the player crops and pushes in like base()
            src, f0, f1 = web_crop(src, W, H, min(z0, z1), cur.f0, cur.f1)  # keep only what the push-in can show
            k = 1.25 / min(src.width / W, src.height / H)  # a little over the canvas: zooms stay sharp, the page stays light
            still = src.resize((int(src.width * k), int(src.height * k)), Image.BICUBIC)
            still = Image.fromarray(cur.tone(np.asarray(still), cur.filter))
            doc["shots"].append({"t0": t0, "d": d, "img": save(still, f"shot{si + 1:02d}.jpg", 70), "zoom": [z0, z1],
                                 "focus": f0, "focus_end": f1, "transition": s.get("transition", "cut") if si else "none",
                                 "say": s.get("say"), "speech": bool(s.get("speech")),
                                 "cap": dict(img=save(caps[si], f"cap{si + 1:02d}.png"), y=beats[si][-1]["y"] or plan["cap_y"], text=beats[si][-1]["text"]) if caps[si] else None,
                                 "stickers": [dict(img=save(im, f"st{si + 1:02d}_{k}.png"), x=st.get("x", 0.8), y=st.get("y", 0.3),
                                                   at=st.get("at", 0.15), dur=st.get("dur", d - st.get("at", 0.15)), wobble=st.get("wobble", 6))
                                              for k, (st, im) in enumerate(zip(s.get("stickers", []), stick[si]))]})
        json.dump(doc, open(os.path.join(web, "short.json"), "w"), ensure_ascii=False, indent=1)
        print("wrote", web); return

    if storyboard:
        tiles = []
        prev = None
        for si, bi in [(i, k) for i in range(len(shots)) for k in range(max(1, len(beats[i])))]:  # a tile per caption beat
            s, (t0, d) = shots[si], tl[si]
            if bi == 0: cur = Shot(s, base, plan, W, H, d, fps).load(0.1)
            tt = min(d - 0.05, max(0.6, d * 0.55))
            if len(beats[si]) > 1: c = beats[si][bi]; tt = min(d - 0.05, c["at"] + 0.6 * (c["until"] - c["at"]))
            fr = Image.fromarray(cur.base(tt)).convert("RGBA"); overlay(fr, si, tt)
            dr = ImageDraw.Draw(fr); dr.rectangle((0, 0, W, int(34 * S * 2)), fill=(0, 0, 0, 170))
            dr.text((10, 6), f"{si + 1}{'abcdefgh'[bi] if len(beats[si]) > 1 else ''}. {t0:.1f}s +{d:.1f}  {s.get('transition', '')}", font=font("Bold", int(26 * S * 2)), fill=(255, 220, 80))
            line = "(원본 소리)" if s.get("speech") else (s.get("say") or "")
            if s.get("say_voice"): line = f"[{s['say_voice'] if isinstance(s['say_voice'], str) else 'voice'}] {line}"
            if line:  # the narration line too: the sheet is the numbered script (lines.py uses the same numbers)
                f = font("Bold", int(22 * S * 2)); words = line.split(); rows = [""]
                for w_ in words:
                    if dr.textlength((rows[-1] + " " + w_).strip(), font=f) > W - 20: rows.append(w_)
                    else: rows[-1] = (rows[-1] + " " + w_).strip()
                y0 = H - len(rows) * int(30 * S * 2) - 12
                dr.rectangle((0, y0 - 8, W, H), fill=(0, 0, 0, 185))
                for k, r in enumerate(rows): dr.text((10, y0 + k * int(30 * S * 2)), r, font=f, fill=(255, 255, 255))
            tiles.append(fr.convert("RGB").resize((W // 2, H // 2)))
        cols = min(6, len(tiles)); rows = math.ceil(len(tiles) / cols)
        sheet = Image.new("RGB", (cols * (W // 2), rows * (H // 2)), (10, 10, 10))
        for i, t in enumerate(tiles): sheet.paste(t, ((i % cols) * (W // 2), (i // cols) * (H // 2)))
        if not os.path.splitext(out)[1]: out += ".jpg"
        sheet.save(out, quality=85); print("wrote", out); return

    wav, total = mix_audio(plan, base, shots, tl, voices, work)
    if sound:  # same cuts, new mix: keep the picture
        tj = os.path.splitext(out)[0] + ".timing.json"
        old = json.load(open(tj))["timeline"] if os.path.exists(tj) and os.path.exists(out) else None
        if not old or len(old) != len(tl) or np.abs(np.array(old) - np.array(tl)).max() > 1e-3:
            raise SystemExit("--sound: the cuts moved since this film was rendered (or it was never rendered); render it in full")
        new = os.path.join(work, "sound.mp4"); mux(["-i", out], wav, new); shutil.copyfile(new, out)
        t = json.load(open(tj)); t["mix"] = json.load(open(os.path.join(work, "mix.json"))); json.dump(t, open(tj, "w"), indent=1, ensure_ascii=False); print("wrote", out, "— sound only"); return
    lo, hi = (max(1, only[0]) - 1, min(len(shots), only[1]) - 1) if only else (0, len(shots) - 1)
    if only:
        x, sr = sf.read(wav, dtype="float32"); a0, a1 = tl[lo][0], tl[hi][0] + tl[hi][1]
        wav = os.path.join(work, "range.wav"); sf.write(wav, x[int(a0 * sr): int(a1 * sr)], sr)
    def draw(part):
        """Shots a..b as a silent MP4 → (path, cut frames, the boxes seen). Runs in its own process."""
        boxes.update(captions=[], stickers=[], covers=[], title=None, gauge=None)  # a worker draws several parts
        a, b = part; path = os.path.join(work, f"part{a:03d}.mp4"); prev = None; cuts = []
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                                "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                                "-c:v", "libx264", "-preset", "veryfast" if preview else "medium", "-crf", "19", "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
        for si in range(max(0, a - 1), b + 1):
            s, (t0, d) = shots[si], tl[si]; cur = Shot(s, base, plan, W, H, d, fps).load()
            if si < a:  # the shot before the range: only what the first transition blends from
                prev = cur; continue
            tr = s.get("transition", "cut") if si else "none"
            f0, f1 = int(round(t0 * fps)), int(round((t0 + d) * fps)); cuts.append(f0)
            for k in range(f1 - f0):
                tt = k / fps
                arr = compose(prev, cur, tr, tt, (prev.d + tt) if prev else 0)
                fr = Image.fromarray(arr).convert("RGBA")
                overlay(fr, si, tt, record=(k % 6 == 0))
                if k % 3 == 0 and (cur.cover or (prev and prev.cover)): boxes["covers"].append({"shot": si, "t": tl[si][0] + tt, "boxes": cur.covered + (prev.covered if prev and tt < 0.4 else [])})
                enc.stdin.write(fr.convert("RGB").tobytes())
            print(f"  {si + 1:2d}/{len(shots)} {d:4.2f}s {tr:6s} {' | '.join(c['text'].replace(chr(10), ' / ') for c in beats[si])}", flush=True)
            if prev is not None: prev.frames = None
            prev = cur
        enc.stdin.close()
        if enc.wait(): raise SystemExit(f"ffmpeg failed on shots {a + 1}–{b + 1}")
        return path, cuts, boxes

    try: free = int(re.search(r"MemAvailable:\s+(\d+)", open("/proc/meminfo").read())[1]) / 1e6
    except (OSError, TypeError): free = 12
    fit = max(1, int(free / (5 * (W * H) / (W0 * H0))))  # two shots of frames and their encoder, GB at full size
    jobs = max(1, min(jobs or min(fit, max(1, (os.cpu_count() or 2) - 1)), hi - lo + 1))
    size = (tl[hi][0] + tl[hi][1] - tl[lo][0]) / (jobs * 2); parts = []; a = lo  # twice as many parts as workers, about equal in seconds
    for i in range(lo, hi + 1):
        if i == hi or tl[i][0] + tl[i][1] - tl[a][0] >= size: parts.append((a, i)); a = i + 1
    if jobs > 1:
        global _draw; _draw = draw
        done = [None] * len(parts)
        try:
            with concurrent.futures.ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("fork")) as pool:
                for k, f in {k: pool.submit(_run_draw, p) for k, p in enumerate(parts)}.items(): done[k] = f.result()
        except concurrent.futures.process.BrokenProcessPool:  # killed for memory: a Pool would wait for it for ever
            print("a worker was killed (out of memory?): the rest one part at a time", flush=True)
            import copy
            done = [x or copy.deepcopy(draw(p)) for x, p in zip(done, parts)]
    else: done = [draw((lo, hi))]
    cut_frames = sorted({c for _, cs, _ in done for c in cs}); seen = [b for _, _, b in done]
    if jobs > 1:
        boxes = {"captions": [c for b in seen for c in b["captions"]], "stickers": [c for b in seen for c in b["stickers"]], "covers": [c for b in seen for c in b["covers"]],
                 "title": next((b["title"] for b in seen if b["title"]), None), "gauge": next((b["gauge"] for b in seen if b.get("gauge")), None)}
    lst = os.path.join(work, "parts.txt"); open(lst, "w").write("".join(f"file '{p}'\n" for p, _, _ in done))
    mux(["-f", "concat", "-safe", "0", "-i", lst], wav, out)
    for p, _, _ in done: os.remove(p)
    if only:
        print(f"wrote {out} — shots {lo + 1}–{hi + 1}, {tl[lo][0]:.2f}–{tl[hi][0] + tl[hi][1]:.2f}s of the film"); return
    srt = []
    for i, (s, (t0, d)) in enumerate(zip(shots, tl)):
        ts = lambda x: f"{int(x // 3600):02d}:{int(x % 3600 // 60):02d}:{int(x % 60):02d},{int(x * 1000 % 1000):03d}"
        for c in beats[i]:
            srt.append(f"{len(srt) + 1}\n{ts(t0 + (c['at'] if s.get('caps') else lead))} --> {ts(t0 + c['until'])}\n{c['text'].replace('[', '').replace(']', '')}\n")
    stem = os.path.splitext(out)[0]
    open(stem + ".srt", "w").write("\n".join(srt))
    json.dump({"mix": json.load(open(os.path.join(work, "mix.json"))), "total": total, "size": [W, H], "fps": fps, "timeline": tl, "cut_frames": cut_frames, "lead": lead,
               "voice_secs": [len(v) / SR if v is not None else 0 for v in voices], "boxes": boxes,
               "beats": [[[c["at"], c["until"], c["text"]] for c in b] for b in beats], "lines": [s.get("say") for s in shots], "speech": [bool(s.get("speech")) for s in shots]},
              open(stem + ".timing.json", "w"), indent=1, ensure_ascii=False)
    print("wrote", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("out")
    ap.add_argument("--preview", action="store_true"); ap.add_argument("--storyboard", action="store_true")
    ap.add_argument("--web", action="store_true", help="export stills + caption images + short.json to <out>/ for player/index.html")
    ap.add_argument("--clean", action="store_true", help="no captions, title or music (what the editor page draws and plays itself, editor.py)")
    ap.add_argument("--sound", action="store_true", help="redo only the sound of an already rendered film (same cuts): seconds instead of minutes")
    ap.add_argument("--jobs", type=int, default=0, help="shots drawn at the same time (default: CPU cores - 1, fewer when memory is short; up to 5 GB each)")
    ap.add_argument("--shots", metavar="A-B", help="render only shots A..B (1-based), e.g. a preview around a changed line")
    a = ap.parse_args()
    only = None
    if a.shots:
        p = [int(x) for x in a.shots.split("-")]; only = (p[0], p[-1])
    build(a.plan, a.out, a.preview, a.storyboard, a.out if a.web else None, only, a.jobs, a.sound, a.clean)

#!/usr/bin/env python3
"""One light for the whole film: measure every clip a plan uses, then correct white balance, exposure and contrast so the
shots sit together. render.py runs it (plan `match`, on by default); the plan's `filter` goes on top as the film's look.

Usage: python3 <skill>/scripts/grade.py plan.json [out/grade.jpg]     # the numbers, and a before / after sheet

A clip is measured once over all the windows the plan uses, so two cuts of the same clip never differ. What it does:
  white   near-neutral bright pixels (plates, paper, gloves, walls) are brought to one faintly warm white, at most ±14 %
  light   the middle brightness moves toward the film's own middle, lifted to at least TARGET; gamma 0.7–1.9
  range   the darkest / brightest 1 % open up to near black / near white; never by more than 12 % at either end
Every step is limited and partial: a night stays a night (`grade: 1.0` on a shot keeps it exactly as filmed).
"""
import json, os, subprocess, sys, zlib
from concurrent.futures import ThreadPoolExecutor
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import probe, resolve, sdr_vf  # noqa: E402

TARGET = 0.52                          # the film's middle brightness is at least this
BLACK = 0.06  # where the darkest 1 % may end up after a lift
WHITE = np.array([1.012, 1.0, 0.975])  # a hair warm
LUMA = np.array([0.299, 0.587, 0.114])


def frames_of(plan, base):
    """{src: small RGB samples 0..1 from the windows the plan shows}"""
    want = {}
    for s in plan["shots"]:
        if s.get("join"): continue  # a copy of shot 1's clip
        src = resolve(base, s["src"])
        if s.get("kind") == "photo": want.setdefault(src, None); continue
        a = s.get("in", 0.0); b = s.get("out", a + max(1.0, s.get("len", 1.8)) * s.get("rate", 1.0))
        want.setdefault(src, []).extend([a + (b - a) * k for k in (0.15, 0.5, 0.85)])
    def grab(src):
        ts = want[src]
        if ts is None:
            from PIL import Image, ImageOps
            im = ImageOps.exif_transpose(Image.open(src)).convert("RGB"); im.thumbnail((160, 160)); return np.asarray(im).reshape(-1, 3) / 255.0
        w, h, dur = probe(src)[:3]; sw = 120; sh = int(round(h * sw / w / 2) * 2); px = []
        for t in ts:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{min(t, max(0, dur - 0.2)):.2f}", "-i", src, "-frames:v", "1", "-vf",
                                  f"scale={sw}:{sh}" + sdr_vf(src), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
            if raw: px.append(np.frombuffer(raw, np.uint8).reshape(-1, 3) / 255.0)
        return np.concatenate(px)
    with ThreadPoolExecutor(2) as ex: return dict(zip(want, ex.map(grab, want)))


def measure(px):
    y = px @ LUMA; sat = (px.max(1) - px.min(1)) / (px.max(1) + 1e-6)
    lo, mid, hi = np.percentile(y, (1, 50, 99))
    near = (sat < 0.30) & (y > np.percentile(y, 55)) & (px.max(1) < 0.985)
    white = px[near].mean(0) if near.mean() > 0.04 else None  # no white thing in sight: leave the colour alone
    return {"lo": float(lo), "mid": float(mid), "hi": float(hi), "white": white}


def solve(m, film_mid):
    g = np.ones(3)
    if m["white"] is not None:
        w = m["white"] / (m["white"] @ LUMA); g = np.clip(WHITE / w, 0.86, 1.14) ** 0.8; g = g / (g @ LUMA)
    lo = min(m["lo"], 0.12) * 0.55; hi = 1 - min(1 - m["hi"], 0.12) * 0.55
    k = 0.8 if m["hi"] < 0.85 else 0.3  # bright whites with a low middle: a dark subject, well exposed — leave it
    want = np.clip(m["mid"] + k * (film_mid - m["mid"]), 0.2, 0.8)
    for _ in range(4):  # lifting the middle lifts the blacks with it and fogs the picture: hold them at BLACK
        mid = np.clip((m["mid"] - lo) / (hi - lo), 0.05, 0.95); gam = float(np.clip(np.log(mid) / np.log(want), 0.7, 1.6))
        if gam > 1.05 and m["lo"] < 0.2 and max(0, (m["lo"] - lo) / (hi - lo)) ** (1 / gam) > BLACK:
            x0 = BLACK ** gam; lo = min((m["lo"] - x0 * hi) / (1 - x0), 0.95 * m["lo"])
    return {"gains": g, "lo": lo, "hi": hi, "gamma": gam}


def table(c):
    """256 → 256 per channel (uint8), the whole correction in one lookup."""
    v = np.arange(256) / 255.0; out = np.empty((256, 3), np.uint8)
    for k in range(3):
        x = np.clip((v * c["gains"][k] - c["lo"]) / (c["hi"] - c["lo"]), 0, 1) ** (1 / c["gamma"])
        knee = 0.9; x = np.where(x > knee, knee + (1 - knee) * np.tanh((x - knee) / (1 - knee)) / np.tanh(1), x)  # soft shoulder
        out[:, k] = (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)
    return out


def match(plan, base, verbose=True):
    """{src path: table}. Empty when the plan says `match: false`."""
    if plan.get("match") is False: return {}
    key = zlib.crc32(json.dumps([[s.get(k) for k in ("src", "in", "out", "len", "rate", "kind", "join")] for s in plan["shots"]]).encode())
    cp = os.path.join(base, "cache", f"grade_{key:08x}.npz")  # decoding the samples is the slow part
    if os.path.exists(cp): px = {k: v / 255.0 for k, v in np.load(cp).items()}; px = {s: px[os.path.basename(s)] for s in dict.fromkeys(resolve(base, x["src"]) for x in plan["shots"] if not x.get("join"))}
    else:
        px = frames_of(plan, base); os.makedirs(os.path.dirname(cp), exist_ok=True)
        if len({os.path.basename(s) for s in px}) == len(px): np.savez_compressed(cp, **{os.path.basename(s): (p * 255 + 0.5).astype(np.uint8) for s, p in px.items()})
    ms = {s: measure(p) for s, p in px.items()}
    film = max(TARGET, float(np.median([m["mid"] for m in ms.values()])))
    out = {}; before, after = [], []
    for s, m in ms.items():
        c = solve(m, film); t = table(c); out[s] = t
        q = np.stack([t[(px[s][:, k] * 255).astype(int), k] for k in range(3)], 1) / 255.0; n = measure(q)
        before.append(m["mid"]); after.append(n["mid"])
        if verbose:
            tint = lambda a: "  —  " if a is None else f"{(a[0] - a[2]) / a.mean() * 100:+5.1f}"
            print(f"  {os.path.basename(s):26s} middle {m['mid']:.2f} → {n['mid']:.2f}   warm–cool {tint(m['white'])} → {tint(n['white'])} %   "
                  f"range {m['lo']:.2f}–{m['hi']:.2f} → {n['lo']:.2f}–{n['hi']:.2f}")
    if verbose: print(f"  middle brightness spread {np.ptp(before):.2f} → {np.ptp(after):.2f} over {len(ms)} clips")
    return out


if __name__ == "__main__":
    path = sys.argv[1]; plan = json.load(open(path)); base = os.path.dirname(os.path.abspath(path))
    t = match(plan, base)
    if len(sys.argv) > 2:
        from PIL import Image
        from render import look
        tiles = []
        for s in plan["shots"]:
            src = resolve(base, s["src"])
            if s.get("join") or s.get("kind") == "photo" or any(x[0] == src for x in tiles): continue
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(s.get("in", 0) + 0.5), "-i", src, "-frames:v", "1", "-vf", "scale=200:356:force_original_aspect_ratio=increase,crop=200:356" + sdr_vf(src),
                                  "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
            if len(raw) < 200 * 356 * 3: continue
            a = np.frombuffer(raw[:200 * 356 * 3], np.uint8).reshape(356, 200, 3)
            b = np.stack([t[src][a[..., k], k] for k in range(3)], 2) if src in t else a
            tiles.append((src, np.concatenate([a, look(b, plan.get("filter", "none"))], 0)))
        n = 11; rows = [np.concatenate([x[1] for x in tiles[i:i + n]] + [np.zeros((712, 200, 3), np.uint8)] * (n - len(tiles[i:i + n])), 1) for i in range(0, len(tiles), n)]
        Image.fromarray(np.concatenate(rows, 0)).save(sys.argv[2], quality=88); print("wrote", sys.argv[2], "(top: as filmed, bottom: corrected)")

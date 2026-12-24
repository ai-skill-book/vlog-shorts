#!/usr/bin/env python3
"""Hide a face, and make the hiding funny: a mosaic, an emoji drawn in code, or a thing cut out of the footage itself,
stuck to the face as it moves.

  python3 <skill>/scripts/cover.py --list [sheet.png]        # the emoji
  python3 <skill>/scripts/cover.py plan.json [N ...] --out DIR   # what is found, and stills of each covered shot

Plan, per shot (or top level for every shot): "cover": "laugh"
  {"kind": "love", "swap": [{"at": 0.9, "kind": "dizzy"}], "scale": 1.6, "offset": [0, 0], "who": [0]}
  {"kind": "cut", "src": "footage/tray.mp4", "t": 2.9, "box": [0.1, 0.28, 0.38, 0.43]}      # box: fractions x0, y0, x1, y1
      "not": [[x, y, r]] marks background left on the cut-out; "rot" turns it upright
  "points": [[0, 0.4, 0.3, 0.3], …]   # t, x, y, size (fractions of the source) when the finder cannot see the face
`blur_faces: true` is `cover: mosaic`. Faces: YuNet on every second frame, linked, gaps filled, moved by optical flow where
the finder loses them, so a missed frame never shows the face."""
import argparse, json, math, os, subprocess, sys, zlib
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from common import SKILL, resolve, sdr_vf

INK = (24, 22, 28, 255); STEP = 2


def spec(s, plan):
    """The shot's cover as a dict, or None. A shot's own `cover` / `blur_faces` (false too) wins over the plan's."""
    for d in (s, plan):
        if "cover" in d: c = d["cover"]; return None if not c else {"kind": c} if isinstance(c, str) else dict(c)
        if "blur_faces" in d and (d is s or d["blur_faces"]): return {"kind": "mosaic"} if d["blur_faces"] else None
    return None


# ============================== where the faces are ==============================
def _find(frames):
    """Per looked-at frame: [(cx, cy, size, score)] in source pixels, overlapping finds of one head merged."""
    import cv2
    H, W = frames[0].shape[:2]; k = 640 / max(W, 1); sz = (640, int(H * k)); out = {}
    det = cv2.FaceDetectorYN.create(os.path.join(SKILL, "lib", "models", "face_detection_yunet_2023mar.onnx"), "", sz, 0.45, 0.3, 50)
    for i in sorted(set(range(0, len(frames), STEP)) | {len(frames) - 1}):
        _, f = det.detect(cv2.cvtColor(cv2.resize(frames[i], sz, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2BGR))
        groups = []
        for r in sorted([] if f is None else f.tolist(), key=lambda r: -r[-1]):
            x, y, w, h = (v / k for v in r[:4]); p = float(r[-1])
            g = next((g for g in groups if abs((g[0] + g[2]) / 2 - x - w / 2) < 0.75 * max(g[2] - g[0], w) and abs((g[1] + g[3]) / 2 - y - h / 2) < 0.75 * max(g[3] - g[1], h)), None)
            if g: g[0] = min(g[0], x); g[1] = min(g[1], y); g[2] = max(g[2], x + w); g[3] = max(g[3], y + h)
            else: groups.append([x, y, x + w, y + h, p])
        out[i] = [((a + c) / 2, (b + d) / 2, max(c - a, d - b), p) for a, b, c, d, p in groups]
    return out


def _flow(frames, i, j, c):
    """Where the head at c = (cx, cy, size) in frame i went in frame j."""
    import cv2
    H, W = frames[0].shape[:2]; k = 480 / W
    a, b = (cv2.cvtColor(cv2.resize(frames[q], (480, int(H * k)), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY) for q in (i, j))
    m = np.zeros_like(a); r = c[2] * 0.5 * k; cv2.circle(m, (int(c[0] * k), int(c[1] * k)), max(4, int(r)), 255, -1)
    p = cv2.goodFeaturesToTrack(a, 60, 0.01, 4, mask=m)
    if p is None or len(p) < 6: return c
    q, ok, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, winSize=(21, 21), maxLevel=3); ok = ok.ravel() == 1
    if ok.sum() < 6: return c
    d = np.median((q - p).reshape(-1, 2)[ok], 0) / k
    return (c[0] + float(d[0]), c[1] + float(d[1]), c[2])


def _smooth(v, s):
    r = int(3 * s); w = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2); return np.convolve(np.pad(v, r, mode="edge"), w / w.sum(), "valid")


def tracks(frames, fps, points=None):
    """One array per head, biggest first: a row per frame (cx, cy, size) in source pixels, NaN where it is not there."""
    n = len(frames); H, W = frames[0].shape[:2]
    if points:
        p = np.array(points, float); t = np.arange(n) / fps
        return [np.stack([np.interp(t, p[:, 0], p[:, q]) * m for q, m in ((1, W), (2, H), (3, W))], 1)]
    live = []
    for i, found in _find(frames).items():
        for c in found:
            near = [tr for tr in live if i not in tr and math.hypot(tr[max(tr)][0] - c[0], tr[max(tr)][1] - c[1]) < tr[max(tr)][2] * (0.6 + 0.05 * (i - max(tr)))]
            if near: min(near, key=lambda tr: math.hypot(tr[max(tr)][0] - c[0], tr[max(tr)][1] - c[1]))[i] = c
            else: live.append({i: c})
    out = []
    for tr in live:
        if len(tr) < 2 or max(c[3] for c in tr.values()) < 0.6: continue  # one weak find is a thing, not a face
        ks = sorted(tr); a = np.full((n, 3), np.nan)
        for q in range(3): a[ks[0]: ks[-1] + 1, q] = np.interp(np.arange(ks[0], ks[-1] + 1), ks, [tr[k][q] for k in ks])
        reach = n if len(ks) * STEP > 0.4 * n else int(0.5 * fps)  # someone who is there most of the shot is there all of it
        for i0, d, stop in ((ks[0], -1, max(-1, ks[0] - reach - 1)), (ks[-1], 1, min(n, ks[-1] + reach + 1))):
            c = tuple(a[i0])
            for j in range(i0 + d, stop, d):
                c = _flow(frames, j - d, j, c)
                if not (-c[2] < c[0] < W + c[2] and -c[2] < c[1] < H + c[2]): break
                a[j] = c
        k = np.flatnonzero(~np.isnan(a[:, 0])); b = a[k[0]: k[-1] + 1]
        big = np.array([b[max(0, i - 4): i + 5, 2].max() for i in range(len(b))])
        a[k[0]: k[-1] + 1] = np.stack([_smooth(b[:, 0], 2.0), _smooth(b[:, 1], 2.0), _smooth(big, 6.0)], 1); out.append(a)
    return sorted(out, key=lambda a: -np.nanmean(a[:, 2]) * np.sum(~np.isnan(a[:, 0])))


# ============================== what covers them ==============================
def _heart(d, x, y, r, fill):
    d.polygon([(x + r * (16 * math.sin(t) ** 3) / 17, y - r * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 17) for t in np.linspace(0, 2 * math.pi, 90)], fill=fill)


def emoji(kind, n=1200):
    """A face drawn in code, n px, clean edges."""
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(im); L = int(n * 0.028); u = lambda *v: tuple(x * n for x in v)
    dot = lambda x, y, r, f=INK: d.ellipse(u(x - r, y - r, x + r, y + r), fill=f)
    def ball(top, low, box=(0.05, 0.05, 0.95, 0.95)):
        g = np.linspace(0, 1, n)[:, None, None]; c = (np.array(top) * (1 - g) + np.array(low) * g).astype(np.uint8); c = Image.fromarray(np.broadcast_to(c, (n, n, 3)).copy())
        m = Image.new("L", (n, n), 0); ImageDraw.Draw(m).ellipse(u(*box), fill=255); im.paste(c, (0, 0), m); d.ellipse(u(*box), outline=INK, width=L)
    def cross(x, y, r):
        for a, b in ((-1, 1), (1, -1)): d.line(u(x - r, y + a * r, x + r, y + b * r), fill=INK, width=int(L * 1.5))
    if kind in ("bear", "cat"):
        c, c2 = ((176, 118, 72), (150, 96, 56)) if kind == "bear" else ((255, 190, 110), (245, 160, 80))
        for s in (-1, 1):
            if kind == "bear": x = 0.5 + s * 0.31; d.ellipse(u(x - 0.15, 0.04, x + 0.15, 0.34), fill=c, outline=INK, width=L); dot(x, 0.19, 0.07, (236, 178, 150, 255))
            else: d.polygon([u(0.5 + s * 0.42, 0.02), u(0.5 + s * 0.08, 0.2), u(0.5 + s * 0.44, 0.48)], fill=c, outline=INK, width=L)
        ball(c, c2, (0.06, 0.13, 0.94, 0.97)); dot(0.33, 0.48, 0.05); dot(0.67, 0.48, 0.05)
        d.ellipse(u(0.34, 0.56, 0.66, 0.82), fill=(255, 240, 222, 255)); d.ellipse(u(0.44, 0.58, 0.56, 0.66), fill=INK)
        d.arc(u(0.4, 0.62, 0.5, 0.76), 0, 180, fill=INK, width=L); d.arc(u(0.5, 0.62, 0.6, 0.76), 0, 180, fill=INK, width=L)
        if kind == "cat":
            for s in (-1, 1):
                for y in (0.62, 0.7): d.line(u(0.5 + s * 0.22, y, 0.5 + s * 0.42, y + 0.03), fill=INK, width=int(L * 0.6))
    elif kind == "tomato":  # small features, very close together
        ball((255, 96, 72), (222, 44, 38), (0.05, 0.14, 0.95, 0.97))
        d.polygon([(x * n, y * n) for x, y in ((0.5, 0.22), (0.27, 0.33), (0.3, 0.19), (0.12, 0.13), (0.4, 0.08), (0.47, 0.01), (0.55, 0.01), (0.6, 0.08), (0.88, 0.13), (0.7, 0.19), (0.73, 0.33))], fill=(76, 156, 72, 255), outline=INK, width=L)
        dot(0.45, 0.54, 0.028); dot(0.55, 0.54, 0.028); d.ellipse(u(0.462, 0.59, 0.538, 0.65), fill=INK)
    else:
        ball(*(((255, 140, 90), (232, 70, 60)) if kind == "angry" else ((255, 224, 92), (255, 190, 50))))
        if kind == "smile": dot(0.34, 0.42, 0.055); dot(0.66, 0.42, 0.055); d.arc(u(0.26, 0.34, 0.74, 0.78), 20, 160, fill=INK, width=int(L * 1.6))
        elif kind == "laugh":
            for x in (0.32, 0.68): d.arc(u(x - 0.1, 0.33, x + 0.1, 0.53), 200, 340, fill=INK, width=int(L * 1.6))
            d.chord(u(0.24, 0.36, 0.76, 0.84), 0, 180, fill=(120, 30, 40, 255), outline=INK, width=L); d.chord(u(0.37, 0.68, 0.63, 0.86), 180, 360, fill=(255, 110, 120, 255))
            for s in (-1, 1): d.ellipse(u(0.5 + s * 0.37 - 0.08, 0.46, 0.5 + s * 0.37 + 0.08, 0.66), fill=(110, 200, 255, 255), outline=INK, width=int(L * 0.7))
        elif kind == "love":
            for x in (0.31, 0.69): _heart(d, x * n, 0.4 * n, 0.17 * n, (240, 60, 90, 255))
            d.chord(u(0.29, 0.44, 0.71, 0.82), 0, 180, fill=(120, 30, 40, 255), outline=INK, width=L)
        elif kind == "dizzy":
            cross(0.32, 0.41, 0.08); cross(0.68, 0.41, 0.08)
            p = [(x * n, (0.68 + 0.035 * math.sin((x - 0.28) * 43)) * n) for x in np.linspace(0.28, 0.72, 60)]; d.line(p, fill=INK, width=int(L * 1.5), joint="curve")
        elif kind == "shock":
            for x in (0.32, 0.68): d.ellipse(u(x - 0.12, 0.25, x + 0.12, 0.51), fill=(255, 255, 255, 255), outline=INK, width=L); dot(x, 0.38, 0.035)
            d.ellipse(u(0.41, 0.6, 0.59, 0.84), fill=(120, 30, 40, 255), outline=INK, width=L)
        elif kind == "cool":
            d.line(u(0.1, 0.36, 0.9, 0.36), fill=INK, width=int(L * 1.6))
            for x in (0.3, 0.7): d.rounded_rectangle(u(x - 0.17, 0.33, x + 0.17, 0.54), radius=int(n * 0.07), fill=INK); d.line(u(x - 0.1, 0.38, x - 0.03, 0.38), fill=(150, 170, 200, 255), width=L)
            d.arc(u(0.34, 0.5, 0.72, 0.78), 15, 120, fill=INK, width=int(L * 1.5))
        elif kind == "cry":
            for x in (0.32, 0.68): d.arc(u(x - 0.1, 0.32, x + 0.1, 0.5), 20, 160, fill=INK, width=int(L * 1.5)); d.rounded_rectangle(u(x - 0.05, 0.46, x + 0.05, 0.86), radius=int(n * 0.05), fill=(110, 200, 255, 255))
            d.arc(u(0.36, 0.64, 0.64, 0.88), 200, 340, fill=INK, width=int(L * 1.6))
        elif kind == "angry":
            for s in (-1, 1): dot(0.5 + s * 0.17, 0.47, 0.05); d.line(u(0.5 + s * 0.3, 0.29, 0.5 + s * 0.08, 0.4), fill=INK, width=int(L * 1.8))
            d.arc(u(0.32, 0.6, 0.68, 0.88), 200, 340, fill=INK, width=int(L * 1.7))
        elif kind == "sleepy":
            for x in (0.32, 0.68): d.arc(u(x - 0.1, 0.36, x + 0.1, 0.5), 15, 165, fill=INK, width=int(L * 1.5))
            d.ellipse(u(0.44, 0.62, 0.56, 0.74), fill=(120, 30, 40, 255), outline=INK, width=L); d.ellipse(u(0.58, 0.5, 0.82, 0.74), fill=(170, 222, 255, 200), outline=INK, width=int(L * 0.7))
        else: raise SystemExit(f"cover: no '{kind}' (have: mosaic, cut, {', '.join(EMOJI)})")
    return im


EMOJI = ("smile", "laugh", "love", "cool", "shock", "dizzy", "cry", "angry", "sleepy", "tomato", "bear", "cat")


def cut_out(c, base):
    """One thing lifted out of a frame of the footage (GrabCut inside `box`), with a white sticker edge. Cached."""
    import cv2
    src = resolve(base, c["src"]); path = os.path.join(base, "cache", f"cut_{zlib.crc32(json.dumps([c['src'], c.get('t', 0), c['box'], c.get('trim'), c.get('not')]).encode()):08x}.png")
    if os.path.exists(path): return Image.open(path).convert("RGBA")
    if src.lower().endswith((".jpg", ".jpeg", ".png", ".webp")): a = np.asarray(Image.open(src).convert("RGB"))
    else:
        p = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(c.get("t", 0)), "-i", src, "-frames:v", "1", "-vf", "null" + sdr_vf(src), "-c:v", "png", "-f", "image2pipe", "-"], capture_output=True).stdout
        a = cv2.cvtColor(cv2.imdecode(np.frombuffer(p, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    H, W = a.shape[:2]; x0, y0, x1, y1 = (int(v * m) for v, m in zip(c["box"], (W, H, W, H))); px, py = int((x1 - x0) * 0.25), int((y1 - y0) * 0.25)
    X0, Y0 = max(0, x0 - px), max(0, y0 - py); a = a[Y0: min(H, y1 + py), X0: min(W, x1 + px)].copy()
    b = cv2.cvtColor(a, cv2.COLOR_RGB2BGR); m = np.zeros(a.shape[:2], np.uint8); g0, g1 = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(b, m, (x0 - X0, y0 - Y0, x1 - x0, y1 - y0), g0, g1, 8, cv2.GC_INIT_WITH_RECT)
    if c.get("not"):  # the user's (or your) eye: these discs are background; learn from them and cut again
        for fx, fy, r in c["not"]: cv2.circle(m, (int(fx * W) - X0, int(fy * H) - Y0), int(r * W), 0, -1)
        cv2.grabCut(b, m, None, g0, g1, 6, cv2.GC_INIT_WITH_MASK)
    q = max(7, int(min(x1 - x0, y1 - y0) * c.get("trim", 0.08))) | 1  # thin tails of background go
    m = np.isin(m, (1, 3)).astype(np.uint8); m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (q, q)))
    q, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if q < 2: raise SystemExit(f"cover: nothing to cut out in {c['src']} at {c.get('t', 0)}s inside {c['box']}")
    m = (lab == 1 + int(st[1:, 4].argmax())).astype(np.uint8); cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); m = cv2.drawContours(np.zeros_like(m), cs, -1, 255, -1)
    k = 900 / max(a.shape[:2]); sz = (int(a.shape[1] * k), int(a.shape[0] * k)); A = Image.fromarray(a).resize(sz, Image.LANCZOS)
    M = Image.fromarray(m).resize(sz, Image.BICUBIC).filter(ImageFilter.GaussianBlur(5)).point(lambda v: max(0, min(255, (v - 118) * 12)))
    e = 26; big = Image.new("L", (sz[0] + 2 * e, sz[1] + 2 * e), 0); big.paste(M, (e, e))
    edge = big.filter(ImageFilter.GaussianBlur(9)).point(lambda v: max(0, min(255, (v - 14) * 14))); out = Image.new("RGBA", big.size, (255, 255, 255, 0)); out.putalpha(edge)
    top = Image.new("RGBA", big.size, (0, 0, 0, 0)); top.paste(A, (e, e)); top.putalpha(big); out.alpha_composite(top); out = out.crop(out.getbbox())
    os.makedirs(os.path.dirname(path), exist_ok=True); out.save(path); return out


_art = {}


def art(c, base):
    key = json.dumps([base, c["kind"], c.get("src"), c.get("t"), c.get("box"), c.get("trim"), c.get("not")])
    if key not in _art: _art[key] = cut_out(c, base) if c["kind"] == "cut" else emoji(c["kind"])
    return _art[key]


def now(c, tt):
    """→ (what is worn at tt, seconds since it was put on)."""
    cur, t0 = c, 0.0
    for q in sorted(c.get("swap", []), key=lambda q: q["at"]):
        if tt >= q["at"]: cur, t0 = {**{k: c[k] for k in ("src", "t", "box", "trim", "not") if k in c}, **q}, q["at"]
    return cur, tt - t0


def heads(c, tr, k, scale=None):
    """[(cx, cy, diameter)] of the covers on source frame k."""
    who = c.get("who"); s = scale or c.get("scale", 1.7); ox, oy = c.get("offset", (0, 0)); out = []
    for i, a in enumerate(tr):
        if who is not None and i not in who: continue
        x, y, z = a[min(k, len(a) - 1)]
        if not math.isnan(x): out.append((x + ox * z, y + oy * z, z * s))
    return out


def stamp(img, c, circles, tt, base):
    """Put the cover on an RGB image at these circles (its own pixels)."""
    if not circles: return img
    w, since = now(c, tt); a = art(w, base); img = img.convert("RGBA")
    pop = 1 + 0.22 * math.exp(-since * 9) * math.cos(since * 24) if since < 0.6 and w is not c else 1.0
    for x, y, z in circles:
        k = z * pop / (min(a.size) * 0.94); g = a.resize((max(2, int(a.width * k)), max(2, int(a.height * k))), Image.LANCZOS)
        g = g.rotate(w.get("rot", c.get("rot", 0)) + 3.0 * math.sin(tt * 5), resample=Image.BICUBIC, expand=True)
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0)); layer.paste(g, (int(x - g.width / 2), int(y - g.height / 2))); img = Image.alpha_composite(img, layer)
    return img.convert("RGB")


def mosaic(fr, circles):
    if not circles: return fr
    fr = fr.copy(); H, W = fr.shape[:2]
    for x, y, z in circles:
        x0, y0, x1, y1 = int(max(0, x - z / 2)), int(max(0, y - z / 2)), int(min(W, x + z / 2)), int(min(H, y + z / 2))
        if x1 - x0 < 4 or y1 - y0 < 4: continue
        b = max(8, int(z / 9)); r = Image.fromarray(fr[y0:y1, x0:x1]); r = r.resize((max(1, (x1 - x0) // b), max(1, (y1 - y0) // b)), Image.BOX)
        fr[y0:y1, x0:x1] = np.asarray(r.resize((x1 - x0, y1 - y0), Image.NEAREST))
    return fr


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan", nargs="?"); ap.add_argument("shots", nargs="*"); ap.add_argument("--out", default="out/cover"); ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list or not a.plan:
        print("mosaic, cut (a thing from the footage), " + ", ".join(EMOJI))
        if a.plan:
            s = Image.new("RGB", (6 * 220, math.ceil(len(EMOJI) / 6) * 220), (236, 228, 216))
            for i, k in enumerate(EMOJI): e = emoji(k).resize((200, 200), Image.LANCZOS); s.paste(e, (i % 6 * 220 + 10, i // 6 * 220 + 10), e)
            s.save(a.plan); print("wrote", a.plan)
        return
    from render import Shot, load_plan, narration, timeline
    plan, base = load_plan(a.plan); W, H = plan["size"]; tl = timeline(plan, narration(plan, base)); os.makedirs(a.out, exist_ok=True)
    for i, (s, (_, d)) in enumerate(zip(plan["shots"], tl), 1):
        if (a.shots and str(i) not in a.shots) or not spec(s, plan): continue
        sh = Shot(s, base, plan, W, H, d, plan["fps"]).load(0.1); n = len(sh.frames) if sh.frames is not None else 1
        print(f"{i:2d} {os.path.basename(s['src'])} {sh.cover['kind']}: " + ("; ".join(f"head {j}: {np.mean(~np.isnan(t[:, 0])) * 100:.0f} % of {n} frames, {np.nanmean(t[:, 2]):.0f} px" for j, t in enumerate(sh.heads)) or "NO FACE FOUND — give `points`"))
        ts = np.linspace(0, d - 0.04, 8); row = [Image.fromarray(sh.base(t)).resize((270, 480)) for t in ts]
        o = Image.new("RGB", (270 * 8, 480)); [o.paste(r, (270 * j, 0)) for j, r in enumerate(row)]; o.save(os.path.join(a.out, f"cover{i:02d}.jpg"), quality=88)


if __name__ == "__main__": main()

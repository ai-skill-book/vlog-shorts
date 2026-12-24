#!/usr/bin/env python3
"""Check a rendered Short against its plan. Prints numbers, exits 1 on any FAIL.

Usage: python3 <skill>/scripts/check.py plan.json out/short.mp4 [--no-asr] [--max 179]

  format     BT.709 colour tags, size, fps, duration matches the plan's timeline, ≤ --max seconds, audio at 44.1 / 48 kHz
  loudness   integrated -14 LUFS ±1.5, true peak ≤ -1 dBTP (Shorts / Reels normalise to about -14)
  narration  each line transcribed back with Whisper from the finished mix; character error ≤ 0.25
  captions   ≤ 2 lines, ≤ 18 characters a line, reading speed ≤ 14 characters a second
  safe zone  captions, title and stickers clear of the Shorts UI (top bar, bottom title block, right buttons)
  frames     no black frames, no frozen stretch over 1.2 s, no flicker (a frame-to-frame jump away from a cut)
  retention  hook landed by 3 s, a beat every 3 s, turns, a late payoff, no goodbye (retention.py, references/RETENTION.md);
             with `loop`: the last frame runs into the first and the sound does not stop at the seam
  tone       the lines against the plan's tone preset (tone.py, references/TONE.md): not a description, 2–3 s a line,
             slang in range and fresh, varied endings, one register
"""
import argparse, json, os, re, subprocess, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import probe  # noqa: E402

fails, warns = [], []


def FAIL(m): fails.append(m); print("  FAIL", m)
def WARN(m): warns.append(m); print("  warn", m)
def OK(m): print("  ok  ", m)


def norm(t): return re.sub(r"[\s\W_]+", "", t or "")


SINO = "영일이삼사오육칠팔구"
NATIVE = ["", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열"]


def spoken(t, native=False):
    """Digits as they are said: Whisper writes "200.0" and "2시간" for "이백 점 영" and "두 시간"."""
    def say(m):
        w, _, f = m.group(0).replace(",", "").partition("."); n = int(w)
        if native and 0 < n <= 10 and not f: return NATIVE[n]
        out = "" if n else "영"
        for big, unit in ((10000, "만"), (1, "")):
            q, n = divmod(n, big) if big > 1 else (n, 0)
            part = ""
            for d, u in ((1000, "천"), (100, "백"), (10, "십"), (1, "")):
                k, q = divmod(q, d)
                if k: part += ("" if k == 1 and u else SINO[k]) + u
            if part: out += ("" if part == "일" and unit else part) + unit
        return out + ("점" + "".join(SINO[int(c)] for c in f) if f else "")
    return re.sub(r"\d[\d,]*(?:\.\d+)?", say, t or "").replace("%", "퍼센트")


def cer(ref, hyp):
    """Character error, digits read the way they are spoken (Sino-Korean, or 한 · 두 · 세 before a counter)."""
    return min(_cer(spoken(ref, n), spoken(hyp, n)) for n in (False, True)) if re.search(r"\d", (hyp or "") + (ref or "")) else _cer(ref, hyp)


def _cer(ref, hyp):
    r, h = norm(ref), norm(hyp)
    if not r: return 0.0
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        p, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (r[i - 1] != h[j - 1]))
    return d[len(h)] / len(r)


def loudness(path):
    r = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    summ = r[r.rfind("Summary:"):]
    i = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summ).group(1))
    pk = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summ)
    return i, float(pk.group(1)) if pk else None


def faces_seen(path, W, H, every=0.2):
    """[(t, boxes in film pixels)] of what a face finder sees in the finished film, five looks a second."""
    from common import detect_faces
    w, h = 540, int(540 * H / W) // 2 * 2; k = W / w; out = []; n = 0
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={1 / every},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    while len(b := p.stdout.read(w * h * 3)) == w * h * 3:
        f = detect_faces(np.frombuffer(b, np.uint8).reshape(h, w, 3), 0.7)
        if f: out.append(((n + 0.5) * every, [[v * k for v in q] for q in f]))
        n += 1
    p.wait(); return out


def frames_gray(path, width=180):
    w, h = probe(path)[:2]; hh = int(round(width * h / w / 2) * 2)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={width}:{hh},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    n = len(raw) // (width * hh)
    return np.frombuffer(raw[: n * width * hh], np.uint8).reshape(n, hh, width).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("video")
    ap.add_argument("--no-asr", action="store_true"); ap.add_argument("--max", type=float, default=179, help="seconds; 179 = the 2:59 limit")
    ap.add_argument("--asr-model", default="small")
    a = ap.parse_args()
    plan = json.load(open(a.plan)); stem = os.path.splitext(a.video)[0]
    tm = json.load(open(stem + ".timing.json"))
    shots = plan["shots"]; W, H = tm["size"]; fps = tm["fps"]

    print("format")
    w, h, dur, has_audio, vfps = probe(a.video)
    full = plan.get("size", [1080, 1920])
    if [w, h] == full: OK(f"size {w}x{h}")
    elif [w, h] == [full[0] // 2, full[1] // 2] == [W, H]: WARN(f"size {w}x{h}: a --preview render — check the full render before delivering")
    else: FAIL(f"size {w}x{h}")
    (OK if abs(vfps - fps) < 0.01 else FAIL)(f"fps {vfps}")
    (OK if abs(dur - tm["total"]) < 0.15 else FAIL)(f"duration {dur:.2f}s vs timeline {tm['total']:.2f}s")
    (OK if dur <= a.max else FAIL)(f"length {dur:.1f}s ≤ {a.max:.0f}s")
    (OK if has_audio else FAIL)("audio track")
    sr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate,codec_name",
                         "-of", "csv=p=0", a.video], capture_output=True, text=True).stdout.strip()
    (OK if sr.split(",")[-1] in ("44100", "48000") else FAIL)(f"audio {sr} Hz (44.1 / 48 kHz: KakaoTalk and others play 96 kHz AAC at half speed — a deep, slowed voice)")

    tags = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_space,color_transfer,color_primaries",
                           "-of", "csv=p=0", a.video], capture_output=True, text=True).stdout.strip(", \n")
    (OK if tags.split(",") == ["bt709"] * 3 else FAIL)(f"colour tags {tags} (BT.709: untagged or HDR-tagged files shift colour between players)")

    print("loudness")
    li, pk = loudness(a.video)
    (OK if abs(li + 14) <= 1.5 else FAIL)(f"integrated {li:.1f} LUFS (target -14)")
    if pk is not None: (OK if pk <= -0.9 else FAIL)(f"true peak {pk:.1f} dBTP")

    mx = tm.get("mix")
    if mx:
        u, q = mx["music_under_db"], mx["music_silent"]
        (OK if 5 <= u <= 14 else WARN)(f"music {u:.1f} dB under the voice on a phone speaker (5 to 14: under 5 it covers words, over 14 it is not heard)")
        (OK if q <= 0.15 else WARN)(f"music stops for {q * 100:.0f} % of the film (15 at most: a stop is a joke only while it is rare)")

    print("narration")
    if a.no_asr:
        WARN("skipped (--no-asr)")
    else:
        from faster_whisper import WhisperModel
        m = WhisperModel(a.asr_model, device="cpu", compute_type="int8")
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                             capture_output=True).stdout
        audio = np.frombuffer(raw, np.float32)
        spoken_lines = None
        for i, (s, (t0, d)) in enumerate(zip(shots, tm["timeline"])):
            if not s.get("say"): continue
            seg = audio[int(t0 * 16000): int((t0 + d + 0.1) * 16000)]
            if s.get("voice_fx"):  # bent on purpose (an echo repeats the word): judge the line as it was spoken
                from render import load_plan, narration
                from voicefx import to16k
                if spoken_lines is None: spoken_lines = narration(*load_plan(a.plan))
                seg = to16k(spoken_lines[i] / (np.abs(spoken_lines[i]).max() + 1e-9) * 0.9)
            text = "".join(x.text for x in m.transcribe(seg, language=plan.get("voice", {}).get("lang", "ko"), vad_filter=False)[0])
            e = cer(s["say"], text)
            (OK if e <= 0.25 else FAIL)(f"shot {i + 1}: CER {e:.2f}  “{s['say']}” → “{text.strip()}”")

    print("captions")
    for i, (s, (t0, d)) in enumerate(zip(shots, tm["timeline"])):
        beats = (tm.get("beats") or [None] * len(shots))[i]
        if beats is None: beats = [[tm["lead"], d, s["cap"]]] if s.get("cap") else []
        for k, (b0, b1, c) in enumerate(beats):
            lines = c.replace("[", "").replace("]", "").split("\n")
            n = max(len(l) for l in lines); chars = sum(len(norm(l)) for l in lines)
            cps = chars / max(0.1, b1 - max(b0, 0 if s.get("caps") else tm["lead"]))
            msg = f"shot {i + 1}{'abcdefgh'[k] if len(beats) > 1 else ''}: {len(lines)} line(s), longest {n}, {cps:.1f} chars/s"
            wide = 6 if (s.get("style") or plan.get("style")) == "bar" else 0  # narrow letters on a strip: a whole spoken line fits
            if len(lines) > 2 or n > 18 + wide: FAIL(msg)
            elif cps > 14: FAIL(msg + " (too fast to read)")
            elif n > 16 + wide: WARN(msg)
            else: OK(msg)

    print("safe zone")
    zone = lambda b: (b[1] >= 0.075 * H and b[3] <= 0.80 * H and b[0] >= 0.03 * W and b[2] <= 0.97 * W
                      and (b[3] <= 0.52 * H or b[2] <= 0.90 * W))
    bx = tm["boxes"]; seen = set()
    items = [("title", bx["title"])] if bx.get("title") else []
    if bx.get("gauge"): items.append(("gauge", bx["gauge"]))
    items += [(f"caption shot {c['shot'] + 1}" + ("abcdefgh"[c["beat"]] if c.get("beat") else ""), c["box"]) for c in bx["captions"]]
    union = {}
    for c in bx["stickers"]:  # one line per shot: the union of everywhere its stickers went
        u = union.setdefault(c["shot"], list(c["box"]))
        u[:] = [min(u[0], c["box"][0]), min(u[1], c["box"][1]), max(u[2], c["box"][2]), max(u[3], c["box"][3])]
    items += [(f"stickers shot {k + 1}", u) for k, u in sorted(union.items())]
    for name, b in items:
        if name in seen and not name.startswith("stickers"): continue
        seen.add(name)
        rel = f"[{b[0] / W:.2f},{b[1] / H:.2f} – {b[2] / W:.2f},{b[3] / H:.2f}]"
        if zone(b): OK(f"{name} {rel}")
        elif name.startswith("stickers"): WARN(f"{name} {rel} under the Shorts UI")
        else: FAIL(f"{name} {rel} under the Shorts UI")

    print("frames")
    g = frames_gray(a.video)
    means = g.mean((1, 2))
    blk = np.where(means < 12)[0]
    (OK if len(blk) == 0 else FAIL)(f"black frames: {len(blk)}" + (f" at {blk[:5] / fps}" if len(blk) else ""))
    diff = np.abs(np.diff(g, axis=0)).mean((1, 2))
    cuts = set()
    for c in tm["cut_frames"]:
        for k in range(c - 3, c + int(0.4 * fps)): cuts.add(k)
    still = 0; longest = 0
    for x in diff:
        still = still + 1 if x < 0.12 else 0; longest = max(longest, still)
    (OK if longest / fps <= 1.2 else WARN)(f"longest frozen stretch {longest / fps:.2f}s")
    med = float(np.median(diff)) + 1e-6
    # a flicker goes and comes back: a jump on frame k answered by the opposite jump on k+1
    flick = []
    for k in range(1, len(g) - 1):
        if k in cuts or k + 1 in cuts: continue
        a1 = g[k] - g[k - 1]; a2 = g[k + 1] - g[k]
        back = float(np.mean(np.abs(a1 + a2))); jump = float(np.mean(np.abs(a1)))
        if jump > max(6.0, 6 * med) and back < 0.35 * jump: flick.append(k)
    (OK if not flick else FAIL)(f"flicker frames: {len(flick)}" + (f" at {[round(k / fps, 2) for k in flick[:6]]}" if flick else "")
                                + f" (median change {med:.2f})")

    print("looks")
    from render import FILTERS, look  # every colour look keeps a ramp in order: whites stay white, no wrap-around
    ramp = np.repeat(np.repeat(np.arange(256, dtype=np.uint8)[None, :, None], 3, 2), 2, 0)
    hues = np.array([[[255, 40, 40], [40, 255, 40], [40, 40, 255], [255, 255, 255], [250, 245, 235]]], np.uint8)
    for name in FILTERS:
        for gam in (1.0, 1.8):
            y = look(ramp, name, gam).astype(int).mean(2)[0]; hv = look(hues, name, gam).astype(int)
            bad = np.where(np.diff(y) < -1)[0]
            if len(bad) or hv[0, 3].mean() < 200 or hv[0, 4].mean() < 200:
                FAIL(f"look {name} gamma {gam}: ramp breaks at {bad[:3]} / white → {hv[0, 3]}")
    OK("looks keep order and white") if not any(f.startswith("look") for f in fails) else None

    print("retention")
    from retention import check as retain
    for lv, m in retain(plan, tm["timeline"]): {"ok": OK, "warn": WARN, "fail": FAIL}[lv](m)
    if plan.get("loop"):
        y0, y1 = int(0.28 * g.shape[1]), int(0.58 * g.shape[1])  # the picture between the overlays
        step = lambda p, q: float(np.abs(g[p, y0:y1] - g[q, y0:y1]).mean())
        seam = step(-1, 0); usual = max(step(k, k + 1) for k in range(int(min(1.0, tm["timeline"][0][1] - 0.1) * fps)))
        if shots[-1].get("join"): (OK if seam < max(8, 2 * usual) else FAIL)(f"loop: last frame → first frame differ by {seam:.1f}/255 (shot 1 moves up to {usual:.1f} a frame)")
        x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                                         capture_output=True).stdout, np.float32)
        db = lambda y: 20 * np.log10(np.sqrt((y ** 2).mean()) + 1e-9)
        end, body = db(x[-6400:-800]), db(x)
        (OK if end > body - 22 else FAIL)(f"loop: the last 0.4 s is at {end:.0f} dB against {body:.0f} dB overall (no silence at the seam)")

    print("faces")
    import cover as coverlib
    cov = tm["boxes"].get("covers", []); want = [i for i, s in enumerate(plan["shots"]) if coverlib.spec(s, plan)]; own = [i for i in want if coverlib.spec(plan["shots"][i], {})]
    for i in own:
        r = [c for c in cov if c["shot"] == i]; got = sum(bool(c["boxes"]) for c in r)
        (OK if r and got == len(r) else FAIL if not got else WARN)(f"cover: shot {i + 1} has a face covered in {got} of {len(r)} looked-at frames" + ("" if got else " — give it `points`"))
    bare = {}
    for t, bx in faces_seen(a.video, W, H):
        i = max(k for k, (t0, _) in enumerate(tm["timeline"]) if t0 <= t + 1e-3)
        near = min((c for c in cov if abs(c["t"] - t) < 0.12), key=lambda c: abs(c["t"] - t), default={"boxes": []})["boxes"]
        for x, y, w, h in bx:
            if not any(b[0] - w * 0.2 <= x + w / 2 <= b[2] + w * 0.2 and b[1] - h * 0.2 <= y + h / 2 <= b[3] + h * 0.2 for b in near): bare.setdefault(i, []).append(t)
    for i, ts in sorted(bare.items()):
        if len(ts) < 2: continue  # one frame alone is a thing that looks like one
        if i in want: FAIL(f"cover: shot {i + 1} is meant to hide faces and shows one at {ts[0]:.1f}s ({len(ts)} looks)")
        else: WARN(f"a face is in the open: shot {i + 1}, {ts[0]:.1f}s ({len(ts)} looks) — theirs to decide: cover it, or say it stays")
    if not any(len(v) > 1 for v in bare.values()): OK("no face in the open")

    print("tone")
    from tone import check_lines
    res = check_lines(plan, tm.get("voice_secs"))
    for lv, m in res: (FAIL if lv == "fail" else WARN)(m)
    if not res: OK(f"tone {plan.get('tone', 'mz')}")

    print(f"\n{len(fails)} fail, {len(warns)} warn")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

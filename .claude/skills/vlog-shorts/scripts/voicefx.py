#!/usr/bin/env python3
"""The clip's own voices: cleaned and levelled (on by default), and bent for a joke (`voice_fx`, once or twice a film).

  python3 <skill>/scripts/voicefx.py plan.json [N ...]   # each real voice over the room, before → after; --hear, --out DIR
  python3 <skill>/scripts/voicefx.py --list              # the effects

clean: the room (fan, hum, hiss, a cloth on a mat) is learnt from the seconds around the line and turned down, what sits
between the words is turned down further, then rumble out, presence up, light compression, one loudness for every voice.
Code only (numpy, scipy, ffmpeg's own filters): nothing to install, nothing sent anywhere."""
import argparse, json, os, subprocess, sys
import numpy as np
from scipy.signal import istft, stft
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from tts import SR

LEVEL = 0.16      # RMS of the spoken part, about what our narration sits at
FLOOR = 9.0       # dB: the most a noisy band is turned down while someone speaks
CONTEXT = 8.0     # seconds of the clip read on each side of a line, to learn the room from


def ff(x, chain):
    p = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", chain, "-ar", str(SR),
                        "-ac", "1", "-f", "f32le", "-"], input=np.asarray(x, np.float32).tobytes(), capture_output=True)
    if p.returncode: raise SystemExit(f"voicefx: ffmpeg {chain}: {p.stderr.decode()[-300:]}")
    return np.frombuffer(p.stdout, np.float32).copy()


def to16k(x):
    return np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-ar", "16000", "-f", "f32le", "-"],
                                        input=np.asarray(x, np.float32).tobytes(), capture_output=True, check=True).stdout, np.float32)


def fit(x, n): return x[:n] if len(x) >= n else np.pad(x, (0, n - len(x)))


# ============================== clean ==============================
def voiced(x, hop=0.01):
    """0–1 every 10 ms: how much this moment repeats itself at a speaking pitch (75–400 Hz). Cloth and clatter do not."""
    from scipy.signal import butter, sosfiltfilt
    d = 4; y = sosfiltfilt(butter(4, [90, 1500], "bandpass", fs=SR, output="sos"), x)[::d]; sr = SR / d
    w, h = int(0.04 * sr), hop * sr; lo, hi = int(sr / 400), int(sr / 75); out = []
    for i in range(int(len(y) / h)):
        f = y[int(i * h): int(i * h) + w]
        if len(f) < w or not f.any(): out.append(0.0); continue
        f = (f - f.mean()) * np.hanning(w); s = np.abs(np.fft.rfft(f, 2 * w)) ** 2; r = np.fft.irfft(s)
        ref = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(w), 2 * w)) ** 2)
        out.append(float(np.clip((r[lo:hi] / (r[0] + 1e-12) / (ref[lo:hi] / ref[0])).max(), 0, 1)))
    return np.array(out)


def speaking(x):
    """0–1 per sample: 1 while someone speaks (voiced and near the loudest), opened 120 ms early and held 180 ms."""
    hop = 0.01; v = voiced(x, hop); h = hop * SR
    if not len(v): return np.ones(len(x))
    e = np.array([np.sqrt(np.mean(x[int(i * h): int(i * h) + int(h)] ** 2) + 1e-14) for i in range(len(v))])
    on = (v > 0.55) & (e > np.percentile(e, 97) * 10 ** (-26 / 20))
    on = np.convolve(on, np.ones(3), "same") >= 2
    g = np.zeros(len(on))
    for i in np.flatnonzero(on): g[max(0, i - 12): i + 19] = 1
    g = np.convolve(np.pad(g, 4, mode="edge"), np.ones(9) / 9, "valid")
    return np.interp(np.arange(len(x)) / h, np.arange(len(g)) + 0.5, g)


def denoise(x, room, gate, strength=1.0):
    """Decision-directed Wiener gain. The noise is the mean spectrum of `room` wherever nobody speaks (`gate` < 0.1), so
    a cloth or a glove on a mat counts, not only the hiss of the quietest moment. The floor keeps it from turning to water."""
    N, H = 1536, 384
    S = stft(x, SR, nperseg=N, noverlap=N - H)[2]; R = np.abs(stft(room, SR, nperseg=N, noverlap=N - H)[2]) ** 2
    band = R[int(150 * N / SR): int(6000 * N / SR)].sum(0); live = band > band.max() * 1e-9
    idle = live & (np.interp(np.arange(R.shape[1]) * H, np.arange(len(gate)), gate) < 0.1)
    if idle.sum() * H < 0.4 * SR:  # they never stop talking: the quietest 30 %
        idle = np.zeros(len(band), bool); order = np.flatnonzero(live)[np.argsort(band[live])]; idle[order[: max(8, int(0.3 * len(order)))]] = True
    noise = np.convolve(np.pad(R[:, idle].mean(1), 1, mode="edge"), np.ones(3) / 3, "valid") * 1.8 + 1e-14
    floor = 10 ** (-FLOOR * strength / 20); P = np.abs(S) ** 2; G = np.empty_like(P); prev = np.zeros(P.shape[0])
    for k in range(P.shape[1]):
        post = P[:, k] / noise; prior = 0.94 * prev + 0.06 * np.maximum(post - 1, 0)
        g = prior / (1 + prior); prev = g * g * post; G[:, k] = np.maximum(g, floor)
    return fit(istft(S * G, SR, nperseg=N, noverlap=N - H)[1].astype(np.float32), len(x))


def clean(ctx, i0, n, strength=1.0):
    """The line ctx[i0:i0+n], cleaned. `ctx` is the clip's sound around it."""
    ctx = np.asarray(ctx, np.float32)
    if strength <= 0 or not ctx.any(): return fit(ctx[i0:i0 + n], n)
    pad = int(0.25 * SR); a, b = max(0, i0 - pad), min(len(ctx), i0 + n + pad)
    gate = speaking(ctx); y = denoise(ctx[a:b], ctx, gate, strength); gate = gate[a:b]
    y = y * 10 ** (-10 * strength / 20 * (1 - gate))
    y = ff(y, "highpass=f=90,highpass=f=90,equalizer=f=260:t=q:w=1:g=-2,equalizer=f=3200:t=q:w=0.9:g=2.5")
    return level(fit(y[i0 - a:], n), gate[i0 - a: i0 - a + n])


def level(x, gate=None):
    """One loudness for every voice: gentle compression, the spoken part at LEVEL, soft peaks."""
    n = len(x); peak = np.abs(x).max()
    if peak < 1e-6: return x
    y = fit(ff(x / peak * 0.8, "acompressor=threshold=0.09:ratio=3:attack=6:release=120:makeup=1"), n)
    on = (gate if gate is not None else np.ones(n)) > 0.5
    if on.sum() < 0.05 * SR: on = np.ones(n, bool)
    y = y / (np.sqrt(np.mean(y[on[:n]] ** 2)) + 1e-9) * LEVEL
    return soft(y)


def soft(y, knee=0.6, top=0.92):
    a = np.abs(y); return np.where(a > knee, np.sign(y) * (knee + (top - knee) * np.tanh((a - knee) / (top - knee))), y).astype(np.float32)


# ============================== effects ==============================
def _shift(x, semi, formant="shifted"): return fit(ff(x, f"rubberband=pitch={2 ** (semi / 12):.5f}:formant={formant}"), len(x))


def _melt(x, amt):
    """A tape running down: speed and pitch sink to `end` of normal over the range (it gets longer)."""
    e = max(0.25, 1 - 0.5 * amt); u = np.arange(len(x)) / len(x); t = np.log(1 / (1 - (1 - e) * u)) / (1 - e) * len(x)
    n = int(np.log(1 / e) / (1 - e) * len(x)); pos = np.interp(np.arange(n), t, np.arange(len(x)))
    return np.interp(pos, np.arange(len(x)), x).astype(np.float32)


def _stutter(x, amt):
    """The first syllable, three more times: 지-지-지-지각이다."""
    k = min(len(x), int(0.15 * SR)); s = x[:k].copy(); f = int(0.012 * SR); s[-f:] *= np.linspace(1, 0, f); s[:f] *= np.linspace(0, 1, f)
    return np.concatenate([s] * max(1, round(3 * amt)) + [x])


def _echo(x, amt):
    y = np.pad(x, (0, int(2.2 * SR))); return ff(y, f"aecho=1:0.9:380|760|1140|1520:{0.55 * amt:.2f}|{0.36 * amt:.2f}|{0.22 * amt:.2f}|{0.12 * amt:.2f}")


def _cave(x, amt):
    rng = np.random.default_rng(3); n = int(1.6 * SR); ir = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 4.2); ir = ff(ir.astype(np.float32), "lowpass=f=3800,highpass=f=180")
    m = len(x) + n; w = np.fft.irfft(np.fft.rfft(x, 2 * m) * np.fft.rfft(ir, 2 * m))[:m]
    return (np.pad(x, (0, n)) * 0.8 + w / (np.abs(w).max() + 1e-9) * np.abs(x).max() * 0.55 * amt).astype(np.float32)


def _robot(x, amt):
    t = np.arange(len(x)) / SR; y = x * (1 - 0.8 * amt + 0.8 * amt * np.sign(np.sin(2 * np.pi * 70 * t)))
    return ff(y.astype(np.float32), "aecho=0.8:0.7:11|17:0.5|0.4,lowpass=f=6500")


FX = {  # name: (function(x, amount), what it is for)
    "chipmunk": (lambda x, a: _shift(x, 7 * a), "높고 빠른 다람쥐 목소리 — 자신만만한 말, 신난 말"),
    "monster": (lambda x, a: _shift(x, -6 * a), "낮은 괴물 목소리 — 으름장, 배고픔"),
    "melt": (_melt, "테이프가 늘어지듯 느려지고 낮아짐 — 포기, 방전, 당황 (컷이 조금 길어짐)"),
    "stutter": (_stutter, "첫 글자 반복 — 당황, 렉 걸림 (컷이 조금 길어짐)"),
    "echo": (_echo, "메아리 — 끝나지 않는 일, 충격적인 숫자"),
    "cave": (_cave, "텅 빈 동굴 — 혼잣말, 정적"),
    "phone": (lambda x, a: ff(x, "highpass=f=420,highpass=f=420,lowpass=f=2900,lowpass=f=2900,acompressor=threshold=0.05:ratio=8:makeup=3,asoftclip=type=tanh"), "전화기 너머 목소리 — 회상, 제보"),
    "megaphone": (lambda x, a: ff(x * 3, "highpass=f=500,lowpass=f=4200,equalizer=f=1700:t=q:w=1:g=9,asoftclip=type=hard,aecho=0.8:0.6:45:0.25"), "확성기 — 선언, 공지"),
    "robot": (_robot, "로봇 — 영혼 없는 대답"),
    "wobble": (lambda x, a: ff(x, f"vibrato=f=6:d={min(1, 0.6 * a):.2f}"), "흔들리는 목소리 — 떨림, 힘 빠짐"),
}
LONGER = ("melt", "stutter")


def spec(fx):
    """"melt" | {"kind", "at", "until", "amount"} | a list of those → a list of dicts."""
    fx = fx if isinstance(fx, list) else [fx] if fx else []
    fx = [{"kind": f} if isinstance(f, str) else f for f in fx]
    for f in fx:
        if f.get("kind") not in FX: raise SystemExit(f"voice_fx: no effect '{f.get('kind')}' (have: {', '.join(FX)})")
    return fx


def span(f, n):
    a = int(max(0, f.get("at", 0)) * SR); b = int(min(n, f["until"] * SR)) if f.get("until") else n
    if a >= b: raise SystemExit(f"voice_fx: {f['kind']} at {f.get('at', 0)}s starts after its end ({b / SR:.2f}s)")
    return a, b


def extra(fx, secs):
    """How many seconds longer the voice gets, so the shot can wait for it."""
    out = 0.0
    for f in spec(fx):
        a, b = span(f, int(secs * SR)); m = f.get("amount", 1.0)
        if f["kind"] == "melt": e = max(0.25, 1 - 0.5 * m); out += (np.log(1 / e) / (1 - e) - 1) * (b - a) / SR
        if f["kind"] == "stutter": out += max(1, round(3 * m)) * min(b - a, int(0.15 * SR)) / SR
    return out


def apply(x, fx):
    """The effects on their seconds of x (counted before anything got longer); echoes ring on past the end."""
    fx = sorted(spec(fx), key=lambda f: f.get("at", 0), reverse=True); n = len(x)
    for f in fx:
        a, b = span(f, n); part = x[a:b]; y = FX[f["kind"]][0](part, f.get("amount", 1.0)); r0 = np.sqrt(np.mean(part ** 2)) + 1e-9
        body = y[: len(part)] if f["kind"] not in LONGER else y
        y = y * min(4.0, r0 / (np.sqrt(np.mean(body ** 2)) + 1e-9))
        k = int(0.008 * SR); rest = x[b:]
        if len(y) > len(part) and f["kind"] not in LONGER:  # a ringing tail lies over what comes after
            tail = y[len(part):]; m = max(len(rest), len(tail)); x = np.concatenate([x[:a], y[: len(part)], fit(rest, m) + fit(tail, m)])
        else: x = np.concatenate([x[:a], y, rest])
        if a > k: x[a - k:a + k] *= 1 - 0.7 * np.hanning(2 * k)[: len(x[a - k:a + k])]
    return soft(x)


# ============================== report ==============================
def snr(x, gate):
    """dB between the spoken part and what is left between the words (None when nobody pauses)."""
    on, off = gate > 0.9, gate < 0.1
    if on.sum() < 0.1 * SR or off.sum() < 0.1 * SR: return None
    return 10 * np.log10((np.mean(x[on] ** 2) + 1e-12) / (np.mean(x[off] ** 2) + 1e-12))


def report(job):
    path, i, out, hear, strength = job
    import re, soundfile as sf
    from render import live_voice, load_plan, orig_audio, resolve
    plan, base = load_plan(path); s = plan["shots"][i - 1]
    if strength is not None: s["clean"] = strength
    t, rate = s.get("in", 0), s.get("rate", 1.0); d = (s["out"] - t) / rate; k = float(s.get("clean", plan.get("clean", 1.0)))
    raw, done, final = live_voice(s, base, plan, d, parts=True)
    lead = min(t / rate, CONTEXT); ctx = orig_audio(resolve(base, s["src"]), t - lead * rate, d + lead + CONTEXT, rate); g = speaking(ctx)
    q = snr(ctx, g), snr(clean(ctx, 0, len(ctx), k), g)
    line = f"{i:2d} {os.path.basename(s['src'])} {d:4.1f}s  clean {k:.1f}  voice over room " + (f"{q[0]:4.1f} → {q[1]:4.1f} dB" if q[0] is not None else "(no pause near it)")
    if s.get("voice_fx"): line += f"  fx {', '.join(f['kind'] for f in spec(s['voice_fx']))} → {len(final) / SR:.2f}s"
    if hear:
        from faster_whisper import WhisperModel
        from check import cer
        m = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=1); res = []
        ref = re.sub(r"\(.*?\)|[^\w\s%.]", "", " ".join(c["text"] for c in s.get("caps") or [{"text": s.get("cap", "")}]))
        for z in (raw / (np.abs(raw).max() + 1e-9) * 0.9, done):
            h = "".join(w.text for w in m.transcribe(to16k(z), language="ko", beam_size=5)[0]).strip()
            res.append((cer(ref, h), h))
        line += f"\n     heard raw {res[0][0]:.2f} “{res[0][1]}” · clean {res[1][0]:.2f} “{res[1][1]}”" + ("   ← clean less" if res[1][0] > res[0][0] + 0.1 else "")
    if out:
        os.makedirs(out, exist_ok=True)
        for tag, z in (("raw", raw / (np.abs(raw).max() + 1e-9) * 0.9), ("clean", done)) + ((("fx", final),) if s.get("voice_fx") else ()): sf.write(os.path.join(out, f"{i:02d}-{tag}.wav"), z, SR)
    return line


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan", nargs="?"); ap.add_argument("shots", nargs="*", type=int); ap.add_argument("--list", action="store_true")
    ap.add_argument("--out", help="write the raw, cleaned and bent voice of each shot here")
    ap.add_argument("--hear", action="store_true", help="does Whisper still hear the caption after the clean-up? (else give that shot a lower `clean`)")
    ap.add_argument("--clean", type=float, help="try this strength (0–1) instead of the plan's")
    a = ap.parse_args()
    if a.list or not a.plan:
        for k, (_, d) in FX.items(): print(f"  {k:10s} {d}")
        return
    from multiprocessing import Pool
    from render import load_plan
    jobs = [(a.plan, i, a.out, a.hear, a.clean) for i, s in enumerate(load_plan(a.plan)[0]["shots"], 1) if s.get("speech") and (not a.shots or i in a.shots)]
    with Pool(min(3, max(1, (os.cpu_count() or 2) - 1))) as pool:
        for line in pool.imap(report, jobs): print(line, flush=True)


if __name__ == "__main__": main()

#!/usr/bin/env python3
"""Comedy and emphasis sounds, synthesised (no samples, no licence): a shot's `sfx: [{"kind": "thud", "at": 0.8}]`.

Usage: python3 <skill>/scripts/sfx.py out/sfx          # one WAV per kind, to listen to
       python3 <skill>/scripts/sfx.py --list

One sound per joke, on the word or the cut that lands it. Each is mono float32 at 44.1 kHz, peak 1.0; render.py mixes it
at the kind's own level (LEVEL) times the entry's `gain`.
"""
import os, sys
import numpy as np

SR = 44100


def _t(d): return np.arange(int(d * SR)) / SR
def _tone(f, t): return np.sin(2 * np.pi * np.cumsum(np.broadcast_to(f, t.shape)) / SR)
def _noise(n, seed=3): return np.random.default_rng(seed).standard_normal(n)


def _band(x, lo, hi):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(X * ((f >= lo) & (f <= hi)), len(x))


def _reverb(x, secs=0.6, mix=0.3, seed=5):
    n = int(secs * SR); ir = _band(_noise(n, seed), 200, 5000) * np.exp(-np.arange(n) / SR * 7 / secs)
    ir /= np.sqrt((ir ** 2).sum()) + 1e-9; m = len(x) + n
    wet = np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(ir, m), m)
    return np.concatenate([x, np.zeros(n)]) + wet * mix


def thud():      # a deadpan low hit: the punchline stamp
    t = _t(0.7); y = _tone(48 + 95 * np.exp(-t * 26), t) * np.exp(-t * 6.5)
    y = np.tanh(y * 2.4) + 0.5 * _band(_noise(len(t)), 80, 1800) * np.exp(-t * 55)
    return _reverb(y, 0.7, 0.35)


def ding():      # right answer, exact number
    t = _t(1.0); return sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1318.5, 1, 5), (2637, .5, 7), (3951, .2, 11)))


def buzz():      # wrong answer
    t = _t(0.55); y = np.sign(_tone(118, t)) + np.sign(_tone(124.5, t)); return _band(y, 60, 3200) * np.minimum(1, (0.55 - t) / 0.05)


def scratch():   # record scratch: stop everything
    t = _t(0.42); w = np.abs(np.sin(2 * np.pi * (3.2 * t + 5 * t * t))); y = np.zeros(len(t)); n = _noise(len(t))
    for k in range(6):
        lo = 500 + 620 * k; y += _band(n, lo, lo + 900) * np.exp(-((w * 5 - k) ** 2))
    return y * (0.25 + w) * np.minimum(1, (0.42 - t) / 0.03)


def boing():     # something bends that should not
    t = _t(0.75); return _tone(190 + 150 * np.exp(-t * 3) * np.sin(2 * np.pi * 13 * t) + 90 * t, t) * np.exp(-t * 4.5)


def wah():       # sad trombone, three falling notes
    out = []
    for i, (f, d) in enumerate(((233, .24), (220, .24), (196, .75))):
        t = _t(d); vib = 1 + (0.022 * np.sin(2 * np.pi * 5.5 * t) if i == 2 else 0) - (0.05 * t if i == 2 else 0)
        y = sum(np.sin(2 * np.pi * np.cumsum(f * k * vib * np.ones(len(t))) / SR) / k ** 1.2 for k in range(1, 9))
        out.append(y * np.minimum(1, t / 0.03) * np.minimum(1, (d - t) / 0.05))
    return np.concatenate(out)


def horror():    # a cluster stab with a low swell: the picture suddenly looks like another genre
    t = _t(1.5); y = sum(_tone(f * (1 + 0.004 * np.sin(2 * np.pi * (5 + i) * t)), t) for i, f in enumerate((622, 659, 698, 932, 988)))
    return _reverb(np.tanh(y * 0.5) * np.exp(-t * 2.2) + _tone(41, t) * np.minimum(1, t * 4) * np.exp(-t * 1.3) * 1.2, 0.9, 0.5)


def riser():     # 1.2 s up to a reveal: end it on the cut
    t = _t(1.2); x = t / 1.2; return (_band(_noise(len(t)), 900, 9000) * x ** 2 * 0.5 + _tone(220 * 2 ** (2 * x), t) * x ** 2 * 0.6) * np.minimum(1, (1.2 - t) / 0.02)


def drum():      # a drum roll, 1.2 s, crash-free
    n = int(1.2 * SR); y = np.zeros(n + SR); h = _t(0.09); hit = _band(_noise(len(h), 9), 180, 6000) * np.exp(-h * 45)
    for i, s in enumerate(np.arange(0, 1.2, 0.043)): k = int(s * SR); y[k:k + len(hit)] += hit * (0.4 + 0.6 * s / 1.2) * (1 if i % 2 else 0.8)
    return y[:n + int(0.1 * SR)]


def tada():      # the reveal lands
    y = np.zeros(int(1.5 * SR))
    for s, notes, d in ((0, (523, 659, 784), 9), (0.13, (698, 880, 1047, 1397), 3.2)):
        t = _t(1.5 - s); k = int(s * SR)
        for f in notes: y[k:k + len(t)] += sum(np.sin(2 * np.pi * f * h * t) / h ** 1.5 for h in range(1, 6)) * np.exp(-t * d)
    return y


def charge():    # power up: a gauge fills
    t = _t(0.95); x = t / 0.95; step = np.floor(x * 12) / 12
    return (np.sign(_tone(330 * 2 ** (step * 2), t)) * 0.4 + _tone(330 * 2 ** (step * 2 + 1), t) * 0.6) * (0.5 + 0.5 * x) * np.minimum(1, (0.95 - t) / 0.06)


def drain():     # power down: a gauge empties
    t = _t(0.8); return np.tanh(_tone(520 * 2 ** (-2.6 * t / 0.8), t) * 1.6) * np.minimum(1, (0.8 - t) / 0.1)


def alarm():     # low battery: two short beeps
    t = _t(0.5); return np.sign(np.sin(2 * np.pi * 988 * t)) * ((t % 0.25) < 0.12)


def tick():
    t = _t(0.05); return _band(_noise(len(t), 2), 1500, 9000) * np.exp(-t * 130)


def heart():     # two heartbeats
    y = np.zeros(int(1.3 * SR)); t = _t(0.25); b = _tone(42 + 40 * np.exp(-t * 30), t) * np.exp(-t * 16)
    for s, a in ((0, 1), (.24, .7), (.8, 1), (1.04, .7)): k = int(s * SR); y[k:k + len(b)] += b * a
    return y


def pop():       # something appears
    t = _t(0.13); return _tone(520 + 900 * np.exp(-((t - 0.05) / 0.03) ** 2), t) * np.minimum(1, t / 0.004) * np.exp(-t * 26)


def twinkle():   # sparkle: a quick run of small bells
    y = np.zeros(int(1.1 * SR)); t = _t(0.7)
    for i, f in enumerate((2093, 2637, 3136, 4186)): k = int(i * 0.06 * SR); y[k:k + len(t)] += (np.sin(2 * np.pi * f * t) + .3 * np.sin(2 * np.pi * f * 2.76 * t)) * np.exp(-t * 9)
    return y


def swish():     # something passes quickly
    t = _t(0.34); x = t / 0.34; n = _noise(len(t), 4); y = sum(_band(n, 500 + 700 * k, 1300 + 900 * k) * np.exp(-((x - .2 - .1 * k) / .16) ** 2) for k in range(6)); return y * np.sin(np.pi * x)


def shutter():   # a camera: two clicks
    y = np.zeros(int(0.22 * SR)); h = _t(0.05); n = _band(_noise(len(h), 6), 900, 8000) * np.exp(-h * 95)
    for s, a in ((0, 1), (.09, .8)): k = int(s * SR); y[k:k + len(h)] += n * a
    return y


def click():     # a mouse: down, up
    y = np.zeros(int(0.14 * SR)); h = _t(0.02)
    for s, f, a in ((0, 2600, 1), (.085, 3300, .6)): k = int(s * SR); y[k:k + len(h)] += np.sin(2 * np.pi * f * h) * np.exp(-h * 420) * a
    return y


# mixing level per kind (the voice peaks at 0.9)
LEVEL = {"thud": .55, "ding": .26, "buzz": .22, "scratch": .5, "boing": .32, "wah": .3, "horror": .5, "riser": .34, "drum": .34,
         "tada": .3, "charge": .22, "drain": .26, "alarm": .14, "tick": .3, "heart": .6, "pop": .22, "twinkle": .16, "swish": .24, "shutter": .3, "click": .3}


def make(kind):
    if kind not in LEVEL: raise SystemExit(f"sfx kind {kind!r}: have {', '.join(LEVEL)}")
    y = np.asarray(globals()[kind](), np.float64); k = 64; y[-k:] *= np.linspace(1, 0, k)
    return (y / (np.abs(y).max() + 1e-9)).astype(np.float32)


if __name__ == "__main__":
    if "--list" in sys.argv or len(sys.argv) < 2: print("\n".join(LEVEL)); sys.exit()
    import soundfile as sf
    os.makedirs(sys.argv[1], exist_ok=True)
    for k in LEVEL:
        y = make(k); sf.write(os.path.join(sys.argv[1], k + ".wav"), y * 0.7, SR); print(f"{k:8s} {len(y) / SR:.2f}s")

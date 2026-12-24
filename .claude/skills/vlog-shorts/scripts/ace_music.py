#!/usr/bin/env python3
"""A whole tune with a melody, from ACE-Step 1.5 (free, local, CPU): the default music (the owner, 2026-12-23).

  python3 ace_music.py --prompt "playful funk pop instrumental, bouncy slap bass, handclaps, catchy whistled hook" \
      --seconds 78 --out music/bgm.wav [--bpm 112] [--key "F major"] [--seed 7]

Then `music: {file: music/bgm.wav, offset: 1.0, bpm: <printed>}`. Say the genre, three or four instruments, who carries the
MELODY ("catchy whistled hook"), and the feel. Always instrumental: a sung line would fight the narration.

Code and weights MIT (ACE-Step 1.5; the port acestep.cpp is MIT); its model card allows commercial use of what it makes.
Needs `setup.sh --ace` once (5.6 GB of models, a C++ build). On 4 CPU cores a 20 s tune took 5 to 6 minutes, longer ones more:
run it in the background. The film's cut points do not move, so `render.py … --sound` puts the tune in without a new render.
"""
import argparse, json, os, shutil, signal, subprocess, sys, tempfile, time
import numpy as np, soundfile as sf

HOME = os.environ.get("ACESTEP_HOME", os.path.expanduser("~/.cache/vlog-shorts/acestep"))
BIN = os.environ.get("ACESTEP_BIN", os.path.join(HOME, "acestep.cpp", "build"))
LM, DIT = "acestep-5Hz-lm-1.7B-Q8_0.gguf", "acestep-v15-turbo-Q8_0.gguf"
TAIL = 10.0  # the model writes an ending: ask for more than the film needs and cut before it


def missing():
    """The first file ACE-Step still needs, or None when it can run."""
    return next((f for f in (os.path.join(BIN, "ace-lm"), os.path.join(BIN, "ace-synth"), os.path.join(HOME, LM), os.path.join(HOME, DIT)) if not os.path.exists(f)), None)


def run(cmd, cwd):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if p.returncode == -signal.SIGILL and "ACESTEP_BIN" not in os.environ:  # built for another CPU (a cloud machine started from a saved copy)
        print("  this machine's CPU is not the one ACE-Step was built on: building again (about a minute)", flush=True)
        old = BIN + ".old"; shutil.rmtree(old, ignore_errors=True); os.rename(BIN, old)  # kept until the new one is there
        if subprocess.run(["bash", os.path.join(os.path.dirname(os.path.abspath(__file__)), "setup.sh"), "--ace-build"]).returncode:
            shutil.rmtree(BIN, ignore_errors=True); os.rename(old, BIN); raise SystemExit("ACE-Step could not be built again on this machine (the message above says why); the old build is still there")
        shutil.rmtree(old, ignore_errors=True)
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if p.returncode or "FATAL" in p.stderr + p.stdout: raise SystemExit("ACE-Step failed:\n" + (p.stderr + p.stdout)[-1500:])


def make(prompt, seconds, out, bpm=0, key="", seed=7):
    if missing(): raise SystemExit(f"missing {missing()} — bash scripts/setup.sh --ace (or set ACESTEP_HOME / ACESTEP_BIN)")
    req = {"caption": prompt, "lyrics": "[Instrumental]", "duration": round(seconds + TAIL), "timesignature": "4", "seed": seed,
           "inference_steps": 8, "output_format": "wav16", "lm_model": LM, "synth_model": DIT}
    if bpm: req["bpm"] = bpm
    if key: req["keyscale"] = key
    with tempfile.TemporaryDirectory() as d:
        json.dump(req, open(os.path.join(d, "t.json"), "w")); t = time.time()
        run([os.path.join(BIN, "ace-lm"), "--models", HOME, "--request", "t.json"], d); got = json.load(open(os.path.join(d, "t0.json")))
        print(f"  written in {time.time() - t:.0f}s: {got.get('bpm')} bpm, {got.get('keyscale')}", flush=True)
        run([os.path.join(BIN, "ace-synth"), "--models", HOME, "--request", "t0.json"], d)
        x, sr = sf.read(os.path.join(d, "t00.wav"), dtype="float32")
    loud = np.sqrt(np.convolve((x ** 2).mean(1), np.ones(sr // 10) / (sr // 10), "same")); on = np.flatnonzero(loud > loud.max() * 0.03)
    x = x[max(0, on[0] - sr // 50): on[-1]]; have = len(x) / sr
    if have < seconds: print(f"  only {have:.1f}s of music for {seconds:.0f}s: the film will loop it — try another --seed")
    x = x[: int((seconds + 2) * sr)]; os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True); sf.write(out, x, sr)
    print(f"wrote {out}  {len(x) / sr:.1f}s  in {time.time() - t:.0f}s\nplan.json: \"music\": {{\"file\": \"{out}\", \"offset\": 1.0, \"bpm\": {got.get('bpm') or 0}}}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prompt", required=True); ap.add_argument("--seconds", type=float, default=30); ap.add_argument("--out", default="music/bgm.wav")
    ap.add_argument("--bpm", type=int, default=0); ap.add_argument("--key", default=""); ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(); make(a.prompt, a.seconds, a.out, a.bpm, a.key, a.seed)

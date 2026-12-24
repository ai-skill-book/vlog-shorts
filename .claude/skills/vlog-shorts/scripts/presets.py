#!/usr/bin/env python3
"""What there is to choose from — voices, music, tones (lib/presets.json) — with samples to listen to.

Usage:
  python3 <skill>/scripts/presets.py voices                         # list
  python3 <skill>/scripts/presets.py voices --sample "오늘 뭐 먹지?"   # out/presets/voices.mp3: each voice says it, in list order
  python3 <skill>/scripts/presets.py music                          # list
  python3 <skill>/scripts/presets.py music --sample folk,lofi,pop   # out/presets/music-<id>.mp3, 12 s each, and music.mp3 joined.
                                                                    #   ACE-Step takes minutes a preset: each is made once and kept
  python3 <skill>/scripts/presets.py music --use folk --seconds 34  # the chosen preset's full tune (ACE-Step; Magenta RT 2 where it is not set up)
  python3 <skill>/scripts/presets.py tones                          # list with example lines
  python3 <skill>/scripts/presets.py sets                           # whole looks: the plan keys of each, and the tone / voice / music it goes with
"""
import argparse, json, os, subprocess, sys, zlib
import numpy as np, soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HERE, SR  # noqa: E402
import ace_music  # noqa: E402
import tts  # noqa: E402

P = tts.PRESETS


def mp3(x, path, sr=SR):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".wav"; sf.write(tmp, x, sr)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-b:a", "160k", path], check=True); os.remove(tmp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["voices", "music", "tones", "sets"])
    ap.add_argument("--sample", nargs="?", const="", help="voices: the line to say; music: ids (default all)")
    ap.add_argument("--use", help="music: generate the full track for this preset with music_pick.py")
    ap.add_argument("--seconds", type=float, default=34); ap.add_argument("--seed", type=int, default=7, help="music --use: another tune of the same preset"); ap.add_argument("--out", default="out/presets")
    ap.add_argument("--file", default="music/bgm.wav", help="music --use: where the tune goes")
    a = ap.parse_args()
    items = P[a.kind]

    if a.kind == "tones":
        for k, t in items.items():
            print(f"{k:7s} {t['label']}{' (기본)' if t.get('default') else ''} — {t['desc']}")
            for e in t["examples"]: print(f"          “{e}”")
        return

    if a.kind == "sets":
        for k, t in items.items():
            print(f"{k:9s} {t['label']} — {t['desc']}"); top = {x: v for x, v in t["set"].items() if x not in ("label", "sub_color")}
            print("          plan.json:", json.dumps(top, ensure_ascii=False)); print("          title:", json.dumps({"kicker_color": t["set"]["label"], **({"sub_color": t["set"]["sub_color"]} if "sub_color" in t["set"] else {})}), " goes with:", json.dumps(t["goes_with"]))
        return

    if a.kind == "voices":
        for k, v in items.items():
            print(f"{k:10s} {v['label']} — {v['desc']}  [{v['engine']} {v['name']}]")
        if a.sample is None: return
        line = a.sample or "오늘 여기 진짜 미쳤다, 무조건 또 온다!"
        clips = tts.lines([(tts.resolve(k), line, 0) for k in items], os.path.join("cache", "voice"))
        gap = np.zeros(int(0.7 * SR), np.float32)
        mp3(np.concatenate([c for x in clips for c in (x, gap)]), os.path.join(a.out, "voices.mp3"))
        print(f"wrote {a.out}/voices.mp3 — order: {', '.join(items)}")
        return

    for k, m in items.items():
        print(f"{k:8s} {m['label']} — {m['desc']}  (~{m['bpm']} bpm)")
    if a.use:
        m = items[a.use]; out = a.file
        if not ace_music.missing():
            ace_music.make(m["tune"], a.seconds, out, m["bpm"], m["key"], a.seed); return
        print("ACE-Step is not set up (setup.sh --ace): Magenta RT 2 instead — credit Google in the post", flush=True)
        subprocess.run([sys.executable, os.path.join(HERE, "music_pick.py"), "--prompt", m["prompt"], "--seconds", str(a.seconds),
                        "--out", out], check=True)
        print(f'plan.json: "music": {{"file": "{out}", "bpm": <the loop bpm above>, "mood": "{m["fallback"]["mood"]}", "preset": "{a.use}"}}')
        return
    if a.sample is None: return
    ids = [i for i in (a.sample or ",".join(items)).split(",") if i]
    joined = []
    for i in ids:
        m = items[i]; ace = not ace_music.missing()  # a sample is kept beside the models, so it is made once per machine
        wav = os.path.join(ace_music.HOME, "samples", f"{i}-{zlib.crc32(m['tune'].encode()):08x}.wav") if ace else os.path.join(a.out, f"music-{i}.wav")
        if ace and not os.path.exists(wav): ace_music.make(m["tune"], 12, wav, m["bpm"], m["key"])
        if not ace:
            subprocess.run([sys.executable, os.path.join(HERE, "music_gen.py"), "--prompt", m["prompt"], "--seconds", "10",
                            "--seed", "1", "--out", wav], check=True)
        x, sr = sf.read(wav, dtype="float32"); x = x if x.ndim == 1 else x.mean(1)
        f = int(0.8 * sr); x[-f:] *= np.linspace(1, 0, f)
        mp3(x, os.path.join(a.out, f"music-{i}.mp3"), sr)
        if not ace: os.remove(wav)
        joined += [x, np.zeros(int(0.8 * sr), np.float32)]
        print(f"  {i}: {a.out}/music-{i}.mp3")
    mp3(np.concatenate(joined), os.path.join(a.out, "music.mp3"), sr)
    print(f"wrote {a.out}/music.mp3 — order: {', '.join(ids)}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""The phone editor page: the finished cut in a page the user can tune, and the way back into plan.json.

  python3 editor.py build plan.json out/editor     # the page + film without words + every choice to see and hear
  python3 editor.py apply plan.json edits.json     # what the user changed → plan.json, and a list of what is left for you

`build` writes one folder (index.html, project.json, film.mp4, thumbs/, music/, voices/, fx/) that is published as a private
artifact; references/EDITOR.md has the steps. Fonts, caption look, colours, order, cuts, music and its level change on the page
at once. New words in a voice, another narrator, a joke voice on a shot and "say what you want" need `apply` and a render.
The folder holds the user's footage: private, in out/, never committed.
"""
import argparse, glob, json, math, os, shutil, subprocess, sys, zlib
import numpy as np, soundfile as sf
from PIL import Image
from scipy.signal import butter, sosfilt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SKILL, SR  # noqa: E402
import ace_music, cover, fonts, render, sfx, tts, voicefx  # noqa: E402

P = tts.PRESETS
STYLES = {"pop": ["팝", "굵은 테두리: 멀리서도 읽힘"], "box": ["박스", "흰 상자에 검은 글씨"], "clean": ["클린", "얇은 테두리와 밑줄"], "bar": ["색 띠", "네모난 색 띠에 까만 글씨"], "pen": ["낙서", "사진 위에 바로 쓴 색 글씨"]}
TITLES = {"pop": ["굵은 제목", "테두리가 있는 큰 글씨"], "menu": ["간판 제목", "네모 이름표와 [ 가늘고 긴 이름 ]"]}
LOOKS = {"none": "원본", "food": "맛있게", "bright": "화사하게", "fresh": "맑게", "film": "필름", "cool": "시원하게", "mono": "흑백"}
ACCENTS = ["#c8f1f8", "#f9a8d0", "#ff4fc3", "#5ff0c0", "#ffd640", "#ffc94d", "#ff8a5c", "#ff7a9a", "#b9a2ff", "#6fc8ff", "#76d6a8", "#d8f25a"]
COVERS = {"": "안 가림", "mosaic": "모자이크", "smile": "웃는 얼굴", "laugh": "빵 터짐", "love": "하트 눈", "cool": "선글라스", "shock": "놀람", "cry": "눈물", "angry": "화남", "sleepy": "졸림", "cat": "고양이", "bear": "곰", "tomato": "토마토"}
TRY = "벌써 다 먹었어? 이건 말도 안 돼!"
STICKERS = {"puffy": "말랑 별", "sparkle": "반짝", "star": "별", "heart": "하트", "ribbon": "리본", "flower": "꽃", "smile": "웃음", "cherry": "체리", "crown": "왕관", "arrow": "화살표", "circle": "동그라미"}
INKS = ["#ffd1e8", "#ff5d7f", "#ffd640", "#c8f1f8", "#8fdcc0", "#ffffff"]  # sticker colours
SOUNDS = {"pop": "뿅", "twinkle": "반짝", "swish": "휙", "click": "딸깍", "shutter": "찰칵", "ding": "딩동", "tada": "짜잔", "drum": "두구두구", "riser": "두둥 직전", "thud": "쿵", "boing": "띠용", "wah": "실망 나팔", "scratch": "끼익 멈춤",
          "buzz": "땡 틀림", "horror": "공포", "heart": "두근두근", "charge": "충전", "drain": "방전", "alarm": "삐삐 경고", "tick": "똑"}
FX = {"chipmunk": "다람쥐", "monster": "괴물", "melt": "늘어짐", "stutter": "버벅임", "echo": "메아리", "cave": "동굴", "phone": "전화기", "megaphone": "확성기", "robot": "로봇", "wobble": "떨림"}


def mp3(x, path, sr=SR):
    os.makedirs(os.path.dirname(path), exist_ok=True); t = path + ".wav"; sf.write(t, x, sr)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", t, "-b:a", "128k", path], check=True); os.remove(t)


def phone_db(x, sr=SR):
    """How loud a phone plays it: 250 Hz up, the loud half of its half-seconds."""
    x = x.mean(1) if x.ndim > 1 else x; y = sosfilt(butter(4, [250, 7000], "band", fs=sr, output="sos"), x); n = sr // 2
    r = np.array([np.mean(y[i:i + n] ** 2) for i in range(0, max(1, len(y) - n), n)]); return 10 * math.log10(np.mean(r[r >= np.median(r)]) + 1e-12)


def sheet(shots, out):
    """Every sticker in every colour on one picture, plus the film's own: the page draws what the renderer draws."""
    want = [dict(kind=k, color=c) for k in STICKERS for c in INKS]; have = {(k["kind"], k["color"], "") for k in want}
    for st in (st for s in shots for st in s.get("stickers", [])):
        for c in [st.get("color", "#ffd640")] + INKS:  # words too: the page offers every ink for them
            key = (st.get("kind", "sparkle"), c, st.get("text", ""))
            if key not in have: have.add(key); want.append(dict(kind=key[0], color=key[1], **({"text": key[2]} if key[2] else {})))
    pics = [render.sticker_image(dict(w, size=160)) for w in want]
    for wide in (984, 1968, 3936):  # a phone draws a sheet up to about 4000 px a side
        W = max(wide, *(p.width for p in pics)); x = y = h = 0; cells = []
        for w, p in zip(want, pics):
            if x + p.width > W: x = 0; y += h + 4; h = 0
            cells.append([w["kind"], w["color"], w.get("text", ""), x, y, p.width, p.height]); x += p.width + 4; h = max(h, p.height)
        if y + h <= 4000: break
    im = Image.new("RGBA", (W, y + h), (0, 0, 0, 0)); [im.alpha_composite(p, (c[3], c[4])) for p, c in zip(pics, cells)]
    im.save(os.path.join(out, "stickers.webp"), quality=88); return cells


def sound_at(e):
    """When a sound starts in its shot; `end` in the plan means it finishes there."""
    return round(e["end"] - len(sfx.make(e["kind"])) / SR if "end" in e else e.get("at", 0), 2)


def still(shots, n, half, plan, base):
    """Shot n's picture `half` seconds in, as the film shows it: the renderer moves the start of a joined last shot
    (render.join_loop) and slows a shot whose clip is too short for it (Shot.load)."""
    m = shots[n - 1]; r = m.get("rate", 1.0); t = m.get("in", 0.0); d = 2 * half; z = m.get("zoom", 1.0); half = min(half, (m.get("freeze") or {}).get("at", half))
    if n == len(shots) and n > 1 and plan.get("loop") and m.get("join"):
        m = shots[0]; r = m.get("rate", 1.0); t = m.get("in", 0.0) - d * r; z = m.get("zoom", 1.0); z = z[0] if isinstance(z, list) else z
    if m.get("kind") != "photo":
        long = render.probe(render.resolve(base, m["src"]))[2]
        if t + d * r > long + 0.05: r = max(0.5, (long - t - 0.05) / d)
        t = max(0.0, min(t + half * r, long - 0.15))
    return {"src": m["src"], "in": round(t, 2), "focus": m.get("focus", [0.5, 0.5]), "zoom": round(float(np.mean(z)), 2)}


def bare(q, shots, plan):
    """The number of a shot whose covered face this small picture could show, or None. A small picture is never covered."""
    for n, m in enumerate(shots, 1):
        joined = n == len(shots) and n > 1 and plan.get("loop") and m.get("join"); a = shots[0] if joined else m
        if os.path.normpath(a.get("src", "")) != os.path.normpath(q.get("src", "")) or not cover.spec(m, plan): continue
        r = a.get("rate", 1.0); t = a.get("in", 0.0); long = max(10.0, m.get("len", 0) + 1) * r  # a spoken shot is as long as its line: look wide
        if joined: t -= long
        if m.get("kind") == "photo" or t - 0.5 <= q.get("in", 0) <= max(t + long, m.get("out", 0) + 0.5): return n


def build(plan_path, out):
    plan, base = render.load_plan(plan_path); raw = json.load(open(plan_path)); os.makedirs(out, exist_ok=True)
    voices = render.narration(plan, base); shots = plan["shots"]
    rev = f"{zlib.crc32(json.dumps(raw, ensure_ascii=False, sort_keys=True).encode()):08x}"
    clean = os.path.join(os.path.dirname(os.path.abspath(out)), "clean.mp4"); mark = clean + ".rev"
    if not (os.path.exists(clean) and os.path.exists(mark) and open(mark).read() == "2 " + rev):  # 2: no stickers, small pictures, frame or sounds in it
        render.build(plan_path, clean, preview=True, clean=True); open(mark, "w").write("2 " + rev)
    tm = json.load(open(os.path.splitext(clean)[0] + ".timing.json")); tl = tm["timeline"]
    # a key frame every 8 frames: the page jumps between shots when the order changes
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", clean, "-c:v", "libx264", "-preset", "slow", "-crf", "25", "-g", "8", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-aac_pns", "0",
                    "-movflags", "+faststart", os.path.join(out, "film.mp4")], check=True)
    os.makedirs(os.path.join(out, "thumbs"), exist_ok=True)
    for i, (t, d) in enumerate(tl):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t + d / 2:.2f}", "-i", clean, "-frames:v", "1", "-vf", "scale=216:-2", "-q:v", "5", os.path.join(out, "thumbs", f"{i + 1}.jpg")], check=True)
    v, _ = load_sound(clean); vdb = phone_db(v)
    total = tl[-1][0] + tl[-1][1]; music = []; none = []

    def add(mid, label, desc, x, sr=SR):
        mp3(x, os.path.join(out, "music", f"{mid}.mp3"), sr); music.append(dict(id=mid, label=label, desc=desc, gain=round(10 ** ((vdb - 9 - phone_db(x, sr)) / 20), 3)))
    cur = raw.get("music", {}).get("preset"); add("now", "지금 음악", P["music"][cur]["label"] if cur in P["music"] else "이 영상에 깔린 곡", render.music_track(plan, base, total))
    for k, m in P["music"].items():
        f = os.path.join(ace_music.HOME, "samples", f"{k}-{zlib.crc32(m['tune'].encode()):08x}.wav")
        if os.path.exists(f): x, sr = sf.read(f, dtype="float32"); add(k, m["label"], m["desc"], x[: int(14 * sr)], sr)
        else:  # a new machine: it can still be chosen, by its name and description
            music.append(dict(id=k, label=m["label"], desc=m["desc"], gain=0)); none.append(k)
    if none: print(f"no sample yet, shown without one: {', '.join(none)} (presets.py music --sample {','.join(none[:3])} — about 3 minutes a tune, then build again)")
    hook = next((s["say"] for s in shots if s.get("say")), TRY); ids = list(P["voices"]); cache = os.path.join(base, "cache", "voice")
    for k, x in zip(ids, tts.lines([(tts.resolve(k), hook, 0) for k in ids], cache)): mp3(x / (np.abs(x).max() + 1e-9) * 0.9, os.path.join(out, "voices", f"{k}.mp3"))
    fv = {k: x for k, x in plan["voice"].items() if k != "lead"}; t = tts.lines([(fv, TRY, 0)], cache)[0]; t = t / (np.abs(t).max() + 1e-9) * 0.9
    for k in FX: mp3(voicefx.apply(t, k), os.path.join(out, "fx", f"{k}.mp3"))
    for k in SOUNDS: mp3(sfx.make(k), os.path.join(out, "sfx", f"{k}.mp3"))
    os.makedirs(os.path.join(out, "frames"), exist_ok=True)
    for k in P["frames"]: render.frame_image(k, 540, 960).save(os.path.join(out, "frames", f"{k}.webp"), quality=86)
    lead = plan["voice"]["lead"]; rows = []; plan["_tables"] = render.gradelib.match(plan, base) if any(s.get("insets") for s in shots) else {}
    for i, (s, (t0, d)) in enumerate(zip(shots, tl)):
        pip = []
        for j, q in enumerate(s.get("insets", [])):
            f = f"pip/{i + 1}-{j}.jpg"; os.makedirs(os.path.join(out, "pip"), exist_ok=True); render.inset_image(q, base, plan, 0.5).convert("RGB").save(os.path.join(out, f), quality=85)
            pip.append(dict(own=j, img=f, x=q.get("x", 0.2), y=q.get("y", 0.2), w=q.get("w", 300), at=q.get("at", 0.5), ratio=q.get("ratio", 1.12)))
        say_end = (s.get("say_at", lead) + len(voices[i]) / SR) if voices[i] is not None else 0
        fx = s.get("voice_fx"); cov = (cover.spec(s, plan) or {}).get("kind", "")
        rows.append(dict(stickers=[dict(kind=q.get("kind", "sparkle"), color=q.get("color", "#ffd640"), text=q.get("text", ""), x=q.get("x", 0.8), y=q.get("y", 0.3), size=q.get("size", 170), at=q.get("at", 0.15), own=j) for j, q in enumerate(s.get("stickers", []))],
                         sfx=[dict(kind=e["kind"], at=sound_at(e), own=j) for j, e in enumerate(s.get("sfx", []))], pip=pip, n=i + 1, t=round(t0, 3), d=round(d, 3), need=round(min(d, say_end + 0.1), 2), say=s.get("say") or "", real=bool(s.get("speech")), voice=s.get("say_voice") or "", fx=fx if isinstance(fx, str) else (fx or {}).get("kind", ""),
                         cover=cov, caps=[dict(text=c["text"], at=round(c["at"], 2), until=round(min(c["until"], d), 2), y=c["y"] or 0, style=c["style"] or "", size=c["size"] or 0, font=c["font"] or "", tag=c["tag"] or "") for c in render.cap_beats(s, d, lead)]))
    pr = dict(rev=rev, topic=plan.get("topic", ""), total=round(total, 3), shots=rows, title=raw.get("title"), outro=raw.get("outro"), engine_seconds=round(total * 9),
              now=dict(title_style=plan.get("title_style", "pop"), label=(plan.get("title") or {}).get("kicker_color") or plan["accent"], sub_color=(plan.get("title") or {}).get("sub_color", "#4a2c2a"), font=plan["font"], title_font=plan["title_font"], style=plan["style"], accent=plan["accent"], cap_size=plan.get("cap_size", 0), cap_y=plan["cap_y"], voice=plan["voice"].get("preset", ""), speed=round(plan["voice"]["speed"], 2), music="now", level=0, frame=plan.get("frame", ""), frame_on=plan.get("frame_on", "first"), tone=plan.get("tone", "mz"), look=plan["filter"]),
              fonts=[dict(id=k, label=f["label"], desc=f["desc"], css=f["css"], weight=f.get("weight", 400 if f.get("url") else 800), scale=f.get("scale", 1), line=f.get("line", 1), squeeze=f.get("squeeze", 1)) for k, f in P["fonts"].items()],
              sets=[dict(id=k, label=x["label"], desc=x["desc"], set=x["set"]) for k, x in P["sets"].items()], title_styles=[dict(id=k, label=a, desc=b) for k, (a, b) in TITLES.items()], cap_sizes=render.CAP_SIZE,
              styles=[dict(id=k, label=a, desc=b) for k, (a, b) in STYLES.items()], accents=list(dict.fromkeys([plan["accent"]] + ACCENTS)), looks=[dict(id=k, label=x) for k, x in LOOKS.items()], covers=[dict(id=k, label=x) for k, x in COVERS.items()],
              stickers=dict(kinds=STICKERS, inks=INKS, cells=sheet(shots, out)), sounds=[dict(id=k, label=x, level=sfx.LEVEL[k], secs=round(len(sfx.make(k)) / SR, 2)) for k, x in SOUNDS.items()], frames=[dict(id="", label="없음")] + [dict(id=k, label=x["label"]) for k, x in P["frames"].items()],
              music=music, voices=[dict(id=k, label=x["label"], desc=x["desc"], speed=x.get("speed", 1)) for k, x in P["voices"].items()], fx=[dict(id=k, label=FX[k], desc=voicefx.FX[k][1]) for k in FX],
              tones=[dict(id=k, label=x["label"], desc=x["desc"], examples=x["examples"]) for k, x in P["tones"].items()])
    json.dump(pr, open(os.path.join(out, "project.json"), "w"), ensure_ascii=False, indent=1)
    shutil.copyfile(os.path.join(SKILL, "editor", "index.html"), os.path.join(out, "index.html"))
    size = sum(os.path.getsize(f) for f in glob.glob(os.path.join(out, "**"), recursive=True) if os.path.isfile(f)) / 1e6
    print(f"wrote {out}  {size:.1f} MB, rev {rev}")


def load_sound(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(r, np.float32), SR


def dump(plan):
    """One line per key and per shot: a plan people can read and diff."""
    j = lambda x: json.dumps(x, ensure_ascii=False)
    top = [f"  {j(k)}: {j(v)}" for k, v in plan.items() if k != "shots"]
    return "{\n" + ",\n".join(top) + ',\n  "shots": [\n' + ",\n".join("    " + j(s) for s in plan["shots"]) + "\n  ]\n}\n"


def apply(plan_path, edits_path):
    """edits = {rev, set: {...}, order: [n…], shots: {n: {...}}, asks: [{n?, tab, text}]} as the page saves it."""
    plan = json.load(open(plan_path)); e = json.load(open(edits_path)); e = e.get("data", e); left = []; did = []
    rev = f"{zlib.crc32(json.dumps(plan, ensure_ascii=False, sort_keys=True).encode()):08x}"
    if e.get("rev") != rev: raise SystemExit(f"these edits were made on another cut ({e.get('rev')}, the plan is {rev}): shot numbers may not match")
    shots = plan["shots"]; st = e.get("set") or {}
    pick = lambda k, ok, what: st[k] in ok or sys.exit(f"{what}: unknown choice {st[k]!r}")
    if "font" in st: plan.setdefault("title_font", plan.get("font", "pretendard"))  # the page changes the two apart; the renderer lets the title follow
    if "font" in st: pick("font", P["fonts"], "font"); plan["font"] = st["font"]; did.append(f"font {st['font']}")
    if "title_font" in st: pick("title_font", P["fonts"], "title font"); plan["title_font"] = st["title_font"]; did.append(f"title font {st['title_font']}")
    if "style" in st: pick("style", STYLES, "style"); plan["style"] = st["style"]; did.append(f"captions {st['style']}")
    if "title_style" in st: pick("title_style", TITLES, "title style"); plan["title_style"] = st["title_style"]; did.append(f"title look {st['title_style']}")
    if plan.get("title"):
        for k, to in (("label", "kicker_color"), ("sub_color", "sub_color")):
            if k in st: render.hexrgb(st[k]); plan["title"][to] = st[k]; plan["title"].pop("sub_ink", None)
        for k in ("kicker", "text", "sub"):
            if k in (st.get("title") or {}):
                t = str(st["title"][k]).strip(); plan["title"][k] = t; did.append(f"title {k} “{t}”".replace("\n", "⏎"))
                if not t: plan["title"].pop(k)
        if not plan["title"].get("text"): plan.pop("title"); left.append("the title is empty: the hook has no words on it now")
    if "look" in st: pick("look", LOOKS, "look"); plan["filter"] = st["look"]; did.append(f"look {st['look']}")
    if "accent" in st: render.hexrgb(st["accent"]); plan["accent"] = st["accent"]; did.append(f"colour {st['accent']}")
    if "frame" in st:
        if st["frame"]: pick("frame", P["frames"], "frame"); plan["frame"] = st["frame"]
        else: plan.pop("frame", None)
        did.append(f"frame {st['frame'] or 'off'}")
    if "frame_on" in st: pick("frame_on", ("first", "all"), "frame"); plan["frame_on"] = st["frame_on"]; did.append(f"frame on: {st['frame_on']}")
    if "cap_y" in st: plan["cap_y"] = min(0.76, max(0.16, float(st["cap_y"])))
    if "cap_size" in st: plan["cap_size"] = int(min(120, max(40, st["cap_size"])))
    if "voice" in st or "speed" in st:
        v = dict(plan.get("voice") or {})
        if "voice" in st: pick("voice", P["voices"], "voice"); v = {k: x for k, x in v.items() if k in ("lead", "lang")}; v["name"] = st["voice"]
        if "speed" in st: v["speed"] = round(min(2.0, max(0.7, float(st["speed"]))), 2)
        plan["voice"] = v; did.append(f"narrator {v}"); left.append("the narrator changed: every line is spoken again, so the cuts move — full render")
    if "level" in st: plan.pop("music_db", None); plan["music_under"] = round(min(16, max(4, 9 - float(st["level"]))), 1); did.append(f"music {plan['music_under']} dB under the voice")
    if st.get("music", "now") != "now":
        pick("music", P["music"], "music"); m = P["music"][st["music"]]; f = f"music/bgm-{st['music']}.wav"
        plan["music"] = {"file": f, "offset": 1.0, "bpm": m["bpm"], "mood": m["fallback"]["mood"], "preset": st["music"]}; plan.pop("music_db", None); did.append(f"music {st['music']}")
        if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(plan_path)), f)): left.append(f"make the tune: ace_music.make preset '{st['music']}' → {f} (presets.py music --use {st['music']} --seconds <film + 3> --file {f})")
    if "tone" in st: pick("tone", P["tones"], "tone"); plan["tone"] = st["tone"]; left.append(f"tone is now '{st['tone']}': rewrite the narrator's lines and captions the user did not touch (references/TONE.md)")
    base = os.path.dirname(os.path.abspath(plan_path)); first = json.loads(json.dumps(shots)); num = lambda v, a, b, r=3: round(min(b, max(a, float(v))), r)  # `first`: small pictures are taken from the shots as the page showed them
    for n, c in sorted((e.get("shots") or {}).items(), key=lambda x: int(x[0])):
        s = shots[int(n) - 1]
        for key, kinds, what in (("stickers", STICKERS, "sticker"), ("sfx", SOUNDS, "sound"), ("pip", None, "small picture")):
            if key not in c: continue
            name = "insets" if key == "pip" else key; old = s.get(name, []); new = []
            for q in c[key]:
                own = old[int(q["own"])] if q.get("own") is not None else None; at = num(q.get("at", 0), 0, 60, 2)
                if key == "sfx":
                    own or q["kind"] in kinds or sys.exit(f"sound: {q['kind']!r}"); b = dict(own or {"kind": q["kind"]})
                    if not own or abs(at - sound_at(own)) > 0.011: b.pop("end", None); b["at"] = at  # moved: it no longer hangs on its end
                elif key == "stickers":
                    own or q["kind"] in kinds or sys.exit(f"sticker: {q['kind']!r}"); render.hexrgb(q["color"]); b = dict(own or {"kind": q["kind"]}, color=q["color"], x=num(q["x"], 0, 1), y=num(q["y"], 0, 1), size=int(num(q["size"], 50, 500, 0)), at=at)
                else:
                    if own: b = dict(own)
                    else:
                        k = int(q["shot"]); c2 = e["shots"].get(str(k)) or {}
                        if cover.spec(dict(first[k - 1], **({"cover": c2["cover"]} if "cover" in c2 else {})), plan): left.append(f"{n}: small picture of shot {k} left out: a face is covered in that shot"); continue
                        b = dict(still(first, k, float(q.get("half", 1)), plan, base), at=at)
                    b.update(x=num(q["x"], 0, 1), y=num(q["y"], 0, 1), w=int(num(q["w"], 120, 800, 0)))
                new.append(b)
            if new: s[name] = new
            else: s.pop(name, None)
            did.append(f"{n}: {len(new)} {what}{'' if len(new) == 1 else 's'}")
        if "say" in c:
            s.pop("say_file", None); t = c["say"].strip()
            if t: s["say"] = t
            else: s.pop("say", None)
            did.append(f"{n}: line “{t}”")
        if "caps" in c:
            t = [x.strip() for x in c["caps"]]
            if s.get("caps"): s["caps"] = [dict(b, text=x) for b, x in zip(s["caps"], t) if x]
            elif t and t[0]: s["cap"] = t[0]
            else: s.pop("cap", None)
            did.append(f"{n}: caption {' / '.join(t)}".replace("\n", "⏎"))
        if "tag" in c:
            t = c["tag"].strip(); [b.pop("tag", None) for b in s.get("caps", [])]
            if t: s["tag"] = t
            else: s.pop("tag", None)
            did.append(f"{n}: name tag “{t}”")
            if t and not (s.get("cap") or s.get("caps")): left.append(f"{n}: a name tag needs a caption under it")
        if "voice" in c:
            if c["voice"]: c["voice"] in P["voices"] or sys.exit(f"voice: {c['voice']!r}"); s["say_voice"] = c["voice"]
            else: s.pop("say_voice", None)
            did.append(f"{n}: voice {c['voice'] or 'the film’s'}")
        if "fx" in c:
            if c["fx"]: c["fx"] in FX or sys.exit(f"fx: {c['fx']!r}"); s["voice_fx"] = c["fx"]
            else: s.pop("voice_fx", None)
            did.append(f"{n}: joke voice {c['fx'] or 'off'}")
        if "cover" in c: c["cover"] in COVERS or sys.exit(f"cover: {c['cover']!r}"); s["cover"] = c["cover"] or False; did.append(f"{n}: face {c['cover'] or 'shown'}")
        if c.get("cut"):  # seconds off the start and the end of what is on screen now
            a, b, d = float(c["cut"][0]), float(c["cut"][1]), float(c["d"]); r = s.get("rate", 1.0); s["in"] = round(s.get("in", 0) + a * r, 3)
            if s.get("speech") and "out" in s: s["out"] = round(s["out"] - b * r, 3)
            s["len"] = s["min"] = round(max(0.5, d - a - b), 2); s.pop("tail", None) if b else None; did.append(f"{n}: cut {a:g} s off the start, {b:g} s off the end")
            for q in s.get("stickers", []) + s.get("sfx", []) + s.get("insets", []):  # the page keeps their times from the uncut start
                for k in ("at", "end"):
                    if k in q: q[k] = round(max(0, q[k] - a), 2)
            for name, start in (("stickers", lambda q: q.get("at", 0.15)), ("sfx", sound_at), ("insets", lambda q: q.get("at", 0.5))):  # what began after the new end would be heard over the next shot
                late = [q for q in s.get(name, []) if start(q) >= s["len"] - 0.01]
                if late: s[name] = [q for q in s[name] if q not in late]; s[name] or s.pop(name); did.append(f"{n}: {', '.join(q.get('kind', 'small picture') for q in late)} went with the part that was cut off")
            if s.get("caps"): left.append(f"{n}: its timed captions / punches may need to move by {a:g} s")
        if c.get("cut") and not s.get("speech") and s.get("say"): s["tail"] = 0.05
    for n, s in enumerate(shots, 1):  # after every edit: a face covered now may already be in a small picture from an earlier round
        for q in list(s.get("insets", [])):
            m = bare(q, shots, plan)
            if m: s["insets"].remove(q); s["insets"] or s.pop("insets"); left.append(f"{n}: small picture taken out: it comes from the clip of shot {m}, where a face is covered. Tell the user; put another moment in if they want one")
    if e.get("order"):
        o = [int(n) for n in e["order"]]; len(set(o)) == len(o) and all(1 <= n <= len(shots) for n in o) and o or sys.exit("order: bad shot numbers")
        gone = [n for n in range(1, len(shots) + 1) if n not in o]; plan["shots"] = [shots[n - 1] for n in o]; did.append(f"order {o}" + (f", out: {gone}" if gone else ""))
        left.append("shots moved: read the lines in the new order, and check the hook and the last line")
    for a in e.get("asks") or []: left.append(f"asked ({a.get('tab', '')}{', shot ' + str(a['n']) if a.get('n') else ''}): {a.get('text', '')}")
    shutil.copyfile(plan_path, plan_path + ".bak"); open(plan_path, "w", encoding="utf-8").write(dump(plan))
    print("done:\n  " + "\n  ".join(did or ["nothing"])); print("left for you:\n  " + "\n  ".join(left or ["nothing: storyboard, render, check"])); print(f"(the old plan is {plan_path}.bak; shot numbers above are the page's)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", choices=["build", "apply"]); ap.add_argument("plan"); ap.add_argument("other"); a = ap.parse_args()
    (build if a.do == "build" else apply)(a.plan, a.other)

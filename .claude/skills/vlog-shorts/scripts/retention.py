#!/usr/bin/env python3
"""Will they stay, finish and watch again? The plan against references/RETENTION.md.

Usage: python3 <skill>/scripts/retention.py plan.json          # before any render: timing estimated from the words
       (check.py runs the same checks on the real timing, plus the loop on the rendered picture and sound)

  hook     a sound in the first 0.4 s, something to read, the hook landed by 3.0 s, no greeting / recipe-step opener
  beats    something new on screen or in the ear at least every 3 s (cut, caption beat, punch, freeze, effect, gauge)
  turns    the film changes direction at least every 15 s (retention.turns)
  payoff   what the hook opened is answered late (60 % or later), and answered at all
  length   under 2:59 always; over 1:40 the user is asked: one film or parts (where to cut is suggested)
  loop     the end runs into the start: no goodbye, no end card, no fade-out

The numbers are this skill's craft rules, not a platform's: nobody outside knows the ranking weights. They keep a cut from
sagging; they promise no views.
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OPENER = re.compile(r"^(안녕|여러분|오늘은|이번엔|이번에는|시작은|먼저|준비물|소개할|저희는|지금부터)")
GOODBYE = re.compile(r"(구독|좋아요\s*(눌|부탁)|감사합니다|지금까지|다음에\s*(또\s*)?(만나|봐)|안녕히|여기까지|끝!?$|완성!?$)")
HARD_MAX = 179.0   # the owner's limit: never over 2 min 59 s
ASK_OVER = 100.0   # over this, one film or two is the user's choice
DEVICES = ("conflict", "visual", "gap")  # hook-twist-reel's three starts


def syll(t): return len(re.findall(r"[가-힣]", t or ""))


def estimate(plan):
    """A timeline before anything is spoken: ~7.3 syllables a second."""
    lead = (plan.get("voice") or {}).get("lead", 0.12); t = 0.0; tl = []
    for s in plan["shots"]:
        say = s.get("say"); vd = syll(say) / 7.3 + 0.15 if say else 0
        d = max(s.get("min", 1.2), vd + s.get("say_at", lead) + s.get("tail", 0.28) if say else 0, s.get("len", 0))
        if s.get("speech"): d = max(d, (s["out"] - s.get("in", 0)) / s.get("rate", 1.0))
        tl.append((t, d)); t += d
    return tl


def events(plan, tl):
    """Every moment something new arrives, in film time: [(t, what)]."""
    ev = []; g = object()
    for i, (s, (t0, d)) in enumerate(zip(plan["shots"], tl)):
        ev.append((t0, "cut"))
        ev += [(t0 + c.get("at", 0), "caption") for c in s.get("caps", [])[1:]]
        ev += [(t0 + p["at"], "punch") for p in s.get("punch", [])]
        ev += [(t0 + e["at"], "sfx") for e in s.get("sfx", []) if "at" in e]
        ev += [(t0 + st.get("at", 0.15), "sticker") for st in s.get("stickers", [])]
        if s.get("freeze"): ev.append((t0 + s["freeze"]["at"], "freeze"))
        if "gauge" in s and s["gauge"] != g: ev.append((t0 + s.get("gauge_at", 0.12), "gauge")); g = s["gauge"]
    return sorted(ev)


def split_points(plan, tl):
    """Where a long film could become two: the turns that leave two parts of 35 s or more, evenest first → [(shot, secs 1, secs 2)]."""
    total = tl[-1][0] + tl[-1][1]
    cuts = [(k, tl[k - 1][0], total - tl[k - 1][0]) for k in (plan.get("retention") or {}).get("turns", []) if 1 < k <= len(tl)]
    return sorted((c for c in cuts if min(c[1:]) >= 35), key=lambda c: abs(c[1] - c[2]))


def mmss(x): return f"{int(x) // 60}:{int(x) % 60:02d}"


def check_length(plan, tl):
    total = tl[-1][0] + tl[-1][1]; opts = " or ".join(f"before shot {k} ({mmss(a)} + {mmss(b)})" for k, a, b in split_points(plan, tl)[:2]) or "no turn leaves two parts of 35 s"
    if total > HARD_MAX: return [("fail", f"length: {mmss(total)} is over 2:59 — cut it, or make parts: {opts}")]
    part = plan.get("part") or {}
    if total > ASK_OVER and not part: return [("warn", f"length: {mmss(total)} — ask the user, one film or parts? split {opts}. One film chosen: `\"part\": {{\"n\": 1, \"of\": 1}}`")]
    out = [("ok", f"length: {mmss(total)} (under 2:59)")]
    if part.get("n", 1) < part.get("of", 1): out.append(("ok" if part.get("cliff") else "fail", "part: the question this part leaves for the next is written down (`part.cliff`)"))
    if part.get("n", 1) > 1: out.append(("ok" if part.get("recap") else "fail", "part: how someone who never saw the earlier part follows it is written down (`part.recap`)"))
    return out


def check(plan, tl=None):
    """→ [(level, message)], level ok / warn / fail. Without a `retention` block (older plans) nothing fails."""
    r = plan.get("retention"); shots = plan["shots"]; real = tl is not None
    tl = tl or estimate(plan); total = tl[-1][0] + tl[-1][1]; out = check_length(plan, tl)
    if plan.get("pace") == "calm": return out + [("ok", "pace calm: a slow film on purpose, retention rules off")]
    bad = "fail" if r else "warn"
    def say(good, msg, level=None): out.append(("ok", msg) if good else (level or bad, "not met — " + msg))
    if not r: out.append(("warn", "no `retention` block: name the hook, the question it opens, the turns and the payoff (references/RETENTION.md)")); r = {}

    a = shots[0]; first = a.get("say") or (a.get("caps") or [{}])[0].get("text") or a.get("cap") or (plan.get("title") or {}).get("text") or ""
    say(bool(a.get("say") or a.get("say_file") or a.get("speech")), "hook: a voice from the first shot")
    say(bool(a.get("cap") or a.get("caps") or plan.get("title")), "hook: words to read on frame one (most first views are muted)")
    say(not OPENER.search(re.sub(r"[^가-힣 ]", "", first).strip()), f"hook: opens on the point, not a greeting or step one: “{first.replace(chr(10), ' ')}”")
    if r:
        say(r.get("hook") in DEVICES, f"hook: device {r.get('hook')!r} (one of {', '.join(DEVICES)})")
        n = max(1, int(r.get("hook_shots", 1))); land = tl[n - 1][0] if n > 1 else min(tl[0][1], 3.0)
        say(land <= 3.0, f"hook: lands at {land:.1f}s (shot {n}), limit 3.0 s")
        say(bool(r.get("question")), "hook: opens a question the viewer wants answered")
    ev = [e for e, _ in events(plan, tl)]
    k = sum(e < 3.0 for e in ev)
    say(k >= 3, f"hook: {k} things happen in the first 3 s (3 or more)", "warn")

    pts = ev + [total]; gaps = sorted(((b - x, x) for x, b in zip(pts, pts[1:])), reverse=True)
    g, at = gaps[0]
    if g > 4.0: say(False, f"beats: nothing new for {g:.1f}s at {at:.1f}s (limit 4.0)")
    else: say(g <= 3.0, f"beats: longest stretch with nothing new {g:.1f}s at {at:.1f}s (aim ≤ 3.0)", "warn")
    out.append(("ok", f"beats: {len(ev)} in {total:.1f}s, one every {total / len(ev):.2f}s; {len(shots)} shots, mean {total / len(shots):.2f}s"))

    if r:
        turns = sorted({int(x) for x in r.get("turns", [])}); pay = r.get("payoff")
        ok = all(1 <= x <= len(shots) for x in turns + ([pay] if pay else []))
        say(ok, "turns / payoff point at real shots")
        if ok:
            ts = [0.0] + [tl[x - 1][0] for x in turns] + [total]
            w, w0 = max((b - x, x) for x, b in zip(ts, ts[1:]))
            say(w <= 15.0, f"turns: {len(turns)}, longest run in one direction {w:.1f}s from {w0:.1f}s (limit 15)")
            say(bool(pay), "payoff: a shot answers the hook's question")
            if pay:
                p = tl[pay - 1][0] / total
                say(p >= 0.6, f"payoff: shot {pay} at {p * 100:.0f} % of the film (60 % or later: they stay for it)")
        bent = [i for i, s in enumerate(shots, 1) if s.get("voice_fx")]
        real = [i for i, s in enumerate(shots) if s.get("speech")]
        if len(real) >= 4:  # people who are funny on tape: the narrator sets up, they land it
            ends = [(0.0, 0)] + [(tl[i][0] + tl[i][1], i + 2) for i in real]; runs = [(b - a, k) for (a, k), b in zip(ends, [tl[i][0] for i in real] + [total])]; w, k = max(runs)
            say(w <= 18.0, f"voices: longest stretch without a real voice {w:.1f}s from shot {k} (limit 18: the talk on the tape is the comedy, the narrator only sets it up)", "warn")
        if bent: say(len(bent) <= 2, f"voices: {len(bent)} bent for a joke, shots {bent} (2 at most: the third is a tic)", "warn")
        gv = [s["gauge"] for s in shots if s.get("gauge") is not None]
        if plan.get("gauge"): say(len(set(gv)) >= 4, f"runner: the gauge moves {len(set(gv))} times (4 or more, or it is decoration)", "warn")

    z = shots[-1]; last = z.get("say") or (z.get("caps") or [{}])[-1].get("text") or z.get("cap") or ""
    if (plan.get("part") or {}).get("n", 1) < (plan.get("part") or {}).get("of", 1): return out  # it ends on the next part's question, not on its own start
    say(bool(plan.get("loop")), "loop: `loop` on (the music wraps, no fade-out)")
    say(not plan.get("outro"), "loop: no end card (it says “over”)", "warn")
    say(not GOODBYE.search(last.replace("[", "").replace("]", "").strip(" .!?…")), f"loop: the last line is not a goodbye: “{last.replace(chr(10), ' ')}”")
    if r: say(bool(r.get("loop")), "loop: how the last line leads into the first is written down")
    return out


if __name__ == "__main__":
    path = sys.argv[1]; plan = json.load(open(path))
    print("retention (timing estimated from the words)")
    res = check(plan)
    for lv, m in res: print(f"  {lv:4s} {m}")
    f = sum(lv == "fail" for lv, _ in res); print(f"{f} fail, {sum(lv == 'warn' for lv, _ in res)} warn"); sys.exit(1 if f else 0)

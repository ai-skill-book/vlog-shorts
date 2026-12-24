#!/usr/bin/env python3
"""What the phone editor sends back, applied to a plan: the orders of taps that once went wrong. Makes its own two clips; no voice, no network.

  python3 editor-apply-test.py          # prints ok / FAIL, exit 1 on a failure
"""
import contextlib, io, json, os, subprocess, sys, tempfile, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cover, editor, render, sfx  # noqa: E402

bad = 0
D = tempfile.mkdtemp(prefix="editor_apply_")
for f, s in (("a.mp4", 12), ("b.mp4", 4)):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=180x320:r=30:d={s}", "-pix_fmt", "yuv420p", os.path.join(D, f)], check=True)


def ok(c, what):
    global bad
    print(("  ok   " if c else "  FAIL ") + what); bad += not c


def run(shots, edits, order=None, **top):
    """(plan after apply, everything apply said)"""
    p, e = os.path.join(D, "plan.json"), os.path.join(D, "edits.json"); plan = {"topic": "t", **top, "shots": shots}
    json.dump(plan, open(p, "w"), ensure_ascii=False); rev = f"{zlib.crc32(json.dumps(plan, ensure_ascii=False, sort_keys=True).encode()):08x}"
    json.dump({"rev": rev, "set": {}, "order": order, "shots": edits, "asks": []}, open(e, "w")); said = io.StringIO()
    with contextlib.redirect_stdout(said): editor.apply(p, e)
    return json.load(open(p)), said.getvalue()


A = lambda **k: {"src": "a.mp4", "in": 1.0, "len": 3.0, **k}
B = lambda **k: {"src": "b.mp4", "in": 0.5, "len": 3.0, **k}
pip = lambda n, half=1.5: {"shot": n, "half": half, "x": 0.2, "y": 0.2, "w": 300, "at": 0.3}

print("a covered face never gets into a small picture")
for name, kw, top in (("blur_faces on the shot", {"blur_faces": True}, {}), ("blur_faces on the film", {}, {"blur_faces": True}), ("cover on the shot", {"cover": "smile"}, {})):
    p, said = run([A(), B(**kw)], {"1": {"pip": [pip(2)]}}, **top); ok("insets" not in p["shots"][0] and "small picture" in said, name)
p, _ = run([A(), B(blur_faces=True)], {"1": {"pip": [pip(2)]}, "2": {"cover": ""}}); ok(len(p["shots"][0].get("insets", [])) == 1 and not cover.spec(p["shots"][1], p), "uncovered by the user: allowed")
p1, _ = run([A(), B()], {"1": {"pip": [pip(2)]}}); ok(len(p1["shots"][0]["insets"]) == 1, "no cover: it goes in")
p, said = run(p1["shots"], {"2": {"cover": "mosaic"}}); ok("insets" not in p["shots"][0] and "taken out" in said, "covered in a later round: the one already there comes out, and it is said")
p, _ = run(p1["shots"], {"2": {"cover": "mosaic"}}, order=[1]); ok("insets" not in p["shots"][0], "also when the covered shot itself leaves the film")
p, _ = run([A(insets=[{"src": "a.mp4", "in": 11.8}]), A(cover="cat", **{"in": 0.0, "len": 1.0})], {}); ok(len(p["shots"][0].get("insets", [])) == 1, "a far-off moment of the same clip stays")

print("sounds")
L = len(sfx.make("riser")) / editor.SR; e0 = {"kind": "riser", "end": 2.6, "gain": 0.7}; at0 = editor.sound_at(e0)
p, _ = run([A(sfx=[e0]), B()], {"1": {"sfx": [{"kind": "riser", "at": at0 + 0.3, "own": 0}]}}); q = p["shots"][0]["sfx"][0]; ok("end" not in q and abs(q["at"] - at0 - 0.3) < 0.02 and q["gain"] == 0.7, "one that hangs on its end can be moved")
p, _ = run([A(sfx=[e0]), B()], {"1": {"sfx": [{"kind": "riser", "at": at0, "own": 0}, {"kind": "pop", "at": 0.2}]}}); ok(p["shots"][0]["sfx"][0] == e0, "one that was not moved still hangs on its end")
s = A(sfx=[{"kind": "tada", "at": 2.5}, {"kind": "pop", "at": 0.4}], stickers=[{"kind": "star", "at": 2.4}, {"kind": "heart", "at": 0.2}], insets=[{"src": "b.mp4", "in": 1.0, "at": 2.6}])
p, said = run([s, B()], {"1": {"cut": [0, 1.0], "d": 3.0}}); q = p["shots"][0]
ok([x["kind"] for x in q["sfx"]] == ["pop"] and [x["kind"] for x in q["stickers"]] == ["heart"] and "insets" not in q and "tada" in said, "what began in the part cut off the end goes with it, and it is said")
p, _ = run([s, B()], {"1": {"cut": [1.0, 0], "d": 3.0}}); q = p["shots"][0]; ok([x["at"] for x in q["sfx"]] == [1.5, 0] and q["in"] == 2.0, "a cut at the front only moves them")

print("a small picture shows the moment of its thumbnail")
p, _ = run([A(**{"in": 5.0}), B(), B(join=True)], {"2": {"pip": [pip(3)]}}, loop=True); q = p["shots"][1]["insets"][0]; ok(q["src"] == "a.mp4" and abs(q["in"] - 3.5) < 0.02, f"a joined last shot: the seconds before shot 1 ({q['src']} {q['in']})")
p, _ = run([A(), B(**{"in": 2.8})], {"1": {"pip": [pip(2)]}}); q = p["shots"][0]["insets"][0]; ok(2.8 < q["in"] < 3.9, f"a shot slowed because its clip is short ({q['in']})")
plan, base = render.load_plan(os.path.join(D, "plan.json")); im = render.inset_image(q, base, plan, 0.5); ok(im.width > 50, "and the renderer finds that picture")

print("stickers with words")
st = [{"stickers": [{"kind": "label", "text": f"말 {i}", "color": "#ffd640"} for i in range(12)] + [{"kind": "burst", "text": "와", "color": "#123456"}]}]
cells = editor.sheet(st, D); have = {tuple(c[:3]) for c in cells}
ok(all(("label", c, f"말 {i}") in have for c in editor.INKS for i in range(12)) and ("burst", "#123456", "와") in have, "every ink of every text is on the sheet")
im = editor.Image.open(os.path.join(D, "stickers.webp")); ok(max(im.size) <= 4000 and all(c[3] + c[5] <= im.width and c[4] + c[6] <= im.height for c in cells), f"and fits it {im.size}")
print(f"{bad} fail"); sys.exit(bool(bad))

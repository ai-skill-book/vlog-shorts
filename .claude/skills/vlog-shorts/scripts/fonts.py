#!/usr/bin/env python3
"""The caption fonts to choose from: Pretendard (bundled) and free Korean fonts, fetched from Google Fonts the first time one is used.

  python3 fonts.py                 # list
  python3 fonts.py --sheet out/fonts.jpg [--text "오늘도 [맛있다]"] [--style pop]   # the same caption in every font

All are SIL Open Font License: free for posts and ads. plan.json: "font": "jua" (the film), "title_font" (the title card),
or `font` on a shot or a caption beat. The files stay in ~/.cache/vlog-shorts/fonts, never in the repo.
"""
import argparse, json, os, subprocess, sys
from functools import lru_cache
from PIL import ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import FONT_DIR, SKILL  # noqa: E402

FONTS = json.load(open(os.path.join(SKILL, "lib", "presets.json"), encoding="utf-8"))["fonts"]
CACHE = os.path.expanduser("~/.cache/vlog-shorts/fonts")


def path(face, weight="Bold"):
    if face not in FONTS: raise SystemExit(f"font '{face}' is not one of: {', '.join(FONTS)}")
    url = FONTS[face].get("url")
    if not url: return os.path.join(FONT_DIR, f"Pretendard-{weight}.subset.otf")
    p = os.path.join(CACHE, f"{face}-{url.split('/')[-2]}.ttf")
    if not os.path.exists(p):
        os.makedirs(CACHE, exist_ok=True); subprocess.run(["curl", "-fsSL", "-m", "120", "-o", p + ".part", url], check=True); os.replace(p + ".part", p)
    return p


@lru_cache(maxsize=512)
def get(face, weight, size):
    """(font, dy): drawn at y + dy, a line sits where Pretendard's would, and its letters look the same size (`scale`)."""
    if face == "pretendard": return ImageFont.truetype(path(face, weight), size), 0
    f = ImageFont.truetype(path(face), max(4, round(size * FONTS[face].get("scale", 1))))
    mid = lambda x: sum(x.getbbox("가늘쏜다")[1::2]) / 2
    return f, mid(ImageFont.truetype(path("pretendard", weight), size)) - mid(f)


def missing(text, face="pretendard", weight="ExtraBold"):
    from fontTools.ttLib import TTFont
    cmap = TTFont(path(face, weight)).getBestCmap()
    return sorted({c for c in text if c not in "[]\n" and ord(c) not in cmap and not c.isspace()})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sheet"); ap.add_argument("--text", default="오늘 점심은\n[내가 쏜다] 100%!"); ap.add_argument("--style", default="pop"); a = ap.parse_args()
    for k, v in FONTS.items(): print(f"{k:12s} {v['label']} — {v['desc']}")
    if a.sheet:
        from PIL import Image, ImageDraw
        from render import caption_image, hexrgb
        W, H, n = 620, 300, 3; im = Image.new("RGB", (W * n, H * -(-len(FONTS) // n)), (150, 140, 130)); d = ImageDraw.Draw(im)
        for i, k in enumerate(FONTS):
            c = caption_image(a.text.replace("\\n", "\n"), a.style, hexrgb("#ffd640"), 0.75, None, k); x, y = i % n * W, i // n * H
            im.paste(c, (x + (W - c.width) // 2, y + 50 + (H - 50 - c.height) // 2), c); d.text((x + 14, y + 10), f"{k} {FONTS[k]['label']}", font=get("pretendard", "Bold", 26)[0], fill=(255, 255, 255))
        os.makedirs(os.path.dirname(os.path.abspath(a.sheet)), exist_ok=True); im.save(a.sheet, quality=88); print("wrote", a.sheet)

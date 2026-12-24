# The editor page: tuning a finished cut on a phone

Claude cuts the whole film first. The person then opens a page that looks like a phone video editor, plays the film, taps
presets they can see and hear (or writes a wish), and sends the changes. Claude renders them and puts the new film on the same page.

**Laid out like VLLO** (`references/VLLO-FEATURES.md`), because the person who tunes the film already uses that app: picture on top with play and undo / redo in its
corners, a timeline that scrolls under a fixed red line, three tracks that follow the open group, and the groups at the bottom with the app's own words:
템플릿 · 미디어 · 오디오 (배경음악, 효과음, AI 보이스, 목소리 변조) · 그래픽 (스티커, 프레임) · 글자 (자막, 제목, 글꼴·모양, 말투) · PIP · 효과 (필터, 모자이크). Stickers and small pictures
are dragged on the picture; a sound goes in at the red line. A new choice goes into the group where that app has it.

The page is a screen for choosing, not a renderer: caption words, looks, order, cuts and music are previewed at once; a new
narration line, joke voice, tone, colour look or face cover shows after Claude has applied it.

## Make it
1. Finish the cut (`check.py` passes), then `python3 scripts/editor.py build plan.json out/editor` (about 10× the film's length: one clean
   render without words or music, then samples of every voice, joke voice and tune, cached). A new machine has no tune samples: the tunes are listed
   without one. Make three that suit the film first (`presets.py music --sample folk,pop,bossa`, about 3 minutes each, nothing else running), not all eight.
2. `node scripts/editor-test.mjs out/editor out/editor-shots` uses every tab on a 390 px screen and must end with `0 fail`. Look at the shots.
   After a change to `editor.py` run `python3 scripts/editor-apply-test.py` too (ten seconds, needs no film).
3. Put it on claude.ai as a **private** artifact: `publish_files` with every file of the folder, then `declare_capabilities`
   `{"db": {}, "comments": {}}` (saved edits; "send to Claude"). Only the owner can share it, from the page's Share menu.
   **A person's own footage goes up only after they say yes to that upload**; the example film needs no question.

## Apply what comes back
A press of 적용하기 → Claude에게 보내기 wakes the chat that made the page with a comment. In any other chat the person says "적용해줘".
1. `db_get` `edits/<rev>` (the rev is in the comment and in `project.json`) → save it as `edits.json`.
2. `db_write` `status/now` `{"text": "새 영상을 만드는 중이에요. 20분쯤 걸려요."}` — the page shows it.
3. `python3 scripts/editor.py apply plan.json edits.json`. It refuses edits of another cut, keeps `plan.json.bak`, prints what it did and
   what is **left for you**: a new tune to make, lines to write again in a tone, wishes in the person's own words.
   Lines the person typed are theirs: never reword them.
4. Do the rest, storyboard, render, `check.py`, then build again, test again, and publish the changed files to the same artifact
   (`base_version` from `get_artifact`). The new cut has a new rev, so old edits stay with the old cut.
5. Empty the status (`{"text": ""}`), answer the comment in one or two sentences: what changed, what could not be done.

## The files
`index.html` (from `editor/index.html`, the same for every film), `project.json` (shots, captions, presets, what is set now), `film.mp4`
(540 × 960, voices but no words, music, stickers, small pictures, frame or sound effects: the page draws and plays those, a key frame every 8 frames so jumps are quick), `thumbs/`, `music/`, `voices/`, `fx/`, `sfx/`,
`frames/`, `pip/`, `stickers.webp` (every sticker in every colour, drawn by `render.py`).

`edits/<rev>`: `{rev, set: {font, title_font, title_style, title: {kicker, text, sub}, label, sub_color, style, look, accent, cap_y, cap_size, voice, speed, level, music, tone, frame, frame_on}, order: [n…],
shots: {n: {say, caps, tag, voice, fx, cover, cut: [front, back], d, stickers: […], sfx: [{kind, at}], pip: [{shot, half, x, y, w, at}]}}, asks: [{n?, tab, text}]}`. Only what differs from the cut is there.

## Keep
- The caption drawing in the page copies `caption_image` / `title_image` of `render.py`. Change one, change the other, and compare a frame.
- A list (`stickers`, `sfx`, `pip`) replaces the shot's whole list; `own` points at the entry it was, so what the page does not show (`rot`, `gain`, `end`) stays.
  A sound that was moved loses its `end`. What began in a part cut off the end goes with it: the renderer would play it over the next shot.
  Times count from the uncut start of the shot; `apply` moves them when the front is cut.
- A shot with a covered face is never offered as a small picture (the still has no cover), and `apply` refuses it too. After every edit `apply` also takes out
  small pictures already in the plan that come from near a covered shot in the same clip (`editor.bare`) and says so. Read a cover with `cover.spec` only: `cover` and `blur_faces`, on the shot or on the film.
- The panel is about the shot its heading names (`pn`), the red line about `seg`. Moving the timeline closes a field that is being typed in; undo and redo
  put the film on the selected shot again (`swap`).
- 템플릿 is `sets` in `lib/presets.json`: a set changes only what is seen at once (fonts, captions, title, colours, frame) — never the words. Its `goes_with`
  (tone, voice, music, filter) is for the first cut, not for a tap: those need a new recording.
- A shot with narration cannot be cut shorter than its line (`need`).
- Presets come from `lib/presets.json`; a new one shows up in the page with no page change. Each needs something to see or hear.
- Words a person reads there are plain Korean: no file names, no dB, no preset ids.

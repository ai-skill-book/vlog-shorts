# VLLO → vlog-shorts

VLLO 블로 – AI 영상 편집기 (Vimosoft). Read from the App Store / Play Store listings and release notes (2026-12):
[KR App Store](https://apps.apple.com/kr/app/vllo-%EB%B8%94%EB%A1%9C-ai-%EC%98%81%EC%83%81-%ED%8E%B8%EC%A7%91%EA%B8%B0/id952050883),
[US App Store](https://apps.apple.com/us/app/vllo-ai-video-editor/id952050883),
[Play Store](https://play.google.com/store/apps/details?id=com.darinsoft.vimo).
Confirmed = in the store text; the rest is how this skill answers the same need.

| VLLO | confirmed | here |
|---|---|---|
| 자동 편집 (AI auto-edit, v15.0, 2026-10): pick videos → one tap → cuts, captions, BGM, SFX, decoration | yes | the whole skill: `analyze.py` → agent writes `BRIEF.md` + `plan.json` → `render.py` |
| 자동 편집 템플릿 / 페르소나 (연말 리캡, 크리스마스 브이로그): shot picking, date / activity captions | yes | persona and tone in the brief; designed per topic, not picked from a menu |
| AI 보이스 (text → narration, 52 character voices in v15.6) | yes | our own Qwen3-TTS voices by default (`presets.py voices`), Supertonic 3, 10 voices, local, free (`voices.py` sampler); VLLO's **"애덤"** → `voice: {name: "adam"}` (M1, speed 1.2, pitch −3: matched to a VLLO render by pitch range ~110–215 Hz, timbre and pace); another VLLO voice → pick the nearest M/F, then `speed` / `pitch`; Qwen3-TTS or a paid voice as `say_file` (AUDIO.md) |
| 자동 자막 (speech → captions) | yes | Whisper in `analyze.py`; `speech` shots keep the voice with a quoted caption; every caption also in the SRT |
| 스마트 자막 (captions for clips without speech) | yes | the agent writes captions from what the sheets show |
| AI BGM 생성 (music for a mood) | yes | `bgm.py` (procedural moods), `music_gen.py` (Magenta RT 2, local), or a supplied file / connected service |
| BGM library 1,000+ tracks, SFX 700+ | yes | procedural BGM + synthesised SFX (whoosh, pop, shimmer); bring any licensed track as `music.file` |
| Text styles, Korean fonts, per-character colour / outline / shadow | yes | caption styles `pop` / `box` / `clean` / `bar` / `pen`, `[marked]` accent words, 16 fonts |
| Stickers (5,000+), frames | yes | code-drawn: 13 kinds in any colour (`stickers`), 8 frames (`frame`) — stickers pop in with a click, bob |
| Transitions (dissolve, fade, slide, …) | yes | cut + punch-in, punch, whip (motion blur), zoom-through, fade, flash |
| Filters | yes | colour looks `food`, `bright`, `film`, `cool`, `mono`, plus auto-lift for dim footage |
| Speed / reverse, keyframes | yes | `rate` per shot; Ken Burns `zoom` + `focus` → `focus_end` keyframes |
| Blur / mosaic, AI tracking | yes | `cover`: YuNet on every second frame + optical flow; mosaic, emoji or a cut-out that follows the face |
| Aspect ratios, 4K export | yes | 1080×1920 (any `size`); SRT export |
| 무음 구간 삭제 (silence removal) | older listing | shots come from usable windows; speech kept by its Whisper timestamps |
| Auto ducking, beat sync | not found in the listing | music ducks ~65 % under every voice; `beat_sync` snaps cuts to the beat |
| One-sentence prompt | yes (seen in the app: one optional line before it starts) | the topic line is the input; the agent writes the rest |

## The app as its users meet it (2026-12-23)

From the owner's own screenshots of the Android app (the pictures stay private), the store pages (KR, US) and the
[terms](https://www.vllo.io/vllo-terms-of-use) (updated 2026-11-20). The official help pages could not be read.

**Auto-edit, step by step:** 미디어 선택하기 (numbered in the order tapped) → one sheet: "AI에게 추가로 알려줄 내용이 있나요?" (one optional line, e.g. who and what), 언어, AI 보이스 → a
notice that clips and text go to Google and ElevenLabs → the finished cut with a row of **템플릿** (9:16 cards showing the person's own picture) → 편집기 이동 or 추출하기 (paid).
*(An earlier note here said it takes no words from the user. Wrong: it takes that one line before it starts. What it lacks is changing things by asking afterwards.)*

**What its auto-edit made** of three clips, 6 s: four flash cuts under 0.5 s each with the title, a sticker and a frame over them (hook, 2 s), then three narrated shots of 1–2 s.
Caption = the spoken line. Sound effects at 0 s, on the first line and on the last cut only. The template brought a fixed English title that did not fit who was in the clips:
**our templates change looks, never words.**

**The editor:** picture on top (play bottom left, undo / redo bottom right), red-blue playhead fixed in the middle, tracks scrolling under it, five groups at the bottom:

| group | its tracks | our page |
|---|---|---|
| 미디어 (always the top track) | clips, transitions between them | 미디어: order, trim, delete |
| 오디오 | 배경음악, 효과음, 음성 녹음, AI 보이스 | 배경음악, 효과음, AI 보이스, 목소리 변조 |
| 그래픽 | 스티커, 프레임, 파티클, 그리기 | 스티커, 프레임 |
| 글자 | 글자, 라벨, 자막, 자동 자막 | 자막 (with the name tag = 라벨), 제목, 글꼴·모양, 말투 |
| PIP | 이미지, GIF, 비디오, VLLO 스톡 | another shot as a small picture |
| 효과 | 필터/보정, 특수효과, 왜곡(모자이크) | 필터, 모자이크 (faces) |
| 템플릿 (round button over the tracks) | | 템플릿, the first tab |

AI 보이스 picker: tabs by use (나레이션, 일상대화, 엔터테인먼트 …), filters by language, a portrait and a character name each. Its voices are not ours to copy.

**Not on our page yet:** 파티클, 그리기, recording one's own voice, the person's own photo as a small picture (ask for it in words), splitting a shot, one change for several shots.

**From its terms:** AI features are for 19 and over; what its AI made must be marked as AI-made when posted. **Reviews ask for** space between letters, a light theme, clearing imported audio.

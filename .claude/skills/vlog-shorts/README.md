# vlog-shorts

Hand it your raw phone clips and photos and one line ("광교 갤러리아 단지 팝업 뿌시러 가기"); it edits a vertical
Short the way VLLO's AI auto-edit does. The agent looks at the footage first: contact sheets, which seconds are sharp,
steady and lit, where the faces are, and what people say. Then it writes the edit, and the scripts render a 1080×1920 MP4
and an SRT with:

- a hook that lands within 3 seconds, a beat every few seconds, and an ending that runs into the start (`references/RETENTION.md`)
- punch-ins on the word, freezes, a running gauge, and comedy sounds made in code
- real voices cleaned of room noise and levelled, and one or two bent for a joke (melting tape, echo, chipmunk, robot…)
- cuts that land on the beat, with punch-ins, whips, zooms and fades
- captions with highlighted words, and stickers
- a colour look, with dim shots lifted
- faces hidden by a mosaic, a drawn emoji, or a cut-out from the footage that follows the face
- the real voices kept where they matter
- free local AI narration and background music, ducked under every voice

A check transcribes the narration back, measures loudness (-14 LUFS), the Shorts safe zone, caption reading speed, and
black, frozen or flickering frames.

Source: VLLO 블로 – AI 영상 편집기 —
https://apps.apple.com/kr/app/vllo-%EB%B8%94%EB%A1%9C-ai-%EC%98%81%EC%83%81-%ED%8E%B8%EC%A7%91%EA%B8%B0/id952050883
(`references/VLLO-FEATURES.md` maps its features to this skill's).

## Use it with your own Claude

No install on your phone or computer: open a Claude Code cloud session, attach the clips, write one line. You get the film and a private editor page in
your own account. A cloud session's default network blocks the voice and music models, so an environment is made once first:
**[references/START.md](references/START.md)** (Korean, step by step).

## Quick start

```bash
bash .claude/skills/vlog-shorts/scripts/setup.sh --all                    # everything: pip packages, designed voices, music and speech models (~14 GB, a minute or two)
python3 .claude/skills/vlog-shorts/starter/make-footage.py                # stand-in footage, made in code
cd .claude/skills/vlog-shorts/starter
python3 ../scripts/analyze.py footage --out analysis       # look: analysis/OVERVIEW.md + sheets/
python3 ../scripts/retention.py plan-mz.json               # hook, beats, turns, payoff, loop — before rendering
python3 ../scripts/render.py plan.json out/board.jpg --storyboard
python3 ../scripts/render.py plan.json out/short.mp4       # → out/short.mp4 + short.srt
python3 ../scripts/check.py plan.json out/short.mp4        # must end "0 fail"
python3 ../scripts/thumbs.py out/short.mp4 --out out/thumbs # cover / thumbnail picks
```

With your own footage, put the clips in `footage/`, run `analyze.py`, and ask the agent: "이 영상들로 쇼츠 만들어줘 —
<one line>". It writes `BRIEF.md` and `plan.json` (`references/PLAN.md`) for that footage. Then storyboard → render →
check.

**Voices:** our own designed voices (Qwen3-TTS, Apache-2.0, local CPU — a voice made from a text description, never
cloned): `buddy` (default narrator), `bestie`, `chirp` (a punchline voice), `cozy`, `critic`, `dryman`, `diary`;
`scripts/presets.py voices --sample "<line>"`. Needs `scripts/setup.sh --voices` once; otherwise Supertonic 3 (`adam`,
instant, 31 languages; `scripts/voices.py "<line>"`). A new voice: `scripts/voice_design.py`; matching a reference
edit's tone and pace: `scripts/voice_profile.py` — `references/VOICES.md`. Sending a render over a messenger:
`scripts/share.py out/short.mp4` (720 px, AAC 48 kHz).

**Tone:** `mz` (default), `warm`, `review`, `sitcom`, `mono` — `references/TONE.md`; `check.py` warns when lines just describe
the picture. **Changing a line:** `scripts/lines.py plan.json` shows the numbered script; `set 3 "…"`, `preview 3`.

**Music:** free and local.
- `presets.py music --use <id>` / `ace_music.py --prompt "…"` (default): ACE-Step 1.5, MIT, whole tunes with a melody, no credit line. `setup.sh --ace` once.
- `bgm.py`: procedural moods, no licence questions.
- `music_pick.py` (uses `music_gen.py`): Magenta RealTime 2, local, CC-BY-4.0 — best of 4 takes, looped by whole bars. Credit Google in the post.
- Any track you supply as `music.file`.

Paid services (VARCO Sound, ElevenLabs, Suno) are used only with the owner's yes (`references/AUDIO.md`).

## Requirements

Python ≥ 3.10, ffmpeg, and what `scripts/setup.sh --all` brings (~14 GB). CPU only. `setup.sh` alone is enough for a
first look: pip packages, with Supertonic 3 (~250 MB) and Whisper small (~460 MB) downloaded on first use.

## Worked examples

- `examples/danji-popup/`: the request this skill was built on (brief and plan; the footage is private).
- `examples/weekend-vlog/`: a weekend told through films made by four other skills in this repo.


## Tuning on a phone screen

`python3 scripts/editor.py build plan.json out/editor` makes a page like a phone video editor (laid out like VLLO): play the cut, tap templates, fonts, caption looks, stickers, frames, sound effects, music,
narrators, joke voices and tones you can see and hear, move or cut shots, or write a wish, then send it all to Claude. How Claude puts it
up privately and applies what comes back: `references/EDITOR.md`.

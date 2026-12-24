# plan.json — the edit plan

The agent writes `plan.json` after reading the footage (`analysis/OVERVIEW.md` and the sheets) and `BRIEF.md`.
Paths are relative to the plan file. `render.py` turns it into the Short; `check.py` checks the result against it.

## Top level

| key | default | what |
|---|---|---|
| `topic` | — | the one line the user gave (kept for the record) |
| `size`, `fps` | `[1080,1920]`, `30` | output frame and rate |
| `font`, `title_font` | `pretendard` | caption / title face, an id from `fonts.py` (16 free fonts; `slim` and `thin` are narrowed). The title follows `font` unless `title_font` is set. `font` also works on one shot or one caption beat |
| `style` | `pop` | caption look: `pop` (heavy white + dark outline, accent words), `box` (white rounded bar, dark text, accent underline), `clean` (thin outline, soft shadow, accent underline), `bar` (dark words on a square strip in the accent colour; up to 22 characters a line with `font: slim`), `pen` (coloured handwriting on the picture with a thin edge; `[word]` turns white). A shot may override with its own `style` |
| `title_style` | `pop` | `pop` (heavy outlined title, round kicker) or `menu` (shop sign: `kicker` on a square pastel strip, the name in tall thin letters in `[ ]`, `title.sub` as `★ … ★`). Goes with `title_font: thin`; the outro is then a colour strip like the captions |
| `frame`, `frame_on` | —, `first` | a border over the picture, an id of `frames` in `lib/presets.json` (`line-white`, `check-pink`, `check-sky`, `check-red`, `dots-pink`, `dots-mint`, `round-cream`, `night`); on the first shot or on `all` |
| `accent` | `#ffd640` | colour of `[marked]` words, title highlight, stickers' default |
| `cap_y`, `cap_size` | `0.69`, by style | caption centre as a fraction of height; font px at 1080 wide. A shot may override both (move a caption off text that is already in the picture, or switch that shot to `box`) |
| `tone` | `mz` | how the lines talk: `mz` (MZ 텐션), `warm` (다정한 일상), `review` (솔직 리뷰어), `sitcom` (시트콤 내레이션), `mono` (감성 독백), `course` (맛집 기록) — `references/TONE.md`; `check.py` checks the lines against it |
| `match` | `true` | measure every clip and correct white balance, exposure and range so the shots sit in one light (`scripts/grade.py plan.json out/grade.jpg` prints the numbers and draws before / after). HDR clips (HLG, PQ) are converted to ordinary SDR first, always |
| `sharpen` | `0.35` | light sharpening, a little more where the picture is zoomed; `0` off. Per shot too |
| `filter` | `none` | colour look on top, for every shot: `none`, `fresh` (a hair warmer, reds held back — the one for phone HDR footage), `food`, `bright`, `film`, `cool`, `mono` |
| `cover` | — | hide faces, every shot; per shot too (a shot's own wins, `false` shows it). `"mosaic"`, an emoji name (`smile laugh love cool shock dizzy cry angry sleepy tomato bear cat`), or `{kind, swap, scale, offset, rot, who, points}`: `swap` `[{at, kind}]` changes the face on a word, `scale` 1.7 × the face, `who` `[0]` = only the biggest head, `points` `[[t, x, y, size]]` (fractions of the source) when the finder cannot see it. `kind: "cut"` + `src`, `t`, `box` `[x0, y0, x1, y1]`, `not` `[[x, y, r]]`: a thing lifted out of the footage, worn as the face |
| `blur_faces` | `false` | the older name for `cover: "mosaic"` |
| `voice` | `{engine: supertonic, name: F2, speed: 1.12, pitch: 0, lead: 0.12}` | narration. `name` a voice preset (`presets.py voices`: engine, voice, speed, pitch) or an engine's own voice (Supertonic F1–F5 / M1–M5); keys given here override the preset's; `pitch` in semitones (formants kept); `lead` = seconds from cut to first word. Lines are cached in `cache/voice/` per voice + words + seed. A ready file per line: `say_file` |
| `music` | `{engine: procedural}` | `{file: "music/bgm.wav", offset: 0}` for a generated or library track (looped with a 1 s equal-power crossfade if short); `{engine: mrt2, prompt: "cozy acoustic guitar vlog, soft shaker", seed, seconds, bpm, loop_from}` for local AI music (Magenta RT 2 — runs `music_gen.py` once, caches `music/mrt2_<hash>.wav`; set `seconds` a little over the film so re-timing does not regenerate; `bpm` is only for `beat_sync` and `mood` only for the web player's stand-in — write the tempo you asked for in the prompt; credit Google in the post); or `{engine: procedural, mood: bright\|cozy\|dreamy\|hype, bpm, seed}` |
| `music_under`, `duck` | `9`, `0.55` | dB the music sits under the voice while someone talks, measured from 250 Hz up (what a phone plays), so any tune lands at the same level; `duck` = how far it dips from where nobody talks (0.45 is livelier than 0.55) |
| `music_db` | — | the older fixed level; when a plan has it, it wins and nothing is measured. Leave it out |
| `beat_sync`, `beat_div` | `false`, `1` | snap every cut to the music's beat grid (`60/bpm*beat_div` s) |
| `loop` | `false` | the film is made to replay: no music fade-out, the last 0.8 s of music blends into the 0.8 s before its start, and `check.py` measures the seam |
| `gauge` | — | `{label, y, width}`: a running game-style bar (체력, 멘탈, 통장…) at the top; shots move it with their `gauge` value. Green → amber → red, blinks under 10, bursts pink over 100 |
| `retention` | — | `{hook: conflict\|visual\|gap, hook_shots, question, turns: [shot numbers], payoff: shot number, runner, rewatch: [], loop}` — the hook, the turns and the payoff as data (`references/RETENTION.md`); `retention.py` fails a plan that breaks them. Older plans without it only get warnings |
| `pace` | — | `"calm"`: a slow film on purpose; the retention rules are off |
| `title` | — | `{kicker, text, until, y, size, kicker_color}`, with `title_style: menu` also `sub`, `sub_color`, `sub_ink`: the hook card over the first shot(s). Thin white letters need a plain, darker area behind them: move `y`. `text` takes `\n` and `[marked]` words |
| `outro` | — | `{text, sub, dur, y, color}`: a card that pops over the last shot's final `dur` seconds |

## Shots (in order)

| key | default | what |
|---|---|---|
| `src` | — | clip or photo |
| `kind` | video | `photo` for a still (EXIF rotation applied) |
| `in` | `0` | where the shot starts in the clip (s) |
| `out` | — | for `speech` shots: where the kept speech ends |
| `rate` | `1` | playback speed (2.2 = fast-forward through a long action; < 1 slow motion) |
| `len`, `min`, `tail` | —, `1.2`, `0.28` | the shot lasts `max(min, line + lead + tail, len)`; with `beat_sync` it is rounded up to the beat |
| `zoom` | `[1.0, 1.06]` | scale at start → end (Ken Burns / slow push). A photo hook usually starts tight (`[1.45, 1.08]`) and pulls out |
| `focus`, `focus_end` | `[0.5,0.5]` | point (fractions of the frame) the zoom centres on, start → end — put it on the subject |
| `say` | — | narration line (TTS). One short spoken sentence, 1.5–3 s |
| `say_file` | — | a ready voice file instead of TTS (VARCO, ElevenLabs with permission, a recording) |
| `say_speed`, `say_pitch`, `say_seed` | voice's, `0` | per line; change `say_seed` for another take of the same words (`lines.py take N`) |
| `say_voice` | — | this line in another voice: a preset id or a voice dict — e.g. a short punchline in the character voice, once or twice a film (`lines.py voice N <id>`) |
| `cap` | — | on-screen caption. ≤ 2 lines, ≤ 16 characters a line, `[word]` in accent colour |
| `caps` | — | several timed captions in one shot instead of `cap`: `[{text, at, until, style, size, y}]` (`at` seconds into the shot; each stays until the next). The turn word gets its own beat, on the word: `lines.py plan.json words` prints when each one is said |
| `tag` | — | a small white name above the caption: `"1. 수프"`. The same tag on several shots reads as one chapter. A beat in `caps` may have its own |
| `insets` | `[]` | small second pictures over the shot: `[{src, in, x, y, w, ratio, zoom, focus, at, dur}]` — a still of a clip at `in`, or a photo; `x`, `y` centre as fractions, `w` px at 1080 wide. One or two, in corners the subject leaves free |
| `say_at` | voice's `lead` | seconds into the shot before the line starts: let the picture land, then speak |
| `punch` | `[]` | `[{at, zoom, shake}]`: the picture steps in to `zoom` × on that instant (small overshoot) and stays there until the next one; `shake` 0–1.5 rattles it. On the word that turns the joke; centred on `focus` |
| `freeze` | — | `{at, filter}`: the clip stops on this frame (`filter` default `mono`); its own sound stops too |
| `sfx` | `[]` | `[{kind, at, gain}]` or `{kind, end}` (finishes on that second). Synthesised: `thud`, `ding`, `buzz`, `scratch`, `boing`, `wah`, `horror`, `riser`, `drum`, `tada`, `charge`, `drain`, `alarm`, `tick`, `heart`, `pop`, `twinkle`, `swish`, `click`, `shutter` — `scripts/sfx.py out/sfx` writes them all to listen to |
| `music` | `1` | the music's level in this shot; `0` stops it for the joke |
| `gauge`, `gauge_at` | —, `0.12` | move the plan's gauge to this value at that second; it stays for the next shots; `null` hides it |
| `join` | `false` | last shot only, with `loop`: replaced by the seconds just before shot 1 in the same clip, same framing and grade, so the replay is seamless |
| `speech` | `false` | keep the clip's own voices (between `in` and `out`) at full level, music ducks; caption it with what was said (from OVERVIEW.md) |
| `part` (top level) | — | `{n, of, cliff, recap}`: this film is part n of `of`. `of: 1` = the user chose one long film. RETENTION.md §7 |
| `clean` | the plan's `clean`, `1.0` | `speech` shots only: noise turned down, voice levelled (0 = as recorded). Also a top-level key. Lower it where `voicefx.py plan.json --hear` says the words suffer |
| `voice_fx` | — | bend this shot's voice (kept speech or `say`): `"melt"`, or `{kind, at, until, amount}`, or a list. `at` / `until` in seconds of the voice. Kinds: `chipmunk`, `monster`, `melt`, `stutter`, `echo`, `cave`, `phone`, `megaphone`, `robot`, `wobble` (`voicefx.py --list`). `melt` and `stutter` make the shot longer. One or two a film |
| `orig` | `0` (1 for speech) | level of the clip's own sound (0.15–0.3 for ambience under narration) |
| `transition` | `cut` | into this shot: `cut` (cut with a 7 % punch-in that settles), `punch` (same, with a whoosh), `whip` (whip pan with motion blur + whoosh), `zoom` (zoom-through), `fade` (cross-dissolve), `flash` (white flash + shimmer), `none` |
| `filter`, `grade`, `cover` | plan's | `grade`: `auto` (the clip matched to the film; with `match: false`, only dim footage is lifted) or a gamma number (1.3 = brighter) that leaves the clip's own colour: `1.0` = exactly as filmed |
| `stickers` | `[]` | `[{kind, x, y, at, dur, size, color, text, rot, sound}]`. kinds: `sparkle`, `star`, `puffy` (soft pastel star, no outline), `heart`, `circle` (ring around something), `arrow`, `ribbon`, `flower`, `smile`, `cherry`, `crown` (these five have a white die-cut edge), `burst` (spiky with `text`), `label` (pill with `text`). Pop in at `at` s with a click, bob gently |

## Example

```json
{
  "topic": "광교 갤러리아 단지 팝업 뿌시러 가기",
  "style": "pop", "accent": "#ffd640", "filter": "food",
  "voice": {"engine": "supertonic", "name": "F2", "speed": 1.12},
  "music": {"engine": "procedural", "mood": "bright", "bpm": 100},
  "beat_sync": true,
  "title": {"kicker": "광교 갤러리아", "text": "단지 팝업\n[뿌시러] 가기", "until": 2.75},
  "shots": [
    {"src": "footage/section.jpg", "kind": "photo", "zoom": [1.45, 1.08], "focus": [0.6, 0.66], "len": 2.8,
     "say": "광교 갤러리아 단지 팝업, 뿌시러 갑니다!"},
    {"src": "footage/bus.mp4", "in": 0.2, "transition": "whip",
     "say": "팝업 열렸다길래, 바로 버스 타고 출발!", "cap": "팝업 열렸다길래\n바로 [버스 타고 출발]"},
    {"src": "footage/cutting.mp4", "in": 24.4, "out": 27.4, "speech": true, "cap": "\"밑에 [두꺼운 떡]이 있어\""}
  ]
}
```

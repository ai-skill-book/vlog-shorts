# Voice and music

Free and local first. Everything below runs on a CPU; nothing here needs a GPU or an account.

## Narration

| option | how | licence | notes |
|---|---|---|---|
| **Designed voices** (default: `buddy`; `bestie` for a woman's voice) | `voice: {name: buddy}` — presets in `lib/presets.json` (`presets.py voices --sample "<line>"`); `bash scripts/setup.sh --voices` once | Qwen3-TTS code and weights Apache-2.0 | **Our own voices, designed from a text description** — never cloned from a person or another app's voice (the owner: VLLO's voices are theirs; not family voices). Qwen3-TTS 1.7B VoiceDesign makes one seeded reference take from the preset's `design` + `ref_text` (cached in `~/.cache/vlog-shorts/voices/`, never committed), then 0.6B Base speaks every line in that voice, so it stays the same all film. Livelier than Supertonic (pitch movement ±3.5–5 st vs ±2.9, more loudness movement), CER 0–0.10 in tests. Slow: ~3.5× real time on 4 cores (~2 min of compute for a 30 s film's lines, once — then cached per line), ~4 GB RAM, 6.7 GB of models. Without the venv a designed voice falls back to `adam` with a notice. Measured against VLLO's narrator (132 Hz, ±2.6 st, 9.2 syllables/s): `buddy` 162 Hz, ±4.8 st, 8.7 syl/s after `speed` 1.22 / `pitch` −2. How they were made, how to add one (`voice_design.py`), the engines tested: `references/VOICES.md` |
| **Supertonic 3** (fast, no setup) | `voice: {engine: supertonic, name: F1–F5 / M1–M5, speed}`; `pip install supertonic`; model from Hugging Face `Supertone/supertonic-3` on first use | code MIT, weights OpenRAIL-M (commercial use allowed with use restrictions) | ~1 s a line on 4 cores, 31 languages incl. Korean, clear diction (Whisper reads it back word for word). Sample every voice: `voices.py "<line>"`. The take is seeded (`say_seed` for another). `pitch` (semitones, ffmpeg rubberband, formants kept) and presets (`adam` = VLLO's "애덤") bring a voice closer to one the user knows |
| Qwen3-TTS CustomVoice "Sohee", CosyVoice3, Chatterbox | tested (2026-12), not wired in | Apache-2.0 / Apache-2.0 / MIT | Sohee: 0.6B ignores style instructions, 1.7B "excited" breaks diction. CosyVoice3: most accurate (CER 0.04) but flatter and slowest, heaviest (7.6 GB). Chatterbox: most misreads, a watermark in every output. Cloning: only a voice the user owns or has permission for, never a real person's or a product's |
| "보이스박스" (Voicebox, jamiepine/voicebox) | a desktop app around Qwen3-TTS / Chatterbox; its local REST API can write the WAVs | app MIT, each model its own | a GUI, not needed here; use the engines directly |
| VARCO Sound TTS (connected) | `varco_voices` → `varco_text_to_speech` → download → `say_file` | NCSOFT's terms | **paid: only with the owner's yes for that request** (what, how many lines, cost). Footnote "Powered by VARCO Sound" when presented |
| ElevenLabs (connected) | `creative_generate_speech` → `say_file` | ElevenLabs terms | **paid: only with the owner's yes for that request** |
| the user's own recording | `say_file` | theirs | best of all when they want their own voice |

A `say_file` is trimmed of silence and placed like a TTS line; anything ffmpeg reads works.

## Music

| option | how | licence | notes |
|---|---|---|---|
| procedural (when nothing is installed) | `music: {engine: procedural, mood, bpm, seed}` — `bgm.py` | the repo's | moods `bright` (ukulele pop), `cozy` (maj7 lo-fi), `dreamy` (no drums), `hype` (busy stabs). Instant, no licence questions, a bit plain |
| **ACE-Step 1.5 turbo — the default** (local AI, whole tunes) — `presets.py music --use <id>`, or `ace_music.py` for the user's own words | `bash scripts/setup.sh --ace` once, then `python3 .claude/skills/vlog-shorts/scripts/ace_music.py --prompt "<genre, 3–4 instruments, who plays the melody, feel>" --seconds <film> --out music/bgm.wav` | code, weights and the C++ port MIT; the model card allows commercial use of the output; **no credit line needed** | a composed tune: a hook that comes back, sections, an ending. 48 kHz stereo, always instrumental. Slow on a CPU: 5–6 min for 20 s on 4 cores; run it in the background |
| Magenta RealTime 2 small (local AI; quicker, but grooves without a tune, and needs a credit) — use `music_pick.py` | `python3 .claude/skills/vlog-shorts/scripts/music_pick.py --prompt "<genre, instruments, feel>" --seconds <film + 5> --out music/bgm.wav` → `music: {file: music/bgm.wav, bpm: <printed>}`. (`music_gen.py` is the single-take generator it calls; `engine: mrt2` in the plan runs one take) | code Apache-2.0, weights **CC-BY-4.0** (Google LLC); ONNX export by blanchon (`cuio/magenta-realtime-2-onnx`), not gated | real instruments from a text prompt, 48 kHz stereo. **Put the credit in the post:** "Music: Magenta RealTime 2 © Google LLC, CC BY 4.0". Speed and download size: see the script's docstring |
| Stable Audio 3 Small Music | not wired; would write a WAV for `music.file` | Stability Community Licence (free under $1M revenue) | best fit on paper, but gated on Hugging Face (accept terms + token) |
| MusicGen | do not use for posts | weights CC-BY-NC | non-commercial |
| VARCO Sound music (connected) | `varco_music_generate` → poll `varco_music_status` → mp3 → `music.file` | NCSOFT's terms | **paid: owner's yes first**; ~2 min a job |
| Suno (connected) | `audio-create` → `audio-download` → `music.file` | Suno's terms | **paid: owner's yes first** |
| a library track | `music.file` | the track's | only tracks the user may use on the platform |

### When the user says the music is bad
Put two or three different **genres** under the same film (`render.py plan.json out/x.mp4 --sound`: seconds, the picture is not
drawn again) and send those, not bare audio: music is judged under the voice. Then finish the one they pick, and turn the music
down at any line `check.py` can no longer read back.

`music_pick.py --score` compares takes of one prompt. It does not compare models or genres: dry drums and claps count as
"clicks" (a dry funk take got -7 while its hits sat exactly on the beat), and no number here hears whether there is a tune. A
spectrogram (`ffmpeg … showspectrumpic`) shows it: a melody is a line that comes back every few bars.

### Getting good music out of Magenta RT 2 (free, local)

One take is a lottery. Measured on 8 takes (12 s each) and one 34 s take:

- **Takes vary a lot.** Same prompt, four seeds: scores 1.98–3.16 — one had a steady groove and a real low end, one had
  13 clicks and a wandering beat. A thin take (bass share 0.05, beat 0.28) is what makes the music sound "simple" under a
  voice. → `music_pick.py` makes 4 short takes, scores them (beat steadiness, harmony, low end, level, clicks) and keeps the best.
- **The groove is tightest in the first ~10 s** and loosens after (beat 0.69 → 0.38 in a 34 s take). → `music_pick.py`
  loops a whole number of bars (4 at 90 bpm = 10.67 s) from the best take's first beat, with a 0.6 s equal-power crossfade,
  and prints the tempo for `beat_sync`. The loop held beat 0.70 in every 12 s window. `--no-loop` for one long take.
- **Sampling:** temperature **1.1** and cfg **2.2** (now the defaults) beat the demo's 1.3 / 1.6 on both prompts tried — clicks
  6 → 0, beat 0.41 → 0.68.
- **Prompts:** genre + 2–3 instruments + a feel, like a music tag list ("acoustic guitar fingerpicking, warm cozy folk pop,
  light percussion, shaker"; "lo-fi hip hop, jazzy rhodes piano chords, warm bass, soft boom bap drums"). The model has no
  idea of a vlog — "weekend vlog" in a prompt only wastes a token. A tempo in words is not reliable; read the printed bpm.
- Cost: ~2.6 s of CPU per second of probe; four 12 s takes ≈ 2 min on 4 cores, the loop is instant.

`music.file` is looped (or trimmed) to the film, faded out over `fade_out` s, and ducked under every voice. Set
`music.bpm` to the track's tempo when `beat_sync` is on, or cuts snap to the wrong grid.

## Real voices: cleaned, then maybe bent (`scripts/voicefx.py`)
On by default for every `speech` shot (`clean: 1`): the noise spectrum is learnt from the seconds around the line where
nobody speaks (so a glove on a mat counts, not only hiss), turned down by up to 9 dB under the words and 10 dB more between
them, rumble cut, presence up, light compression, one loudness for every voice. A sound kept for itself (`orig` without
`speech`) is never cleaned. Code only: numpy, scipy and ffmpeg, no model, nothing uploaded.
- Measured on one kitchen film (12 lines): voice over room up by about 8 dB on average. It cannot rescue a word that is
  buried; expect less noise, not a studio.
- **Always run `voicefx.py plan.json --hear`** after picking the lines: it compares what Whisper hears raw and cleaned and
  marks the shots to clean less. Quiet, short lines lose first: `"clean": 0.35` there.
- `voicefx.py plan.json N --out DIR` writes raw / clean / fx WAVs of one shot.

## Mix

Narration and kept speech sit at about the same level. **The music is set against them by measurement** (`music_under`, 9 dB while
someone talks, both heard from 250 Hz up) with an 80 ms attack / 300 ms release; SFX sit under the voice. ffmpeg `loudnorm` brings
the whole to -14 LUFS, true peak under -1 dBTP. `render.py` prints where the music landed and `check.py` warns outside 5–14 dB.
- A fixed gain does not work: two tunes at the same `music_db` -12 landed 26 and 23 dB under the voice on a phone, because their
  energy was in the bass. Nobody hears that. -14 LUFS says nothing about it either: the voice alone reaches it.
- Stopping the music (`"music": 0`) is for two or three jokes. Nine stops in 33 shots read as a film without music. For the rest
  use `"music": 0.4`.
- Louder music masks a few lines: `check.py` names them (CER). Dip the music on **those shots** (`"music": 0.3–0.6`), then
  `render.py … --sound`. Do not turn the whole film down for one line.

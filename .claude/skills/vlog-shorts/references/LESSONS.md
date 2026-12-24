# Lessons

Problem → cause → fix. Add one whenever something goes wrong.

- **Phone clips came out sideways.** iPhone HEVC stores 1920×1080 with a -90° rotation. → `probe()` swaps width / height
  when the rotation is ±90; ffmpeg auto-rotates on decode, so frames arrive upright.
- **Whisper heard nonsense on the TTS test.** The check fed 44.1 kHz audio to a model that expects 16 kHz. → always
  resample to 16 kHz mono before ASR (`check.py`, `analyze.py` decode with `-ar 16000`).
- **PyAV refused to open files** (`metadata_errors` keyword) with faster-whisper on Python 3.13. → decode with ffmpeg to
  float32 PCM and pass the array, never the path.
- **The same plan gave a different film length on each render.** Supertonic draws its flow-matching noise from numpy's
  global RNG. → seed it per line (`crc32(voice | line | say_seed)`); a new take = a new `say_seed`.
- **OpenCV 5 has no `CascadeClassifier`.** → face detection is YuNet (`cv2.FaceDetectorYN`, model in `lib/models`, MIT).
- **The title stayed on into the second shot.** `title.until` was longer than shot 1. → set shot 1's `len` ≥ `until`.
- **A one-line caption ran under the like / comment buttons** (ink to x = 0.90). → captions shrink to fit 820 px at
  1080 wide; `check.py` fails any text box that reaches past 0.90 W below mid-height.
- **The whip pan showed a stepped double image** — seven shifted copies with `np.roll` (which also wrapped the far edge
  in). → a continuous box blur from a running sum, edges held (`hblur`).
- **Dim indoor footage looked muddy next to daylight shots.** → `grade: auto` lifts any shot whose mean is under ~0.42
  (gamma ≤ 1.8) before the colour look.
- **Rendering crawled** (7 min for 17 s) while other renders shared the CPU, and the colour look ran in float32. →
  per-channel uint8 tables around an integer saturation step (~4× faster); don't render two films at once on 4 cores.
- **Wikimedia Commons answered 429** from this container's shared address, so stock footage for an example could not be
  fetched. → the worked example's footage is rendered by other skills in this repo (`examples/weekend-vlog/footage.sh`).
- **Supertonic misread "해 질 녘엔"** (Whisper heard "해질력행", CER 0.31 → check FAIL). → reword rare spellings
  (녘 → 무렵) rather than re-seeding; the CER check is what caught it, so never skip it.
- **A silhouette clip was flagged "dark / shaky"** by `analyze.py` (the sun through pines, camera drifting) — on purpose,
  not bad footage. → look at the sheet before dropping a clip, and give it `grade: 1.0` so auto-lift leaves the mood alone.
- **The web demo was 1.7 MB** because 16:9 clips exported their whole frame for a 9:16 slice. → `--web` crops each still to
  what the push-in can show and remaps the focus (`web_crop`), and exports at 1.25× the canvas, JPEG 70.
- **VLLO's voice was "애덤"** (the owner's note). → matched locally by numbers (pitch range, timbre profile, pace) against the
  VLLO render: Supertonic M1, speed 1.2, pitch −3 — the `adam` preset. Paid "Adam" (ElevenLabs) only with the owner's yes.
- **"The music is too simple"** (the owner, on the weekend example). Measured, not guessed: that take had almost no low
  end (bass share 0.05), a weak beat (0.28) and 28 clicks, and the mix sat it ~22 dB under the narration. → `music_pick.py`
  (best of 4 seeds by measurement, then a bar-true loop of the best phrase: score −0.05 → 3.37), temperature 1.1 / cfg 2.2,
  and the mix at -12 dB / duck 0.55. Free only — paid music (Suno, VARCO) stays off unless the owner asks for it.
- **"The voice is too machine-like, and very different from VLLO's"** (the owner). Measured VLLO's two voices (Demucs to
  lift the voice out of the music, Whisper word times, ECAPA to split speakers, pitch / pace / loudness per line): a male
  narrator ~132 Hz, ±2.6 st, very fast 9.2 syllables/s; a high cute character voice ~350 Hz for punchlines. CLAP heard
  every one of them — VLLO's too — as "synthetic", so it could not say why ours sounded worse; pitch movement alone did not
  either (Supertonic moved as much). → the owner: VLLO's voices are copyrighted and family voices are out, so **design our
  own**: Qwen3-TTS VoiceDesign from a description, locked with one reference take, spoken by 0.6B Base; tuned to the
  measured tone and pace targets with `speed` / `pitch`. The owner picked ① `buddy` (default narrator) and ② `bestie`.
- **"Bright, cheerful" in a voice description came out high** (a "bubbly woman" at 330–400 Hz, a "lively man" at
  175–215 Hz). → say the register outright ("low-pitched … baritone", "medium-low alto, not high-pitched"), make 2–3
  seeded takes, keep the closest to the target, and fine-tune with `pitch` (±2 st, formants kept). Pitch trackers
  disagree on high voices (pYIN vs YIN gave 336 vs 207 Hz for one take) — the ear decides.
- **"Lines read like a description, not a Short"** (the owner: 맛깔나게, 센스 있게, 요즘 MZ 말투랑 유행어). → tone presets
  and `references/TONE.md`; `tone.py` (in `check.py`) flags lines with no reaction, slang outside the tone's range, dated
  or demeaning words. The weekend example's first script had 7 of 9 lines flagged; rewritten, 0.
- **Changing one line meant re-rendering and re-speaking everything.** → per-line voice cache (`cache/voice/`), `lines.py`
  for numbered edits, `render.py --shots A-B` for a clip around the change.
- **Sent over KakaoTalk, the voice turned into a slowed, deep "monster" voice** (the owner). The MP4's AAC was 96 kHz:
  ffmpeg's `loudnorm` works at 192 kHz and, with no output rate given, the encoder kept 96 kHz; messengers that
  re-encode read it as 48 kHz — half speed, an octave down (the voice shows it most). → `render.py` ends the audio chain
  with `aresample=48000` / `-ar 48000`; `check.py` fails any rate but 44.1 / 48 kHz. Any ffmpeg command that uses
  `loudnorm` must say its output rate.
- **Whisper's read-back is not the voice's fault every time.** It writes numbers as digits ("여섯 개" → "6개") and mishears
  new slang ("폼 미쳤다" → "폰 미쳤다", "오픈런 각"), so CER 0.1–0.2 on such lines is Whisper. → `check.py` normalizes
  what it can; above 0.15 listen before re-taking. A 44.1 kHz array given to faster-whisper reads as gibberish (CER ~0.9):
  resample to 16 kHz first.
- **Comma lists get long pauses.** "재료가 여섯 개, 나물, 고기, 달걀…" made 4 s lines and a halting read. → a list becomes
  one beat ("재료가 여섯 개?") and the picture shows the rest.
- **Clip sound buried a line on a fast-forward shot** (CER 0.24 with `orig` 0.25: sped-up ambience is loud and busy). →
  `orig` ≤ 0.12 under narration on sped-up shots.
- **Picking a take by ear costs a render.** Two lines missed (one 4.1 s, one misread) → render the line alone with a few
  `say_seed` values, measure length and CER, set the best seed in the plan (`lines.py take`).
- **The music's bpm in a preset was not the track's.** `music_pick` measured the loop at 71.4 bpm (half of what the prompt
  asked; beat trackers pick an octave). → use the bpm `presets.py music --use` prints, and `beat_div 0.5` if cuts land
  twice a beat.
- **One heavy model at a time.** Qwen 1.7B in fp32 (~8 GB) beside other jobs was OOM-killed, and a preview took 5 min
  under contention. → bf16, `VLOG_TTS_THREADS`, run Qwen / Magenta / Demucs one after another.
- **Tools that would not run here:** UTMOS (needs `trust_remote_code`) → DistillMOS; MeloTTS (installs from GitHub) →
  skipped; CosyVoice3 (no working PyPI package) → its Hugging Face space's code with CPU shims. CLAP heard every TTS voice,
  VLLO's included, as "synthetic" → compare voices by prosody numbers, not embeddings (`references/VOICES.md`).
- **Testing the player from a scratch folder:** Playwright is installed globally → `NODE_PATH=$(npm root -g)` and
  `createRequire(import.meta.url)("playwright")`, or run the test from the repo (`node tools/site-check.mjs "" vlog-shorts/`).
- **Everything the session learned stayed in scratch** (the owner: "대화에만 남아있는 … 전부 깃에"). → the listening,
  designing and sharing tools are `scripts/voice_profile.py`, `voice_design.py`, `share.py`; the engine numbers and Qwen
  quirks are `references/VOICES.md`; each designed preset carries `ref_f0` so another machine knows if its take differs.
- **The first cut of a home-made film was a recipe with captions** (shots in order, "now the colour", a summary at the end):
  every check passed and nobody would have finished it. Found on the storyboard: cover any tile and nothing is lost. → the
  film is rebuilt from what was said and what went wrong, with `retention.py` as a gate (`references/RETENTION.md`).
- **The best hook was already in the footage.** Whisper's overview had the sentence, but as one line among many. → list the
  spoken lines first, get word times for the few seconds you want (`word_timestamps=True`), and check the cut points on the
  sound's level: Whisper's word edges were off by up to 1.5 s around pauses.
- **A 7.7 s music loop is tiring under a film over a minute.** → `music_pick.py --no-loop --takes 1 --seconds <film + 30>`
  makes one track that develops (~8 min for 150 s on 4 cores), and no `beat_sync` (its tempo drifts).
- **Clips shared as a Google Drive folder:** a connector returns the file as text in the conversation, useless for video. →
  ask the user to set the folder to "링크가 있는 모든 사용자", fetch each file with
  `curl -L -o f.mp4 "https://drive.usercontent.google.com/download?id=<id>&export=download&confirm=t"`, compare the sizes,
  and tell the user when the folder can be private again.
- **"벙어리장갑" fails the tone check** (`벙어리` is a demeaning word). → "손모아장갑".
- **Sticker clicks changed pitch between runs**: Python salts `hash()` of a string per process. → `zlib.crc32`.
- **Private talk crept into the docs as examples.** Lines said in someone's kitchen are theirs. → examples in `references/`
  are invented or come from `starter/`; read the diff for quotes before committing.
- **Phone footage looked grey and its reds came out orange.** Galaxy / iPhone clips were HDR (10-bit HLG, `color_transfer
  arib-std-b67`, BT.2020) and were decoded as plain SDR; a `food` look on top hid it. → `common.sdr_vf()` converts HLG / PQ
  through a LUT (white at 260 nits: the standard 203 burnt white flour and paper; soft shoulder, BT.709 primaries) everywhere a clip is read, `analyze.py` sheets included.
  Colour words in lines and captions were wrong too: check them against the corrected picture.
- **After the right conversion `food` was too much** (reds turned neon). → `filter: fresh` on HDR footage.
- **MP4s were untagged and encoded with the BT.601 matrix** (rgb24 → yuv420p default), so players shifted reds and greens a
  little. → `scale=out_color_matrix=bt709` and BT.709 tags in `render.py`.
- **Matching brightness by the middle alone washed out a dark tray.** A low middle with bright whites is a dark subject, not a
  dark clip. → `grade.py` corrects exposure fully only when the whites are dull too.
- **A 68 s film took over 20 minutes to render**: one Python process drew every frame while three cores idled. → `render.py`
  draws groups of shots in parallel (`--jobs`, default cores - 1, fewer when memory is short) and joins them without re-encoding.
- **Two threads wrote the same temporary LUT** and one renamed it from under the other. → the temporary name carries the
  thread id as well as the process id.
- **Captions landed before or after the joke**, because the beats were guessed from the text. → `lines.py plan.json words`
  after the lines are voiced, then set `caps`, `punch`, `sfx` and `gauge_at` to those seconds.
- **Whisper heard "이끼" as "잊기"** in every take: they sound the same, so no take can pass. → reword (add a word that gives
  it context) instead of trying more seeds. If the word *is* the joke, listen to it, keep it, and tell the user about that one
  FAIL; never loosen the check for it.
- **The first denoiser learnt its noise from the quietest moments** and missed the real one (gloves on a mat, in bursts): no
  gain on a test with known voices. → learn it from every moment nobody speaks (`voiced` + level gate); 5.8 → 9.5 dB closer
  to the clean voice at 6 dB of noise. Judge a denoiser on clean narration mixed with the film's own noise, not on a guess.
- **Cleaning can cost words.** Whisper heard 4 of 12 lines better and 3 worse at full strength. → `voicefx.py --hear` marks
  them; `clean: 0.35` there. A speech recogniser copes with noise better than people do, so it only guards against damage.
- **A click 10 dB over full scale in a clean mix**: ffmpeg's AAC encoder (noise substitution) made it, one frame, after the
  limiter. → `-aac_pns 0` wherever we encode; `check.py` reads the peak from the finished file, which is how it was found.
- **A new mix cost a 6-minute render.** → `render.py plan.json out/short.mp4 --sound` keeps the picture when the cuts did not move.
- **Matching a dim clip fogged it**: lifting the middle lifted its blacks too (0.07 → 0.14). → `grade.py` holds the darkest 1 % at
  0.06 while it lifts, and lifts less.
- **Clips that came through a messenger** are SDR, compressed and named by the day they were *saved*. → do not read times from
  their names; order them by what they show.
- **A bowed or side-on face scores low and jumps**: several boxes for one head, none on some frames. → `cover.py` merges boxes of
  one head, needs one good find in the shot, fills the gaps, follows it by optical flow past the last find, and never shrinks fast.
- **A face finder sees faces in food and plates** for a frame or two. → one weak find, or a find on a single look, is not a face.
- **A cut-out brought a corner of the tray along**: the background had two textures. → mark it (`not`) and cut again; wearing
  something off by its outline is seen at once, so look at the cut-out itself (`cache/cut_*.png`).
- **Every check passed and it was less funny**: a longer cut kept the same 27 s of real talk and added 20 s of narrator jokes, so the
  last 37 s had 2 s of real voice. → the check now counts the longest stretch without a real voice; a green check is not a laugh,
  so set the new line list beside the old one before rendering and ask of each new line whether it beats what it replaced.
- **`av` too new for `faster-whisper`** (`unexpected keyword argument 'metadata_errors'`): read the WAV with `soundfile` and pass the array.
- **"The music is lousy" was not a bad take, it was the kind of music**: Magenta RT 2 keeps a groove going but writes no tune, and its
  long takes loosen. → ACE-Step 1.5 (`ace_music.py`) writes a hook that returns. Offer a different model before a fifth seed.
- **acestep.cpp**: `BLAS not found` → `libopenblas-dev`; model names in a request need their `.gguf`.
- **"Cannot hear the music" with every loudness check green**: the check measured the film, not the music in it. → the mix now records
  how far the music is under the voice on a phone speaker, and how long it is silent; both are checked.
- **True peak over the limit, and a lower limiter made it worse**: the overshoot came from the first 0.01 s, where the sound starts at
  full level. → a 30 ms fade-in before the limiter. Share copies are encoded again, so they are limited again.
- **Two `--sound` runs side by side sat for 12 minutes**: the ducking used `np.convolve` with a 14 400-long window. → `boxed()`, one pass, same
  numbers, 20 s.
- **Handwriting fonts ran into each other between lines and hung out of the white box**: their letters are small in a tall em. → each font has
  `scale` and `line` in `lib/presets.json`; look at `fonts.py --sheet --style box` after adding one.
- **iPhones ignore `audio.volume`**: → the editor page plays music through a WebAudio gain, and starts it from a tap.
- **A page's edits must name the cut they were made on**: shot numbers mean nothing on a newer cut. → `rev` in `project.json`; `apply` refuses others.
- **A person's style from their own posts**: read it as parts that can be drawn (title sign, caption strip, numbered name, corner pictures, colours, sentence
  endings, seconds a shot), then write new words and draw our own; their sentences, places and account stay out of the repository.
- **Thin white title over a white subject disappeared**: → a dark halo behind thin letters, and the title moved to a plain area. Look at shot 1 of the storyboard.
- **Music and voices made at the same time starved each other** (nine lines took over 7 minutes instead of 2): → one model at a time.
- **A sticker the page could not move**: it was already burnt into the page's film. → the clean film has none of what can be changed on the page; stickers and
  frames are drawn by `render.py` into files the page places, so there is one drawing of each.
- **Claims about another app from its store text were wrong** (its auto-edit does take a line from the user). → ask the person for screenshots of the app they use.
- **Changing the look on the page pushed captions under the Shorts buttons**: a long line fits the narrow `bar` letters only. → `two_lines` breaks it in the other looks,
  and every look has a width limit measured with its box. Change `two_lines` or a limit in `render.py` and in the page together.
- **A render that never ended**: a worker was killed for memory and `multiprocessing.Pool` waits for a dead worker for ever. → `ProcessPoolExecutor`, which
  says so; the parts left are drawn one at a time, and the number of workers follows the free memory.
- **"Here is the skill link" did not work for a first-time user.** On a new machine with a cloud environment's default network, `setup.sh` ended in "ready" and
  then no film could be made: huggingface.co and pytorch.org are blocked, and the error named a voice, not the network. → `setup.sh` asks the hosts first
  (`--check`) and prints what to allow; `references/START.md` has the environment to make once.
- **A cut-off install looked finished.** The voice venv had a `python` and no torch, and a second run skipped it. → the check looks for the packages, and a failed one is removed.
- **"BLAS not found" stopped the music build on every new machine.** → `setup.sh` adds `libopenblas-dev` itself when it may.
- **ACE-Step is built for the CPU it was built on** (`-march=native`), and a cloud environment's saved copy can start on another one. → `ace_music.py`
  builds again when the program dies of an illegal instruction.
- **Do not put the install in a cloud environment's setup script.** With `… || true` it ended after 0.4 s with nothing installed (why is not known: its output is
  shown nowhere), and that empty machine was saved and given to the next sessions too. → Claude runs `setup.sh --all` when the session starts: the parts run side by
  side, 70 s for everything on a new machine, 4 s when it is all there; `~/.cache/vlog-shorts/setup.log` keeps what it said.
- **This repository's rule "finish with a PR" is for changes to the skills**, not for someone's film made with them. → `START.md` tells their Claude so.
- **On a new machine the editor page had no music to choose** (no samples yet, so the tunes were left out) and its test died there. → a tune without a sample
  is listed, says so, and can be chosen. Test the page once with an empty `ACESTEP_HOME`.
- **A 16 s film came out at -15.8 LUFS**: one-pass `loudnorm` has no time to settle. → `render.master` measures its own result and adds what is missing.
- **The page test failed on a limited network for a font only the test could not reach.** → a refused `cdn.jsdelivr.net` is not an error of the page.
- **A review after the merge found eleven faults the tests had passed** (2026-12-23): the tests tapped in the tidy order. Two could show a covered face (a small picture of a
  shot marked with the older `blur_faces`, and one added in a round before the cover). → `editor-apply-test.py`, and the out-of-order part of `editor-test.mjs`
  (type then scroll, undo a move, trim a shot with a late sound). A new edit needs its second round and its undo tried, not only its first tap.
- **A double quote inside an f-string's braces needs Python 3.12.** `render.py` did not start on 3.10 / 3.11. → single quotes inside; parse every script with the oldest Python there is.
- **A set-up script must not delete what it did not make.** `VLOG_QWEN_VENV` can point at someone's own environment. → a marker file in ours; anything else is left and named.
  The music rebuild keeps the old build until the new one is there, and needs no network.

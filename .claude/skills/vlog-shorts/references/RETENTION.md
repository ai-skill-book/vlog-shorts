# Retention — hooked in 3 seconds, watched to the end, watched again

The owner's note (2026-12-22): **"진짜 요즘 MZ 스타일로, 한 번 보면 중독될 수밖에 없게, 끝까지 볼 수밖에 없게, 3초 안에 후킹하고,
반복해서 보게 되도록, 재밌고 위트 있게, 센스 있게."** This is the default for tones `mz` and `sitcom`. `scripts/retention.py plan.json`
checks a plan before anything is rendered; `check.py` checks the render. A slow film on purpose (`mono`, `warm` when the
user wants calm) sets `"pace": "calm"`, which turns these rules off.

A recipe told in order is the enemy. "First the butter, then the sugar" gives no reason to see the next shot. Build the film
from **what went wrong, what was said, and what is odd in the picture**; the steps are only the road between jokes.

## 1. Mine the footage for comedy first
Before writing a line, list in `BRIEF.md`:
- **Said**: every kept line with its seconds (word times: `analyze.py`, then Whisper `word_timestamps` on the few seconds
  you want). A real groan, a confession, a bickering answer beats anything the narrator can say.
- **Contradictions**: what someone says against what the picture shows ("금방 끝나" against a clip shot three
  hours later). File times are facts: "세 시간 뒤" said flatly is funny *because* it is exact.
- **Odd things**: the one failed piece on the tray, the tool that is too small, the frame that looks like another genre.
- **What is missing**: a step nobody filmed is a joke ("찍는 걸 깜빡" needs to be true; say only what the files prove).

## 2. The hook — landed by 3.0 s
One device, the three from `hook-twist-reel/references/METHOD.md`:

| device | in a vlog | example shape |
|---|---|---|
| **conflict** | two things that do not fit, back to back | a real "집에 바로 간다" → cut → the café table: "…라고 한 사람의 저녁" |
| **visual** | the wildest frame, already moving on frame one | the collapse, the pour, the bite, the face |
| **gap** | the result with one thing unexplained | "이 중에 하나, 아무도 안 시킨 메뉴가 있다" |

- Frame one has sound (≤ 0.4 s) **and** words; many first views are muted. A real voice from the clip is the strongest
  opener. No greeting, no "오늘은", no title card alone, no step one.
- The hook opens a **question** (`retention.question`). Straight after it, open a second, smaller one (a circled oddity,
  "얘는 왜 여기 있어?") that is paid only at the end.

## 3. The middle — never sag
- **A beat at least every 3 s**, usually every 1–2: a cut, a new caption, a punch-in on the word, a freeze, an effect, a
  number moving. Not all at once: a joke gets **one** punch, **one** sound.
- **A turn at least every 15 s** (`retention.turns`): the story changes direction — confident → lost, lost → fed, a day
  out → a disaster film. Write the acts as one line each before writing shots.
- **A runner**: one thing that keeps changing and that people want to see end — a gauge (`gauge`: 통장 100 → 41 → 3 → 999), a
  counter, a repeated question. It must move four times or more, in answer to what happens, and break its own rule once
  (999 %).
- **Contrast**: fast stretches need a held breath. Music stops (`music: 0`) for the two or three biggest jokes only; one
  shot of pure sound (scraping, sizzling) every 30–40 s resets the ear.
- **Setup → payoff inside the film**: a line in the middle that the ending uses ("구경만 할게" … "구경만 한다며").

## 4. Wit — how a line gets funny
- **Deadpan beats loud.** "세 시간 뒤. 아직 줄." Say it flat, stop, cut.
- **The picture sets up, the line turns** — or the other way round. If both say the same thing, cut one.
- **The turn word goes last**, with its own caption beat and punch on it: `가방은 이민급인데 | 일정은 [1박 2일]`.
- **Specific over general**: 17번째 매장, 4,900원, 두 입 — never "정말 많아요".
- **A pause is a joke tool**: `say_at` holds the line until the picture has landed; "오늘의 수확… 스티커 한 장."
- **A parenthesis is the editor talking**: `(결국 [샀습니다])`, `(추정)`. Once or twice a film; the third is a tic.
- **Bend a voice once, twice at most** (`voice_fx`): the word where someone gives up melts like a tape (`melt`), the job
  that never ends echoes (`echo`), a boast squeaks (`chipmunk`). It replaces the sound effect of that joke, it does not sit
  on top of it. Keep the caption, so the words are still read. Never on a tender line.
- **Never at someone's expense**: laugh at the situation, the tool, the weather — not a body, a face or a partner. Leave out
  what people would not want posted, and tell the user which private-sounding lines were kept.
- The gauge and exaggeration are obviously jokes; times, prices, ingredients and who said what must be true. A guess carries
  `(추정)` on screen.
- Slang stays seasoning (TONE.md). Timing and contradiction make it MZ, not the number of 유행어. Memes date in days: use a
  form (mock documentary, exhibition label, HP bar), not this week's quote.

**Real talk first.** When the people on the tape are funny, they are the comedy and the narrator is the straight man:
- Before writing a narrator's line, look for the thing somebody really said. Re-listen to unused speech with the larger Whisper
  model, in cuts of 5–20 s: the first pass misses the best lines.
- The narrator **sets up or contradicts** a real line; the picture lands it. A real "금방 끝나, 진짜로", then a
  cut to a dark window: "세 시간 뒤." That beats any pun on what the thing looks like.
- A narrator naming what the picture shows with a cute comparison is the weakest joke here. One in a row at most.
- Under 18 s without a real voice, the last act too (`retention.py` warns).

## 5. The ending — pay, then loop
- **Pay late** (`retention.payoff`, 60 % or later, best at 85–95 %): the hook's question and the small oddity get their
  answers, the last one the silliest.
- **Then loop.** The last line is a **question or half sentence whose answer is the first line of the film**:
  "내일은 바로 집에 갈 거지?" → (replay) "응. 진짜 집에 바로 간다". Write the last line and the first line together.
- **Hide the seam**: `loop: true` (no fade-out, the music's end blends into its start) and `join: true` on the last shot (it
  becomes the seconds just before shot 1 in the same clip, same framing, so the picture runs straight on). Keep the last
  shot's `tail` ≤ 0.1.
- No end card, no "구독과 좋아요", no summary: each says "over", and people leave on it.

## 6. Reasons to watch again
Put in two or three things that are only visible the second time, and write them in `retention.rewatch`: the oddity already
in frame during the hook, a label that passes fast, a first line that means something new after the ending.

## 7. Length: one film or parts
**Never over 2:59** (`retention.py` and `check.py` fail it). Mine the footage first, then add up the shots worth keeping:

| worth keeping | do |
|---|---|
| up to ~1:40 | one film, no question asked; say its length |
| over ~1:40, or two separate stories (two places, two days, making → eating) | **ask the user**, once, numbered, with your pick first |
| over 2:59 | parts, unless the user wants it cut down to one |

The question gives them something to choose from, not a blank: "쓸 만한 장면이 2분 10초예요. ① 한 편 2:10 ② 1탄 1:05 (반죽이 망하는
데까지) + 2탄 1:05 (굽기, 결과). 저는 ②가 나아 보여요." No answer and it fits → one film. `retention.py` names the turns
where it could split. Never split to stretch thin footage: each part needs its own hook, turns and payoff at 35 s or more.
- **Part 1** answers its own hook, then opens a bigger question in its last line (`"part": {"n": 1, "of": 2, "cliff": "…"}`).
  Cut just before the result, never just after it. It does not have to loop.
- **Part 2** works for someone who never saw part 1: a new hook, and one line that catches them up
  (`"part": {"n": 2, "of": 2, "recap": "…"}`). It loops; its first shot may be part 1's last question.
- A small `label` sticker "1탄" / "2탄" on the first shot, the same look, voice and music in both.
- New footage for a film that is done: re-plan the story with it, and replace lines it makes untrue ("영상을 안 찍었다").
  **The film that got the laugh is the base.** Keep its shots and its length; a new clip goes in only if it is funnier than what
  it pushes out. Two or three of nine is normal, and "all of them fit" is not a reason. Say which were left out and why.

Cut until every shot earns its place; the user's maximum is a ceiling, not a target. 25–45 s for one idea, 50–75 s when there
are real turns and real voices. If two jokes do the same job, keep the better one.

## In the plan
```json
"loop": true,
"gauge": {"label": "통장"},
"retention": {"hook": "conflict", "hook_shots": 2, "question": "why is someone who said that here?",
              "turns": [3, 9, 14, 20], "payoff": 24, "runner": "HP 100 → 3 → 999", "rewatch": ["…"], "loop": "last line → first line"}
```
Shot tools (`references/PLAN.md`): `caps` (timed caption beats), `punch`, `freeze`, `sfx`, `music`, `say_at`, `gauge`, `join`, `voice_fx`.
`starter/plan-mz.json` is a small working example of all of them.

## Where this comes from
Creator and marketing guides read on 2026-12-22 agree on the first three seconds, readable captions and closed loops, and
disagree on speed: some want a visual change every 2–3 s, a Korean beauty-ad analysis found calm 40–50 s films lasting longer
than 1–2 s cutting. None is the platform's own material and none publishes ranking weights. So the limits here (3.0 s, 3 s,
15 s, 60 %) are this skill's craft rules. They promise no views, and never tell a user they do: the honest test is the
retention curve in YouTube Studio. Where the curve drops, that shot goes.

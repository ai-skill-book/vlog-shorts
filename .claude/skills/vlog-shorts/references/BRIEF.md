# BRIEF.md — template

Write this in the project before `plan.json`, after reading `analysis/OVERVIEW.md` and every sheet.

```markdown
# Brief — <short name>

- **Topic (the user's one line):** …
- **Footage:** each file — what it shows, length, usable windows, speech (from OVERVIEW.md), faces.
- **Platform / length:** Shorts / Reels / TikTok, N s (never over 2:59), 1080×1920. Seconds worth keeping: N → one film, or parts (asked over 1:40; RETENTION.md §7).
- **Persona / tone:** whose voice (a cheerful food vlogger, a calm day log, a reviewer), 반말 / 존댓말, the energy.
- **Language on screen:** the user's language (their one line decides it).
- **Voice:** engine + name + speed (sampler: `voices.py`). **Music:** procedural mood + bpm / model prompt / file; beat-synced?
- **Look:** caption style (pop / box / clean), accent colour, colour look (food / bright / film / cool / mono / none).
- **Comedy mined from the footage** (RETENTION.md §1): said (line + seconds) · contradictions · odd things · what nobody filmed.
- **Hook (lands by 3.0 s):** device (conflict / visual / gap), first sound, first words, the question it opens. Write three, pick one.
- **Acts:** one line each — where the film turns (at least every 15 s). **Runner:** what keeps changing (gauge, counter, repeated question).
- **Payoff:** which shot answers the hook, how late. **Loop:** the last line and the first line, written side by side.
- **Seen the second time:** two or three details.
- **Story:** beats in order → file + seconds for each (getting there → the place → the thing → the reveal → close).
- **Kept voices:** which speech moments play with their own sound, and the quoted caption. Which one or two get bent (`voice_fx`), and why it is funny.
- **Privacy:** faces to hide (strangers, staff) and with what (mosaic, emoji, a cut-out), anything else to keep out (plates, screens, addresses).
- **Guesses to confirm:** facts the footage cannot tell (taste, price, name) — ask, or mark as a guess.
```

## Stills review (answer in BRIEF.md after `render.py --storyboard`)
1. Does shot 1 stop the scroll — with the sound off too? Has the hook landed by 3 s, and what will the viewer want to know?
2. Is the subject in every frame, clear of the caption and the right-hand buttons (`focus` on it)?
3. Can each caption be read in one glance (≤ 2 lines, ≤ 16 a line)? Is the marked word the one that matters?
4. Does each narration line say something the picture doesn't (why, how it felt, what's next)?
5. Does the film turn (acts), or does it only go through the steps? Cover any shot: if nothing is lost, cut it.
6. Are kept voices clear and quoted, with no narration over them?
7. Any stranger's face visible? Anything private (an address, a card, a screen)?
8. Read the last caption and then the first: does the replay sound like an answer?
9. One punch and one sound per joke? Music stopped for no more than three? Would everyone in it be happy to see it posted?
10. Is the music's mood the user's mood — and quiet under every voice?

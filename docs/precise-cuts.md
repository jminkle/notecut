# Finding exact word boundaries

Aligners (WhisperX, whisper.cpp) are good at *which* word and poor at *exactly when*. In the Nora project their
word edges were regularly 0.1–0.15 s off, and whisper.cpp's word times in one file were off by seconds. Most
rejected edits came from that: a cut that left half a "we'll" ("and we'll we'll see"), a "so" that stayed in
("So so my first question"), or the start of "you said" clipped. The tools in `measure/` find the edges from the
sound itself.

## The tools

| Tool | Use it for |
|---|---|
| `envelope.py MEDIA A B` | Where the words and pauses are: 10 ms peak bars. |
| `bands.py MEDIA A B` | Fricatives and stop closures: total, low (<1 kHz) and high (>3.5 kHz) energy every 10 ms. "s", "sh" and "f" light up the high band; the silent part of "k", "p", "t" drops everything. |
| `formant.py MEDIA A B` | Joins between voiced words with no gap: F1/F2 every 10 ms. A vowel change, a nasal (F1 ≈ 200–250 Hz) or a level dip marks the boundary. |
| `chunks.py MEDIA A B` | When the transcript's times can't be trusted: splits the stretch at its dips and transcribes each piece, so you learn which sound is which word. |
| `ear.py MEDIA a-b sil:0.3 c-d [--try …]` | Hear a candidate splice before rendering anything; scan several cut points and keep the range where exactly the wanted words are heard. |
| `check_edits.py OUTPUT EDITS.json` | After rendering (the audio alone is enough): transcribes every changed join in context and prints it next to what was wanted. |

## Techniques that worked

**Cut from a sound to the same sound.** "and we'll see, we'll see how it goes": both "see"s start with an /s/
burst (235.43 s and 235.99 s). Cutting from one burst to the other leaves "and we'll see how it goes" with no
audible join. The same trick works with the silent closure of a /k/: "they can [do all kinds of things and they]
can control" was cut from the k of the first "can" to the k of the second.

**Let formants split run-together words.** "yeah, you said": "yeah" holds F1 ≈ 500–550 Hz until 14.30 s; at
14.31–14.33 the level dips, F1 falls below 400 and F2 jumps to about 2000, and that's "you". The earlier cut at
14.48 had removed "you" entirely.

**Use the ear as a tie-breaker, never as the only judge.** whisper fills in clipped words and drops small ones
("and", "um") at a hard edge. Scanning cut points still works: "I'm not as fast as you, [you know,] I'm a slow…" had
no visible boundary between "know" and "I'm", and the ear heard "I'm a slow" cleanly from 370.70 to 370.84 s with the
best confidence at 370.80.

**Check the transcript's word order, not only its times.** Three "extra words" in the Nora review were mislabels:
an "um" right after "know you." that the transcript put elsewhere, an "and" glued to the front of "I just want",
and a repeated "why do you think people" missing from the transcript altogether. `chunks.py` finds these in seconds.

**Judge a join in context.** Check 6–12 s around a join. On a 1 s snippet whisper heard "Can you define yourself to
you?"; with the whole sentence it heard "Can you define yourself? Um, good question."

## Rules

- Cut only where the audio is quiet (10 ms *peaks*, not averages, so one blip keeps a pause). Measure the quiet threshold
  from the recording's own floor: noise-gated recordings sit near -68 dB, an untreated mic shows its hiss.
- A word blocks a cut only if it lies wholly inside the quiet. Aligners stretch word spans over neighbouring pauses.
- Snap cut points to the source's frame grid and cut picture and sound at the same times. Where a cut is
  phoneme-matched, keep its length a whole number of frames.
- Mutes ramp over 5 ms *inside* the muted span, so the kept words keep every sample. Every kept piece fades in and out
  over 10 ms, so each join sits at zero.
- Don't chain ffmpeg `afade` filters: it muted the whole track. Build the sound in numpy instead.
- After every render, check picture-to-sound sync. An overlay of a looped still (`-loop 1`) never ends unless you give
  it `-t` and place it in time with `setpts`. Without that it froze the picture past the end of its section.

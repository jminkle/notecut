# A round of editing, step by step

The Nora example: three 14-minute conversations recorded on a website, plus screen-recorder (OBS) footage of the
presenter before, between and after them. Each step writes new files; the recordings are never changed.

## 1. Transcribe every source

See [transcription.md](transcription.md). The output for each recording is `NAME.words.json`
(`{"utterances":[{"speaker":"JOHN","words":[{"w","s","e"}…]}…]}`) plus an `.srt` and a readable transcript.

## 2. Line the sources up and shorten the pauses

`examples/nora-interview/make_full.py` holds the plan: which stretch of which file goes where (the site recordings
were found inside the OBS files by cross-correlating the audio envelopes), and every pause over 1 s shortened, with
0.25 s kept on each side. Run it with an output name ending in `.dry` to print the plan without rendering.

It writes `<video>_clips.csv`, which maps every stretch of the output to its source file and source time. Every
later tool uses that map to turn a time in the video into a time in a recording.

## 3. Watch and write notes

```
review/video_feedback.py series/Nora_Full_Session.mp4
```

For the transcript box, write `series/Nora_Full_Session.words.json` first. `examples/nora-interview/review_words.py`
maps each source transcript through `_clips.csv` into the video's own timeline. Notes go to
`series/Nora_Full_Session_notes.csv`. The syntax is in [note-syntax.md](note-syntax.md).

## 4. Turn the notes into edits

`examples/nora-interview/plan_edits.py` reads the notes, lines each quote up with the transcript (difflib), and
writes `edits_v2.json`: every cut, mute, freeze and subtitle in **source** time, with the words before and after
for the review page. Notes that aren't quotes ("cut from 0:31:02.3 to 0:32:58.8", "freeze my video frame
during …") are written as short rules in the same file.

## 5. Render

```
DRY=1 python3 examples/nora-interview/make_full_v3.py series/Nora_Full_Session_v3.mp4   # plan + audits only
AUDIO_ONLY=1 python3 examples/nora-interview/make_full_v3.py series/Nora_Full_Session_v3.mp4
python3 measure/check_edits.py series/Nora_Full_Session_v3.audio.wav series/Nora_Full_Session_v3.edits.json
python3 examples/nora-interview/make_full_v3.py series/Nora_Full_Session_v3.mp4         # ~25 min for 42 min of 1080p
```

The dry run prints every join (where the silence came from, whether the picture freezes), the cut edges that fall
inside speech, and the picture-jump list. The audio-only render plus `check_edits.py` catches a bad join in about a
minute.

## 6. Review every edit

```
review/review_edits.py series/Nora_Full_Session_v3.mp4
```

Each edit plays in context; O plays the same spot in the original. Verdicts and comments go to
`series/Nora_Full_Session_v3_review.json`. To review only what changed, pre-fill the file with the edits you
approved last time, as v3 did.

## 7. The next version

`examples/nora-interview/plan_v3.py` is what version 3 was built from. It keeps every approved v2 edit and lists a
hand-measured fix for each rejected one, with the comment it answers. Each fix is either a phoneme-matched `cut`
or a `join` (the exact end of the last kept word, the exact start of the next, and the silence to keep between
them). The measurements were made with the tools in `measure/` ([precise-cuts.md](precise-cuts.md)).

## Sound

- **Loudness:** each speaker turn is brought to the same speech level (median word level -25 dB), using the speaker
  labels in the transcripts. Gain changes ramp gently in the gaps between turns, so nothing pumps. In the Nora video
  the AI's voice sat 3 dB below the presenter's in every conversation. After leveling both are at -25.0 dB, and the
  spread between minutes went from 4.9 dB to 2.9 dB.
- **Peaks:** a look-ahead limiter (5 ms look-ahead, 80 ms release) holds everything under -1.5 dBFS. It was active for
  about 20 s of 42 minutes.
- **Screen-recorder sections:** raised to the level of the site recordings, with a gentle expander that lowers the
  room hiss between words by up to 10 dB.

## Picture

- **Freeze frames:** a still of the speaker's half (or the whole frame) laid over the picture for the stretch asked for.
- **Dissolves:** every join between two kept pieces is scored by the change in a 64×36 grey thumbnail. Where the
  score is above 9 (the median is about 5), the last frame before the cut fades out over the next shot in 0.2 s.
  That caught every switch between sources and the big content cuts: 45 of 199 joins in the Nora video.

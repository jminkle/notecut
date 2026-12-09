# Example: the Nora interview

A 50-minute session: an intro, three 14-minute conversations with an AI character recorded on its website, and
closing thoughts, all caught by a screen recorder (OBS) as well. The finished full-session cut is 42½ minutes.
These scripts are the project as it was built. They name its files directly, so treat them as a template: copy
the folder into your own project's `edit/` folder and change the file names, offsets and rules at the top.

| Script | Role |
|---|---|
| `make_full.py` | Sources, offsets (each site recording found inside the OBS file by audio cross-correlation), sections, and the pause-cut plan. `OUT.dry` prints the plan only. |
| `plan_edits.py` | The review notes (`_notes.csv`) turned into `edits_v2.json`: quotes with `[]` lined up with the transcript, "cut …" notes, gap collapses for sniffs and ums, and hand-written rules for notes that aren't quotes. |
| `plan_v3.py` | Version 3: the approved v2 edits plus a measured fix for every rejected one, each with the review comment it answers. A fix is either a phoneme-matched `cut` (a, b) or a `join` (L, R, pause). |
| `make_full_v3.py` | The renderer: keep lists, joins (mute + cut + optional freeze), the sound built in numpy (OBS gain and hiss expander, exact mutes, per-speaker-turn leveling, look-ahead limiter), the picture with ffmpeg (select, freezes, dissolves at picture jumps, subtitles). `DRY=1` and `AUDIO_ONLY=1` stop early. |
| `review_words.py` | Each source transcript mapped through `_clips.csv` into a video's timeline (`<video>.words.json`), for the transcript boxes in the review pages. |

Layout it expects (run everything from the project folder):

```
project/
  <the source recordings>.mp4
  transcripts/   NAME.words.json (WhisperX + speakers)
  edit/          these scripts, words/ (aligner output used for the pause cuts)
  series/        rendered videos, _clips.csv, .words.json, _notes.csv, .edits.json, _review.json
```

These scripts need `/usr/bin/python3` or any Python with numpy.

# notecut

Edit talk, interview and meeting videos by **writing notes** instead of dragging clips on a timeline.

You watch the video in a browser page, pause wherever something should change, and type what you want in plain
words, quoting the transcript: `"Cool. So we had a demo conversation and [] you said, [] you wouldn't remember"`.
The scripts turn the notes into precise edits on word boundaries and render a new version. Then you review
every edit in a second browser page (approve, reject, comment) and the next version is built from your verdicts.

## Where this came from

These tools and methods were developed with Claude Code over the course of editing three very different styles
of video. Two of them:

- https://www.youtube.com/watch?v=BT2oikkM-oY
- https://www.youtube.com/watch?v=NDxroyhE4FI

Getting things right took a lot of iterations. Open this repo in Claude Code (or a similar coding agent) to get a
head start on editing your own videos: it can read the docs and scripts and adapt them to your recordings.

One of the projects, a 50-minute recording of three conversations with an AI character (Nora) plus the
screen-recorded footage around them, is included as a worked example (`examples/nora-interview/`).

## What's in it

| Folder | Tool | What it does |
|---|---|---|
| `transcribe/` | `prepare.sh`, `colab_job.py`, `build_transcript.py` | Word-timed transcript with speaker labels: WhisperX large-v3 + wav2vec2 alignment + pyannote diarization, run on a Google Colab GPU. Writes `.srt`, `.words.json`, `.words.csv`, a readable transcript and a review file. |
| `record/` | `big_clock.py` | A big always-on-top interview timer with your segment plan, for recording. |
| `pausecut/` | `plan_cuts.py`, `render.py` | Shortens every pause longer than 1 s without touching a word: the cut points come from the audio itself, with the word timings as a safety net. |
| `review/` | `video_feedback.py` | The note-taking page: the video plays in the page, the transcript scrolls beside it (click a word to jump there), and every note is saved with its time to `<video>_notes.csv`. |
| `review/` | `review_edits.py` | The edit-review page: lists every edit of a new version; click one to play it in context, press O to hear the same spot in the original, then Approve / Reject / Not sure plus a comment. Saved to `<video>_review.json`. |
| `measure/` | `envelope.py`, `bands.py`, `formant.py`, `ear.py`, `chunks.py`, `check_edits.py` | Finding exact word boundaries and checking finished joins. See [docs/precise-cuts.md](docs/precise-cuts.md). |
| `examples/nora-interview/` | `make_full.py`, `plan_edits.py`, `plan_v3.py`, `make_full_v3.py`, `review_words.py` | The multi-source session build: several recordings joined, review notes turned into edits, silence pauses, freeze frames, subtitles, loudness leveling, dissolves at picture jumps. |

## The workflow

1. **Record.** Keep each source file untouched; every later step writes new files.
2. **Transcribe** each recording ([docs/transcription.md](docs/transcription.md)).
3. **Rough cut:** shorten the long pauses (`pausecut/`).
4. **Watch and write notes** with `review/video_feedback.py video.mp4`. The syntax is in
   **[docs/note-syntax.md](docs/note-syntax.md)**. It's plain English plus a few conventions: `[]` for cut words,
   `[.7 s of silence]` for a pause, "freeze my video frame during …", "put in a subtitle …".
5. **Plan the edits** from the notes (`plan_edits.py` in the example): every edit is stored in *source* time, so it survives re-rendering.
6. **Render** (`make_full_v3.py` in the example): cuts on the frame grid, sound assembled sample by sample,
   speaker turns leveled, peaks limited, dissolves where the picture jumps.
7. **Review every edit** with `review/review_edits.py new_version.mp4`, then fix what you rejected and render again.
   Edits you approved carry over unchanged; only the changed ones need a second look.

[docs/workflow.md](docs/workflow.md) walks through a real round of this, with commands.

## Rules the edits follow

- **Never clip a word.** Cut only in the quiet between words. Where words run together, find the boundary by
  measurement (spectral bands, formants), not by the aligner, whose word times are often 0.1–0.15 s off.
- **When in doubt, leave space and silence it.** Mute the stretch between the last kept word and the next one to
  digital zero, keep a natural pause, and freeze the speaker's picture during it if lips would otherwise move.
- **Picture and sound are cut at the same frame-aligned times**, so they can't drift apart.
- **Check every join by listening, and with the ear:** `measure/check_edits.py` transcribes each finished join so a
  repeated or missing word shows up before you spend 25 minutes rendering video.

## Requirements

- macOS or Linux, `ffmpeg` (8.x tested), Python 3 with `numpy`.
- For the ear and quick transcripts: [whisper.cpp](https://github.com/ggml-org/whisper.cpp) (`whisper-cli`) and the
  `ggml-large-v3-turbo.bin` model (default path `~/.cache/whisper-cpp/`, or set `WHISPER_MODEL`).
- For the full transcripts: a Google Colab GPU runtime and a Hugging Face token with access to
  `pyannote/speaker-diarization-community-1`.
- The review pages run on `127.0.0.1` only (ports 8765 and 8766) and open in your default browser.

## License

MIT, see [LICENSE](LICENSE).

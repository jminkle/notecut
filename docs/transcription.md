# Transcription

The best transcripts came from WhisperX large-v3 with wav2vec2 word alignment and pyannote speaker diarization,
run on a Colab GPU (an L4 takes 2–5 minutes for an hour of audio, plus about 2 minutes of installs). whisper.cpp on
the Mac makes a useful second opinion and is what `measure/ear.py` uses.

## Steps

1. Prepare the audio and the job:
   ```
   transcribe/prepare.sh recording.mp4 talk1 /tmp/talk1 2 "Names and unusual words, e.g. Nora, pyannote"
   ```
   This writes 16 kHz mono FLAC parts under 10 MB each (browser upload limit), `job.json`, a copy of `colab_job.py`,
   and `launcher_line.txt`, one line to paste into a Colab cell.
2. In Colab, choose a GPU runtime, paste the launcher line into a cell and run it. It shows an upload button until
   `job.json`, `colab_job.py` and every audio part are there, then runs the job and downloads `talk1_results.zip`
   (`aligned.json`, `diarization.json`, `raw_segments.json`).
   - Store your Hugging Face token as a Colab secret named `HF_TOKEN`. The token's account must have accepted the
     terms of `pyannote/speaker-diarization-community-1`.
3. Build the transcript files:
   ```
   python3 transcribe/build_transcript.py aligned.json diarization.json transcripts --name talk1 \
       --title "Talk 1" --source recording.mp4 --names SPEAKER_00=JOHN,SPEAKER_01=NORA
   ```
   Find who is SPEAKER_00 from the first lines (introductions). The builder also fixes turn edges: diarization often
   puts the first or last 1–3 words of a turn on the wrong speaker, so a sentence split across a speaker change goes
   to whoever said most of it.
4. Optional cross-check on the Mac (about 4 minutes per hour of audio on an M1 Pro):
   ```
   whisper-cli -m ~/.cache/whisper-cpp/ggml-large-v3-turbo.bin -f talk1.wav -l en -ojf -of cpp -t 8
   ```
   Then run step 3 with `CPP_JSON=cpp.json` to add a list of the places where the two disagree.

If each speaker is on their own audio channel, transcribe the channels separately instead of diarizing.
When you're finished, disconnect and delete the Colab runtime.

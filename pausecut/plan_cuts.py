#!/usr/bin/env python3
"""Plan pause cuts for one video: every silence longer than MIN_PAUSE is shortened to KEEP seconds.

Silence comes from the audio itself (ffmpeg silencedetect); word timestamps are a safety net so no
spoken word (even a quiet "um" or overlapping speech) falls inside a cut. Cut points are snapped to the
video frame grid so picture and sound stay in sync after many cuts.

Usage: plan_cuts.py VIDEO WORDS.json OUT_PREFIX [--min 1.0] [--keep 0.4] [--noise -40]
WORDS.json: WhisperX aligned.json, or whisper.cpp -ojf json.
Writes OUT_PREFIX.keep.json (segments to keep) and OUT_PREFIX_clips.csv (output time -> source time).
"""
import argparse, csv, json, math, re, subprocess

ap = argparse.ArgumentParser()
ap.add_argument('video'); ap.add_argument('words'); ap.add_argument('out')
ap.add_argument('--min', type=float, default=1.0, help='pauses longer than this are cut (s)')
ap.add_argument('--keep', type=float, default=0.4, help='pause length left after a cut (s)')
ap.add_argument('--noise', type=float, default=-40, help='silence threshold (dB)')
ap.add_argument('--head', type=float, default=0.5, help='silence kept before the first sound (s)')
ap.add_argument('--no-protect', action='store_true', help='words only label the clips; do not block cuts (use when word times are unreliable)')
ap.add_argument('--tail', type=float, default=1.5, help='silence kept after the last sound (s)')
a = ap.parse_args()

probe = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', a.video],
                                  capture_output=True, text=True, check=True).stdout)
dur = float(probe['format']['duration'])
v = next(s for s in probe['streams'] if s['codec_type'] == 'video')
num, den = map(int, v['r_frame_rate'].split('/'))
FR = 1.0 / (num / den)

# Silences from the audio
log = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', a.video, '-vn', '-af',
                      f'silencedetect=noise={a.noise}dB:d={a.min}', '-f', 'null', '-'],
                     capture_output=True, text=True).stderr
starts = [float(x) for x in re.findall(r'silence_start: ([\d.]+)', log)]
ends = [float(x) for x in re.findall(r'silence_end: ([\d.]+)', log)]
if len(ends) < len(starts):
    ends.append(dur)
sil = list(zip(starts, ends))

# Words
wj = json.load(open(a.words))
words = []
if 'segments' in wj:                                   # WhisperX
    for s in wj['segments']:
        for w in s.get('words', []):
            if 'start' in w:
                words.append((w['start'], w['end'], w['word']))
else:                                                  # whisper.cpp -ojf
    for seg in wj['transcription']:
        for t in seg.get('tokens', []):
            txt = t['text']
            if txt.startswith('[_') or not txt.strip():
                continue
            t0 = t['offsets']['from'] / 1000; t1 = t['offsets']['to'] / 1000
            # whisper.cpp stretches a word's start back over the pause before it; the speech is at the end
            words.append((max(t0, t1 - 0.5), t1, txt.strip()))
words.sort()

# Split each silence around any word inside it
gaps, conflicts = [], []
for s, e in sil:
    # a word only blocks a cut if it lies wholly inside the silence; aligners often stretch a word's span
    # over the pause next to it, and the audio (below the threshold for over a second) says nothing is spoken there
    inside = [] if a.no_protect else [w for w in words if w[0] >= s - 0.05 and w[1] <= e + 0.05]
    cur = s
    for w in inside:
        conflicts.append((s, e, w))
        if w[0] - cur > a.min:
            gaps.append((cur, w[0]))
        cur = max(cur, w[1])
    if e - cur > a.min:
        gaps.append((cur, e))

snap_up = lambda t: math.ceil(t / FR - 1e-6) * FR
snap_dn = lambda t: math.floor(t / FR + 1e-6) * FR
half = a.keep / 2
cuts = []
for s, e in gaps:
    if s <= 0.01:                                      # leading silence
        c0, c1 = 0.0, snap_dn(e - a.head)
    elif e >= dur - 0.05:                              # trailing silence
        c0, c1 = snap_up(s + a.tail), snap_dn(dur)
    else:
        c0, c1 = snap_up(s + half), snap_dn(e - half)
    if c1 - c0 >= FR:
        cuts.append((c0, c1))

keep, t = [], 0.0
for c0, c1 in cuts:
    if c0 > t:
        keep.append([round(t, 3), round(c0, 3)])
    t = c1
end = snap_dn(dur)
if end - t >= FR:
    keep.append([round(t, 3), round(end, 3)])

def text_in(s, e):
    return ' '.join(w[2] for w in words if w[0] >= s - 0.05 and w[0] < e)

out_t = 0.0
with open(a.out + '_clips.csv', 'w', newline='') as f:
    wr = csv.writer(f)
    wr.writerow(['clip', 'out_start', 'out_end', 'src_start', 'src_end', 'source', 'text'])
    for i, (s, e) in enumerate(keep):
        wr.writerow([i, f'{out_t:.3f}', f'{out_t + e - s:.3f}', f'{s:.3f}', f'{e:.3f}', a.video.split('/')[-1], text_in(s, e)[:300]])
        out_t += e - s
json.dump({'video': a.video, 'frame': FR, 'keep': keep, 'cuts': cuts, 'settings': vars(a)}, open(a.out + '.keep.json', 'w'), indent=1)

removed = sum(c1 - c0 for c0, c1 in cuts)
print(f'{a.video.split("/")[-1]}: {dur/60:.2f} min -> {out_t/60:.2f} min; {len(cuts)} pauses cut, {removed:.0f} s removed; '
      f'{len(conflicts)} words found inside detected silences (protected)')

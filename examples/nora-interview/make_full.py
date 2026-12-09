#!/usr/bin/python3
"""Build the full-session video: OBS footage before/between/after each conversation + the site recordings,
with every pause longer than 1 s shortened, never touching a word.

Pause rules (conservative; when in doubt a pause stays):
  - silence = 10 ms frames whose PEAK is below a threshold set just above that recording's own noise floor,
    lasting > 1.0 s without a single louder frame;
  - word timings (WhisperX / whisper.cpp) remove any part of a silence they cover (OBS-1: any overlap at all;
    others: words lying wholly inside a silence, since those aligners stretch spans over neighbouring pauses);
  - 0.25 s of the pause is kept on each side of every cut, so word onsets and tails stay intact;
  - cut points sit on the source's frame grid.
Joins between OBS and site footage are placed in a silent moment of the site audio.
Output: 1920x1080, 30 fps; site footage (1408x640) scaled to full width and letterboxed. Audio 48 kHz stereo.
Usage: /usr/bin/python3 make_full.py OUT.mp4   (run in the Nora folder)
"""
import csv, json, math, os, subprocess, sys
import numpy as np

S = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'words') + '/'   # word timings (copied from the session scratchpad)
OUT = sys.argv[1]
OBS1, OBS3 = '2026-12-07 19-00-05.mp4', '2026-12-08 01-50-58.mp4'
SITE = {1: 'nuance-conversation (2).mp4', 2: 'nuance-conversation (1).mp4', 3: 'nuance-conversation (3).mp4'}
# where each site recording starts inside its OBS file (audio envelope cross-correlation; start and end agree to 0.01 s)
OFF = {1: (OBS1, 113.42), 2: (OBS1, 1078.11), 3: (OBS3, 51.38)}
MIN, PAD, FRAME = 1.0, 0.25, 0.01


def probe(f):
    j = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', f],
                                  capture_output=True, text=True, check=True).stdout)
    v = next(s for s in j['streams'] if s['codec_type'] == 'video')
    n, d = map(int, v['r_frame_rate'].split('/'))
    return float(j['format']['duration']), d / n


def audio(f):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-vn', '-ac', '1', '-ar', '8000', '-f', 's16le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def peaks(x, a, b):
    s = x[int(a * 8000):int(b * 8000)]
    n = len(s) // 80
    return 20 * np.log10(np.abs(s[:n * 80].reshape(n, 80)).max(1) + 1e-9)   # 10 ms peaks


def load_words(kind, path, shift=0.0):
    j = json.load(open(path))
    if kind == 'whisperx':
        return [(w['start'] + shift, w['end'] + shift, w['word']) for s in j['segments'] for w in s.get('words', []) if 'start' in w]
    out = []
    for seg in j['transcription']:
        for t in seg['tokens']:
            if t['text'].startswith('[_') or not t['text'].strip():
                continue
            out.append((t['offsets']['from'] / 1000 + shift, t['offsets']['to'] / 1000 + shift, t['text'].strip()))
    return out


def plan(x, a, b, thr, words, strict, fr):
    """Keep-list (absolute source times) for range [a,b]."""
    p = peaks(x, a, b)
    quiet = p < thr
    runs, i = [], 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]:
                j += 1
            if (j - i) * FRAME > MIN:
                runs.append((a + i * FRAME, a + j * FRAME))
            i = j
        else:
            i += 1
    gaps = []
    for s, e in runs:
        if strict:
            block = [w for w in words if w[0] < e and w[1] > s]
        else:
            block = [w for w in words if w[0] >= s - 0.05 and w[1] <= e + 0.05]
        cur = s
        for w in sorted(block):
            if w[0] - cur > MIN:
                gaps.append((cur, w[0]))
            cur = max(cur, w[1])
        if e - cur > MIN:
            gaps.append((cur, e))
    up = lambda t: math.ceil(t / fr - 1e-6) * fr
    dn = lambda t: math.floor(t / fr + 1e-6) * fr
    cuts = []
    for s, e in gaps:
        c0, c1 = up(s + PAD), dn(e - PAD)
        if c1 - c0 >= fr:
            cuts.append((c0, c1))
    keep, t = [], up(a)
    for c0, c1 in cuts:
        if c0 > t:
            keep.append((t, c0))
        t = c1
    end = dn(b)
    if end - t >= fr:
        keep.append((t, end))
    return keep, cuts


def quiet_point(x, a, b, thr, last=False):
    """Middle of the first (or last) quiet stretch of >= 0.15 s inside [a,b]; falls back to a (or b)."""
    p = peaks(x, a, b)
    q = p < thr
    runs, i = [], 0
    while i < len(q):
        if q[i]:
            j = i
            while j < len(q) and q[j]:
                j += 1
            if j - i >= 15:
                runs.append((i, j))
            i = j
        else:
            i += 1
    if not runs:
        return b if last else a
    i, j = runs[-1] if last else runs[0]
    return a + (i + j) / 2 * FRAME


def floor_thr(x, a, b, margin=8.0):
    return float(np.percentile(peaks(x, a, b), 20)) + margin


X = {f: audio(f) for f in [OBS1, OBS3] + list(SITE.values())}
INFO = {f: probe(f) for f in X}
W_OBS1 = load_words('whisperx', S + 'obs1_whisperx.json')
W_SITE = {1: load_words('whisperx', S + 'site1_whisperx.json'), 2: load_words('whisperx', S + 'site2_whisperx.json'),
          3: load_words('whisperx', S + 'site3_whisperx.json')}
W_OBS3 = load_words('cpp', S + 'obs3_pre_cpp.json') + load_words('cpp', S + 'obs3_post_cpp.json', 945.6)
SITE_THR = -45.0   # audited on the three episodes: no word audio inside any cut (gate floor is -68 dB)

# joins: a quiet moment near the start and end of each site recording
J = {}
for n, f in SITE.items():
    d = INFO[f][0]
    J[n] = (quiet_point(X[f], 0, 5, SITE_THR), quiet_point(X[f], d - 5, d, SITE_THR, last=True))

segs = []   # (label, file, a, b, thr, words, strict)
def obs(label, f, a, b, words, strict):
    segs.append((label, f, a, b, floor_thr(X[f], a, b), words, strict))
def site(n):
    f = SITE[n]
    segs.append((f'Conversation {n} (site recording)', f, J[n][0], J[n][1], SITE_THR, W_SITE[n], False))

o1, o2, o3 = OFF[1][1], OFF[2][1], OFF[3][1]
obs('OBS intro', OBS1, 0, o1 + J[1][0], W_OBS1, True)
site(1)
obs('OBS between 1 and 2 (sign-up; email on screen)', OBS1, o1 + J[1][1], o2 + J[2][0], W_OBS1, True)
site(2)
obs('OBS after conversation 2', OBS1, o2 + J[2][1], INFO[OBS1][0], W_OBS1, True)
obs('OBS before conversation 3', OBS3, 0, o3 + J[3][0], W_OBS3, False)
site(3)
obs('OBS after conversation 3 (closing thoughts)', OBS3, o3 + J[3][1], INFO[OBS3][0], W_OBS3, False)

inputs, filt, labels, rows, t_out = [], [], [], [], 0.0
report = []
for k, (label, f, a, b, thr, words, strict) in enumerate(segs):
    fr = INFO[f][1]
    keep, cuts = plan(X[f], a, b, thr, words, strict, fr)
    s0, s1 = keep[0][0], keep[-1][1]
    inputs += ['-ss', f'{s0:.3f}', '-to', f'{s1:.3f}', '-i', f]
    expr = '+'.join(f'between(t,{ka - s0:.4f},{kb - s0 - 0.0005:.4f})' for ka, kb in keep)
    vf = (f"select='{expr}',setpts=N/FRAME_RATE/TB,fps=30,"
          f"scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p")
    af = f"aselect='{expr}',asetpts=N/SR/TB,aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo"
    filt.append(f"[{k}:v]{vf}[v{k}];[{k}:a]{af}[a{k}]")
    labels.append(f'[v{k}][a{k}]')
    seg_start = t_out
    for ka, kb in keep:
        txt = ' '.join(w[2] for w in words if ka - 0.05 <= w[0] < kb)
        rows.append([len(rows), f'{t_out:.3f}', f'{t_out + kb - ka:.3f}', f'{ka:.3f}', f'{kb:.3f}', f, label, txt[:300]])
        t_out += kb - ka
    report.append((label, f, a, b, thr, len(cuts), sum(c1 - c0 for c0, c1 in cuts), seg_start, t_out))

filt.append(''.join(labels) + f'concat=n={len(segs)}:v=1:a=1[v][a]')
script = OUT + '.filter.txt'
open(script, 'w').write(';'.join(filt))
base = OUT.rsplit('.', 1)[0]
with open(base + '_clips.csv', 'w', newline='') as fh:
    w = csv.writer(fh)
    w.writerow(['clip', 'out_start', 'out_end', 'src_start', 'src_end', 'source', 'section', 'text'])
    w.writerows(rows)
hm = lambda s: f'{int(s // 60)}:{s % 60:04.1f}'
for label, f, a, b, thr, nc, rem, o0, o1_ in report:
    print(f'{hm(o0):>7}-{hm(o1_):>7}  {label}: {f} {hm(a)}-{hm(b)}, threshold {thr:.1f} dB, {nc} pauses cut ({rem:.0f} s)')
print(f'total {hm(t_out)}')
sys.stdout.flush()
if OUT.endswith(".dry"): sys.exit(0)
subprocess.run(['ffmpeg', '-v', 'error', '-y'] + inputs + ['-filter_complex_script', script, '-map', '[v]', '-map', '[a]',
                '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', OUT],
               check=True)
print('wrote', OUT)

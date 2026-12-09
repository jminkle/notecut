#!/usr/bin/env python3
"""Merge WhisperX aligned words with pyannote diarization into editing-ready transcript files.

Usage: python3 build_transcript.py aligned.json diarization.json OUTDIR --name NAME --title "Title" [--source file.mp4]
          [--names SPEAKER_00=JOHN,SPEAKER_01=NORA]
Env CPP_JSON=<whisper.cpp -ojf json> adds a cross-check section to the review file.
Outputs OUTDIR/NAME.transcript.txt, .srt, .words.csv, .words.json, .review.md
"""
import json, sys, csv, os, re

import argparse
ap = argparse.ArgumentParser()
ap.add_argument('aligned'); ap.add_argument('diarization'); ap.add_argument('outdir')
ap.add_argument('--name', required=True); ap.add_argument('--title', default='')
ap.add_argument('--source', default=''); ap.add_argument('--names', default='')
args = ap.parse_args()
aligned_p, diar_p, outdir = args.aligned, args.diarization, args.outdir
names = dict(kv.split('=', 1) for kv in args.names.split(',') if '=' in kv)
os.makedirs(outdir, exist_ok=True)
BASE = os.path.join(outdir, args.name)

al = json.load(open(aligned_p))
dz = json.load(open(diar_p))
turns = dz.get('exclusive') or dz['segments']   # exclusive = one speaker at a time
allturns = dz['segments']                        # with overlaps, for flagging

def spk_at(t0, t1, tl):
    """Speaker with most overlap with [t0,t1]; nearest turn if none."""
    best, bo = None, 0.0
    for s, e, k in tl:
        if e < t0:
            continue
        if s > t1:
            break
        o = min(e, t1) - max(s, t0)
        if o > bo:
            best, bo = k, o
    if best is None:
        mid = (t0 + t1) / 2
        best = min(tl, key=lambda x: min(abs(x[0] - mid), abs(x[1] - mid)))[2]
    return best

def overlap_count(t0, t1):
    ks = {k for s, e, k in allturns if s < t1 and e > t0}
    return len(ks)

# Flatten words (fill any missing timings from neighbours)
words = []
for seg in al['segments']:
    for w in seg.get('words', []):
        words.append(dict(w))
for i, w in enumerate(words):
    if 'start' not in w:
        prev = next((words[j]['end'] for j in range(i - 1, -1, -1) if 'end' in words[j]), 0.0)
        w['start'] = w['end'] = prev
        w['score'] = 0.0
        w['untimed'] = True

turns.sort(); allturns.sort()
for w in words:
    w['speaker_id'] = spk_at(w['start'], w['end'], turns)
    w['overlap'] = overlap_count(w['start'], w['end']) > 1

# Smooth: a single word flipped between two same-speaker neighbours, inside 0.3 s gaps, is likely a boundary error
for i in range(1, len(words) - 1):
    a, b, c = words[i - 1], words[i], words[i + 1]
    if a['speaker_id'] == c['speaker_id'] != b['speaker_id'] and b['start'] - a['end'] < 0.3 and c['start'] - b['end'] < 0.3:
        b['speaker_id'] = a['speaker_id']
        b['smoothed'] = True

# Sentence rule: speakers rarely change mid-sentence. If a sentence (split on . ? !) has words from two
# speakers and the minority side is 1-3 words, give those words to the majority speaker.
sent = []
for i, w in enumerate(words):
    sent.append(w)
    if re.search(r'[.?!]["\')]?$', w['word']) or i == len(words) - 1:
        tally = {}
        for x in sent:
            tally[x['speaker_id']] = tally.get(x['speaker_id'], 0) + 1
        if len(tally) == 2:
            major = max(tally, key=tally.get)
            if min(tally.values()) <= 3 and tally[major] > min(tally.values()):
                for x in sent:
                    if x['speaker_id'] != major:
                        x['speaker_id'] = major; x['moved'] = True
        sent = []

def name(k):
    return names.get(k, k)

# Utterances: consecutive words, same speaker, gap < 1.5 s
utts = []
for w in words:
    gap = w['start'] - utts[-1]['end'] if utts else 0
    ended = bool(utts) and re.search(r'[.?!]$', utts[-1]['words'][-1]['word'])
    if utts and utts[-1]['speaker_id'] == w['speaker_id'] and (gap < 1.5 or (gap < 4 and not ended)):
        u = utts[-1]
        u['words'].append(w); u['end'] = max(u['end'], w['end'])
    else:
        utts.append({'speaker_id': w['speaker_id'], 'start': w['start'], 'end': w['end'], 'words': [w]})
utts = [u for u in utts if u['words']]
for u in utts:
    u['speaker'] = name(u['speaker_id'])
    u['text'] = ' '.join(x['word'] for x in u['words'])

def ts(t, ms=False):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f'{int(h):02d}:{int(m):02d}:{s:06.3f}' if ms else f'{int(h):02d}:{int(m):02d}:{int(s):02d}'

def srt_ts(t):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f'{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}'

# 1. Readable transcript
with open(BASE + '.transcript.txt', 'w') as f:
    f.write(f"{args.title or args.name}{' — ' + args.source if args.source else ''}\n")
    f.write('Transcribed with WhisperX large-v3 + wav2vec2 word alignment; speakers by pyannote community-1.\n\n')
    for u in utts:
        f.write(f"[{ts(u['start'])}] {u['speaker']}: {u['text']}\n\n")

# 2. Words CSV + JSON
with open(BASE + '.words.csv', 'w', newline='') as f:
    wr = csv.writer(f)
    wr.writerow(['index', 'start', 'end', 'start_tc', 'speaker', 'word', 'confidence', 'overlap'])
    for i, w in enumerate(words):
        wr.writerow([i, f"{w['start']:.3f}", f"{w['end']:.3f}", ts(w['start'], True), name(w['speaker_id']),
                     w['word'], f"{w.get('score', 0):.3f}", int(w['overlap'])])
json.dump({'source': args.source, 'speakers': {k: name(k) for k in sorted({w['speaker_id'] for w in words})},
           'utterances': [{'start': round(u['start'], 3), 'end': round(u['end'], 3), 'speaker': u['speaker'], 'text': u['text'],
                           'words': [{'w': x['word'], 's': round(x['start'], 3), 'e': round(x['end'], 3),
                                      'c': round(x.get('score', 0), 3)} for x in u['words']]} for u in utts]},
          open(BASE + '.words.json', 'w'), indent=1)

# 3. SRT: split utterances into captions of <= 12 words / 6 s
n = 0
with open(BASE + '.srt', 'w') as f:
    for u in utts:
        chunk = []
        for x in u['words'] + [None]:
            if x is not None:
                chunk.append(x)
            if chunk and (x is None or len(chunk) >= 12 or chunk[-1]['end'] - chunk[0]['start'] > 6
                          or re.search(r'[.?!]$', chunk[-1]['word'])):
                n += 1
                f.write(f"{n}\n{srt_ts(chunk[0]['start'])} --> {srt_ts(chunk[-1]['end'])}\n"
                        f"{u['speaker']}: {' '.join(c['word'] for c in chunk)}\n\n")
                chunk = []

# 4. Review list
low = [w for w in words if w.get('score', 1) < 0.15 and len(re.sub(r'\W', '', w['word'])) > 3]
ov = [u for u in utts if len(u['words']) >= 3 and sum(x['overlap'] for x in u['words']) / len(u['words']) > 0.3]
moved = [w for w in words if w.get('moved')]
# Compare with the independent whisper.cpp (large-v3-turbo) transcript
diffs = []
CPP = os.environ.get('CPP_JSON')
if CPP and os.path.exists(CPP):
    import difflib
    cj = json.load(open(CPP))
    norm = lambda t: re.sub(r"[^a-z0-9']", '', t.lower())
    other = [norm(t) for seg in cj['transcription'] for t in seg['text'].split()]
    other = [t for t in other if t]
    mine = [norm(w['word']) for w in words]
    sm = difflib.SequenceMatcher(None, mine, other, autojunk=False)
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        if op == 'equal':
            continue
        ours = ' '.join(w['word'] for w in words[a0:a1])
        theirs = ' '.join(other[b0:b1])
        if not ours and len(theirs.split()) <= 1 and theirs in ('you', 'the', 'a', 'and', 'so', 'i', 'uh', 'um'):
            continue
        t = words[min(a0, len(words) - 1)]
        diffs.append((t['start'], name(t['speaker_id']), ours or '(nothing)', theirs or '(nothing)'))
with open(BASE + '.review.md', 'w') as f:
    f.write('# Spots worth checking by ear\n\n')
    f.write(f'## Where the two transcriptions disagree ({len(diffs)})\n\n')
    f.write('WhisperX large-v3 (used) vs. whisper.cpp large-v3-turbo (independent check). Most are trivial (filler, punctuation-level words); real errors usually show up here.\n\n')
    for t0, spk, a, b in diffs:
        f.write(f"- {ts(t0, True)} {spk}: used \"{a}\" | other heard \"{b}\"\n")
    f.write(f'\n## Words moved across a speaker change ({len(moved)})\n\n')
    for w in moved:
        f.write(f"- {ts(w['start'], True)} \"{w['word']}\" -> {name(w['speaker_id'])}\n")
    f.write('\n')
    f.write(f'## Low-confidence words ({len(low)})\n\n')
    for w in low:
        f.write(f"- {ts(w['start'], True)} {name(w['speaker_id'])}: \"{w['word']}\" (conf {w.get('score', 0):.2f})\n")
    f.write(f'\n## Utterances with overlapping speech ({len(ov)})\n\n')
    for u in ov:
        f.write(f"- {ts(u['start'])} {u['speaker']}: {u['text'][:100]}\n")

talk = {}
for u in utts:
    talk[u['speaker']] = talk.get(u['speaker'], 0) + (u['end'] - u['start'])
print('words', len(words), 'utterances', len(utts), 'captions', n)
print('talk time (s):', {k: round(v) for k, v in talk.items()})
print('low-confidence', len(low), 'overlap utterances', len(ov), 'moved', len(moved), 'disagreements', len(diffs))

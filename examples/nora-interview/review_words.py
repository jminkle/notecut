#!/usr/bin/python3
"""Write <video>.words.json next to each edited video, in the edited video's own timeline,
so the review tools (review/video_feedback.py, review/review_edits.py) can show a scrolling transcript.

Usage:  /usr/bin/python3 edit/review_words.py series/Nora_Part1.mp4 [more videos...]
        (no arguments = every series/*_clips.csv)

Each word's source time is mapped through <video>_clips.csv (out = out_start + src - src_start).
Site recordings use ../transcripts/*.words.json (with speakers); OBS files use edit/words/.
"""
import csv, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
NORA = os.path.dirname(HERE)
T, W = os.path.join(NORA, 'transcripts'), os.path.join(HERE, 'words')


def speaker_words(path):
    j = json.load(open(path))
    return [(w['s'], w['e'], w['w'], u.get('speaker', '')) for u in j['utterances'] for w in u['words'] if 's' in w]


def whisperx(path, shift=0.0):
    j = json.load(open(path))
    return [(w['start'] + shift, w['end'] + shift, w['word'], '') for s in j['segments'] for w in s.get('words', []) if 'start' in w]


def cpp(path, shift=0.0):
    """whisper.cpp gives sub-word tokens; a leading space starts a new word."""
    out = []
    for seg in json.load(open(path))['transcription']:
        for t in seg['tokens']:
            x = t['text']
            if x.startswith('[_') or not x.strip():
                continue
            s, e = t['offsets']['from'] / 1000 + shift, t['offsets']['to'] / 1000 + shift
            if out and not x.startswith(' '):
                out[-1] = (out[-1][0], e, out[-1][2] + x, '')
            else:
                out.append((s, e, x.strip(), ''))
    return out


SOURCES = {
    'nuance-conversation (2).mp4': lambda: speaker_words(os.path.join(T, 'nora_part1.words.json')),
    'nuance-conversation (1).mp4': lambda: speaker_words(os.path.join(T, 'nora_part2.words.json')),
    'nuance-conversation (3).mp4': lambda: speaker_words(os.path.join(T, 'nora_interview3.words.json')),
    '2026-12-07 19-00-05.mp4': lambda: whisperx(os.path.join(W, 'obs1_whisperx.json')),
    '2026-12-08 01-50-58.mp4': lambda: cpp(os.path.join(W, 'obs3_pre_cpp.json')) + cpp(os.path.join(W, 'obs3_post_cpp.json'), 945.6),
}
_cache = {}


def words_for(src):
    if src not in _cache:
        _cache[src] = sorted(SOURCES[src]())
    return _cache[src]


def build(video):
    base = os.path.splitext(video)[0]
    out = []
    with open(base + '_clips.csv', newline='') as f:
        for r in csv.DictReader(f):
            o0, s0, s1 = float(r['out_start']), float(r['src_start']), float(r['src_end'])
            for s, e, w, sp in words_for(r['source']):
                if s0 - 0.05 <= s < s1:   # same rule the clip text used
                    out.append({'s': round(o0 + s - s0, 3), 'e': round(o0 + min(e, s1) - s0, 3), 'w': w.strip(), 'sp': sp})
    with open(base + '.words.json', 'w') as f:
        json.dump(out, f, ensure_ascii=False)
    print(f'{base}.words.json: {len(out)} words')


if __name__ == '__main__':
    vids = sys.argv[1:] or [p[:-len('_clips.csv')] + '.mp4' for p in sorted(glob.glob(os.path.join(NORA, 'series', '*_clips.csv')))]
    for v in vids:
        build(os.path.abspath(v))

#!/usr/bin/env python3
"""The "ear": splice pieces of a recording together and hear what whisper makes of the result.

  ear.py MEDIA 368.0-370.41 sil:0.3 370.80-372.6        -> prints the transcript of the splice
  ear.py MEDIA 368.0-370.41 sil:0.3 R-372.6 --try 370.70,370.74,370.78,370.82
         (R is replaced by each --try value in turn: a quick scan for the cleanest cut point)

As a module: from ear import splice; text, tokens = splice(media, [(a, b), ('sil', 0.3), (c, d)])

Uses whisper.cpp (whisper-cli) with large-v3-turbo; set WHISPER_MODEL to another ggml model if you like.
whisper is a forgiving listener: it fills in clipped words and drops small ones ("and", "um") at a hard edge.
So use it to compare candidate cut points and to check a finished join in context (6-12 s), and use
envelope.py / bands.py / formant.py to find the edges themselves.
"""
import json, os, subprocess, sys, tempfile, wave
import numpy as np
from _audio import mono

MODEL = os.environ.get('WHISPER_MODEL', os.path.expanduser('~/.cache/whisper-cpp/ggml-large-v3-turbo.bin'))
PROMPT = 'Um, uh, so, so, we we, you know, like, I I, the the.'     # invites whisper to write down disfluencies


def build(media, parts, fade=0.008, sr=16000):
    x = mono(media, sr=sr)
    fl = int(fade * sr)
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fl))
    out = [np.zeros(sr // 4, np.float32)]
    for p in parts:
        if p[0] == 'sil':
            out.append(np.zeros(int(p[1] * sr), np.float32))
            continue
        s = x[int(round(p[0] * sr)):int(round(p[1] * sr))].copy()
        s[:fl] *= ramp
        s[-fl:] *= ramp[::-1]
        out.append(s)
    out.append(np.zeros(sr // 4, np.float32))
    return np.concatenate(out)


def hear(y, sr=16000):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'x.wav')
        w = wave.open(path, 'wb')
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype('<i2').tobytes())
        w.close()
        subprocess.run(['whisper-cli', '-m', MODEL, '-f', path, '-ojf', '-of', path[:-4], '-l', 'en', '-np', '--prompt', PROMPT],
                       capture_output=True, text=True)
        j = json.load(open(path[:-4] + '.json'))
    toks = [(t['text'], round(t['p'], 2)) for s in j['transcription'] for t in s['tokens'] if not t['text'].startswith('[_')]
    return ''.join(t for t, _ in toks).strip(), toks


def splice(media, parts):
    return hear(build(media, parts))


def _parse(media, args, sub=None):
    parts = []
    for a in args:
        if a.startswith('sil:'):
            parts.append(('sil', float(a[4:])))
        else:
            s, e = a.split('-', 1)
            s = sub if s == 'L' or s == 'R' else float(s)
            e = sub if e in ('L', 'R') else float(e)
            parts.append((s, e))
    return parts


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    media, rest = sys.argv[1], sys.argv[2:]
    tries = None
    if '--try' in rest:
        i = rest.index('--try')
        tries = [float(v) for v in rest[i + 1].split(',')]
        rest = rest[:i] + rest[i + 2:]
    for v in (tries or [None]):
        text, _ = splice(media, _parse(media, rest, v))
        print((f'{v:.3f} | ' if v is not None else '') + text)

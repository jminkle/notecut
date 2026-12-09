#!/usr/bin/env python3
"""envelope.py MEDIA START END : 10 ms peak-level bars, to see where words and pauses are.

  ' ' < -60 dB   . < -50   : < -42   - < -35   = < -28   + < -20   # louder      (50 characters = 0.5 s per row)
Site/meeting recordings that are noise-gated sit near -68 dB between words; untreated mics show their room hiss.
"""
import sys
from _audio import mono, peaks_db

f, a, b = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
p = peaks_db(mono(f, start=a, end=b))
out = []
for i, v in enumerate(p):
    if i % 50 == 0:
        out.append(f'\n{a + i * 0.01:9.2f} ')
    out.append(' ' if v < -60 else '.' if v < -50 else ':' if v < -42 else '-' if v < -35 else '=' if v < -28 else '+' if v < -20 else '#')
print(''.join(out))

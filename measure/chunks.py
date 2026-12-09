#!/usr/bin/env python3
"""chunks.py MEDIA START END [quiet_db=-50] [min_gap_s=0.05] : split a stretch at its quiet dips and transcribe each piece.

The quickest way to learn which sound is which word when the transcript's word times are off (whisper.cpp's are,
by seconds sometimes). For quiet, untreated mics try quiet_db -44 or -46.
"""
import sys
import numpy as np
from _audio import mono, peaks_db
from ear import splice

f, a, b = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
q = float(sys.argv[4]) if len(sys.argv) > 4 else -50
mg = float(sys.argv[5]) if len(sys.argv) > 5 else 0.05
p = peaks_db(mono(f)[int(a * 16000):int(b * 16000)])
quiet = p < q
n, i, edges = len(p), 0, [0]
while i < n:
    if quiet[i]:
        j = i
        while j < n and quiet[j]:
            j += 1
        if (j - i) * 0.01 >= mg:
            edges.append((i + j) // 2)
        i = j
    else:
        i += 1
edges.append(n)
for k in range(len(edges) - 1):
    loud = [i for i in range(edges[k], edges[k + 1]) if not quiet[i]]
    if loud:
        s, e = a + loud[0] * 0.01, a + (loud[-1] + 1) * 0.01
        print(f'{s:9.2f}-{e:9.2f}  {splice(f, [(max(a, s - 0.03), min(b, e + 0.03))])[0]}')

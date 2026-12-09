#!/usr/bin/env python3
"""formant.py MEDIA START END : every 10 ms, level and the first two formants (LPC), to find joins between voiced words.

Where two words run together with no pause, the vowel changes still show:
  * "yeah" (F1 ~550 Hz) -> "you" (F1 < 400, F2 jumps to ~2000)
  * a nasal (n, m) sits at F1 ~200-250 Hz with a dip in level; a vowel after it raises F1 again
  * a stop closure (k, p, t) is a short drop of 15-30 dB
"""
import sys
import numpy as np
from _audio import mono

f, a, b = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
sr, win = 10000, 250
x = mono(f, sr=sr, start=max(0, a - 0.05), end=b + 0.05).astype(np.float64)
x = np.append(x[0], x[1:] - 0.63 * x[:-1])     # pre-emphasis


def lpc(fr, p=12):
    r = np.correlate(fr, fr, 'full')[len(fr) - 1:len(fr) + p]
    if r[0] <= 0:
        return None
    A, e = np.zeros(p + 1), r[0]
    A[0] = 1
    for i in range(1, p + 1):
        k = -(r[i] + np.dot(A[1:i], r[i - 1:0:-1])) / e
        A[1:i + 1] = A[1:i + 1] + k * np.r_[A[i - 1:0:-1], 1]
        e *= 1 - k * k
    return A


t, off = a, (a - max(0, a - 0.05))
while t <= b + 1e-9:
    c = int((t - a + off) * sr)
    fr = x[max(0, c - win // 2):c + win // 2]
    if len(fr) < win:
        break
    fr = fr * np.hamming(win)
    lev = 10 * np.log10((fr ** 2).mean() + 1e-12)
    fs = []
    A = lpc(fr)
    if A is not None:
        for r in np.roots(A):
            if np.imag(r) > 0.01:
                fq, bw = np.angle(r) * sr / 2 / np.pi, -sr / np.pi * np.log(abs(r))
                if 200 < fq < 4000 and bw < 400:
                    fs.append(fq)
    fs = sorted(fs) + [0, 0]
    print(f'{t:9.2f} {lev:6.1f} dB  F1 {fs[0]:5.0f}  F2 {fs[1]:5.0f}  ' + '#' * max(0, int((lev + 70) / 3)))
    t = round(t + 0.01, 3)

#!/usr/bin/env python3
"""bands.py MEDIA START END : every 10 ms, level of the whole signal (T), below 1 kHz (L) and above 3.5 kHz (H).

Digits 0-9 are 6 dB steps relative to the loudest moment in the window (use windows of a few seconds).
Read it like this:
  * H high while L drops      -> a fricative: s, sh, f, th (the start of "see", "she's", "self")
  * T and L drop to 0-2       -> a stop closure (the silent bit inside k, p, t) or a real pause
  * an /s/ or /k/ onset is the cleanest place to cut: cut from one onset to the next identical one and the join is inaudible
"""
import sys
import numpy as np
from _audio import mono

f, a, b = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
x = mono(f, start=a, end=b)
hop, win = 160, 320
n = (len(x) - win) // hop
fr = np.stack([x[i * hop:i * hop + win] for i in range(n)]) * np.hanning(win)
S = np.abs(np.fft.rfft(fr, axis=1)) ** 2
fq = np.fft.rfftfreq(win, 1 / 16000)
db = lambda m: 10 * np.log10(m + 1e-12)
tot, lo, hi = db(S.sum(1)), db(S[:, fq < 1000].sum(1)), db(S[:, fq > 3500].sum(1))
ref = tot.max()
ch = lambda v: ' ' if v - ref + 60 < 0 else str(min(9, int((v - ref + 60) / 6)))
print('ticks every 0.1 s:   ' + ''.join('|' + ' ' * 9 for _ in range(10)))
for s0 in range(0, n, 100):
    seg = range(s0, min(n, s0 + 100))
    print(f'{a + s0 * 0.01:9.2f} T ' + ''.join(ch(tot[i]) for i in seg))
    print(f'{"":9} L ' + ''.join(ch(lo[i]) for i in seg))
    print(f'{"":9} H ' + ''.join(ch(hi[i]) for i in seg))

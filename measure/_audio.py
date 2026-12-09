"""Shared helpers: decode any media file's audio to mono float32 with ffmpeg (cached per process)."""
import subprocess
import numpy as np

_cache = {}


def mono(path, sr=16000, start=None, end=None):
    key = (path, sr, start, end)
    if key not in _cache:
        cmd = ['ffmpeg', '-v', 'error']
        if start is not None:
            cmd += ['-ss', f'{start:.3f}']
        if end is not None:
            cmd += ['-to', f'{end:.3f}']
        cmd += ['-i', path, '-vn', '-ac', '1', '-ar', str(sr), '-f', 's16le', '-']
        raw = subprocess.run(cmd, capture_output=True, check=True).stdout
        _cache[key] = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    return _cache[key]


def peaks_db(x, sr=16000, hop_s=0.01):
    hop = int(sr * hop_s)
    n = len(x) // hop
    return 20 * np.log10(np.abs(x[:n * hop]).reshape(n, hop).max(1) + 1e-9)

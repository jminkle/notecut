#!/usr/bin/env python3
"""Render a cut list (plan_cuts.py .keep.json) into a new video.

Picture and sound are cut together from the original file in one ffmpeg pass (select/aselect on the
same frame-aligned times), so they cannot drift. Joins fall inside silence, so no fades are applied.
Usage: render.py PLAN.keep.json OUT.mp4
"""
import json, subprocess, sys

plan = json.load(open(sys.argv[1]))
out = sys.argv[2]
keep = plan['keep']
expr = '+'.join(f'between(t,{s:.3f},{e - 0.0005:.4f})' for s, e in keep)
t = sum(e - s for s, e in keep)
# every join falls inside silence, so no fades are needed (chained afade filters would mute the rest)
filt = (f"[0:v]select='{expr}',setpts=N/FRAME_RATE/TB[v];"
        f"[0:a]aselect='{expr}',asetpts=N/SR/TB[a]")
script = out + '.filter.txt'
open(script, 'w').write(filt)
cmd = ['ffmpeg', '-v', 'error', '-nostats', '-y', '-i', plan['video'], '-filter_complex_script', script,
       '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
       '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', out]
subprocess.run(cmd, check=True)
print('wrote', out, f'expected {t:.2f} s')

#!/usr/bin/env python3
"""check_edits.py EDITED_VIDEO_OR_AUDIO EDITS.json [--all] : transcribe every changed edit in the finished output.

For each edit (only those marked "changed", unless --all) it plays 3 s before to 3 s after the join in the rendered
file through the ear and prints what is heard next to what was wanted. Run it on the audio-only render before
spending time on the video. If a short window sounds odd, check a longer one: whisper invents words on 1 s snippets.
"""
import json, sys
from _audio import mono
from ear import hear

media, edits = sys.argv[1], json.load(open(sys.argv[2]))
x = mono(media)
for e in edits:
    if not (e.get('changed') or '--all' in sys.argv) or e.get('v2') is None:
        continue
    t, d = e['v2'], e.get('pause_kept', 0)
    a, b = max(0.0, t - 3.0), t + d + 3.0
    text, _ = hear(x[int(a * 16000):int(b * 16000)])
    print(f"#{e['id']:>2} {int(t // 60)}:{t % 60:04.1f} | {text}\n      wanted: {e.get('desc', '')[:120]}")

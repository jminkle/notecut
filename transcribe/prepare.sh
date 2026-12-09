#!/bin/bash
# Prepare a video/audio file for the Colab transcription job.
# Usage: prepare.sh <input media> <name> <workdir> [speakers] [prompt]
# Makes <workdir>/upload/: <name>_p*.flac (each < 10 MB, 16 kHz mono lossless), job.json, colab_job.py,
# and <workdir>/launcher_line.txt (one line to paste into a Colab cell).
set -euo pipefail
IN="$1"; NAME="$2"; WORK="$3"; SPK="${4:-2}"; PROMPT="${5:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
UP="$WORK/upload"
mkdir -p "$UP"
ffmpeg -v error -y -i "$IN" -vn -ac 1 -ar 16000 "$WORK/$NAME.wav"
# 300 s of 16 kHz mono FLAC is about 4-6 MB, safely under the 10 MB upload limit
ffmpeg -v error -y -i "$WORK/$NAME.wav" -f segment -segment_time 300 -c:a flac "$UP/${NAME}_p%d.flac"
cp "$HERE/colab_job.py" "$UP/colab_job.py"
python3 - "$UP" "$NAME" "$SPK" "$PROMPT" <<'EOF'
import json, os, sys, glob
up, name, spk, prompt = sys.argv[1:5]
parts = sorted((os.path.basename(p) for p in glob.glob(f'{up}/{name}_p*.flac')), key=lambda s: int(s.rsplit('_p', 1)[1].split('.')[0]))
json.dump({'name': name, 'parts': parts, 'prompt': prompt, 'speakers': int(spk) if spk else None},
          open(f'{up}/job.json', 'w'), indent=1)
big = [p for p in parts if os.path.getsize(f'{up}/{p}') > 9.5e6]
if big: sys.exit(f'PART TOO BIG: {big}')
print('parts:', parts)
EOF
"$HERE/make_launcher.sh" > "$WORK/launcher_line.txt"
ls -la "$UP"
echo "launcher: $WORK/launcher_line.txt"

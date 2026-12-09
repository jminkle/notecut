#!/bin/bash
# Prints a one-line Colab cell. When run, it clears old job files, then shows an upload button until
# job.json, colab_job.py and every audio part listed in job.json are in /content, then runs colab_job.py.
read -r -d '' PY <<'EOF'
import os, json, glob
from google.colab import files
for f in ['/content/job.json', '/content/colab_job.py']:
    if os.path.exists(f): os.remove(f)
def missing():
    need = ['job.json', 'colab_job.py']
    if os.path.exists('/content/job.json'):
        need += json.load(open('/content/job.json'))['parts']
    return [n for n in need if not os.path.exists('/content/' + n)]
while missing():
    print('waiting for', missing(), flush=True)
    files.upload()
exec(open('/content/colab_job.py').read())
EOF
echo "import base64; exec(base64.b64decode('$(printf '%s\n' "$PY" | base64 | tr -d '\n')'))"

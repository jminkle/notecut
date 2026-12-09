# Colab job: WhisperX large-v3 transcription + wav2vec2 word alignment + pyannote diarization.
# Run by the launcher cell (make_launcher.sh). Reads /content/job.json:
#   {"name": "...", "parts": ["name_p0.flac", ...], "prompt": "...", "speakers": 2}
# Writes /content/<name>_results.zip (raw_segments.json, aligned.json, diarization.json) and downloads it.
import subprocess, sys, os, json, time, traceback, zipfile
import numpy as np

job = json.load(open('/content/job.json'))
NAME = job['name']
OUT = f'/content/{NAME}_out'
os.makedirs(OUT, exist_ok=True)

def pip(*pk):
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', *pk], check=True)

pip('whisperx', 'pyannote.audio')
import torch, whisperx
print('torch', torch.__version__, 'gpu', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NONE', flush=True)

# Audio: decode each part with ffmpeg (split FLAC parts have bad length headers)
def dec(p):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-f', 's16le', '-ac', '1', '-ar', '16000', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
audio = np.concatenate([dec('/content/' + p) for p in job['parts']])
print('audio seconds', round(len(audio) / 16000, 1), flush=True)

# Hugging Face token from Colab Secrets (key icon in Colab's left bar). Name the secret HF_TOKEN.
tok = None
from google.colab import userdata
for k in ('HF_TOKEN',):
    try:
        tok = userdata.get(k)
        if tok:
            print('token from secret', k, flush=True); break
    except Exception as e:
        print('secret', k, '->', type(e).__name__, flush=True)
print('token found:', bool(tok), flush=True)

dev = 'cuda'
# 1. Transcribe
t = time.time()
opts = {'beam_size': 5, 'best_of': 5, 'condition_on_previous_text': False}
if job.get('prompt'):
    opts['initial_prompt'] = job['prompt']
try:
    model = whisperx.load_model('large-v3', dev, compute_type='float16', language='en', asr_options=opts)
except Exception:
    traceback.print_exc()
    model = whisperx.load_model('large-v3', dev, compute_type='float16', language='en')
res = model.transcribe(audio, batch_size=16, language='en')
json.dump(res, open(f'{OUT}/raw_segments.json', 'w'))
print('transcribed', len(res['segments']), 'segments in', round(time.time() - t), 's', flush=True)
del model; torch.cuda.empty_cache()

# 2. Align words
t = time.time()
am, meta = whisperx.load_align_model(language_code='en', device=dev)
al = whisperx.align(res['segments'], am, meta, audio, dev, return_char_alignments=False)
json.dump(al, open(f'{OUT}/aligned.json', 'w'))
print('aligned in', round(time.time() - t), 's', flush=True)
del am; torch.cuda.empty_cache()

# 3. Diarize
t = time.time()
try:
    from pyannote.audio import Pipeline
    pipe = Pipeline.from_pretrained('pyannote/speaker-diarization-community-1', token=tok)
    pipe.to(torch.device('cuda'))
    kw = {'num_speakers': job['speakers']} if job.get('speakers') else {}
    out = pipe({'waveform': torch.from_numpy(audio).unsqueeze(0), 'sample_rate': 16000}, **kw)
    ann = getattr(out, 'speaker_diarization', out)
    excl = getattr(out, 'exclusive_speaker_diarization', None)
    d = {'segments': [[round(s.start, 3), round(s.end, 3), k] for s, _, k in ann.itertracks(yield_label=True)]}
    if excl is not None:
        d['exclusive'] = [[round(s.start, 3), round(s.end, 3), k] for s, _, k in excl.itertracks(yield_label=True)]
    json.dump(d, open(f'{OUT}/diarization.json', 'w'))
    print('diarized', len(d['segments']), 'turns in', round(time.time() - t), 's', flush=True)
except Exception:
    traceback.print_exc()
    print('DIARIZATION FAILED (transcript still saved)', flush=True)

zp = f'/content/{NAME}_results.zip'
with zipfile.ZipFile(zp, 'w') as z:
    for f in os.listdir(OUT):
        z.write(f'{OUT}/{f}', f)
print('ZIP READY', sorted(os.listdir(OUT)), flush=True)
from google.colab import files
files.download(zp)
print('ALL DONE', flush=True)

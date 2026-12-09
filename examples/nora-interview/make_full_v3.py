#!/usr/bin/python3
"""Full session, version 3: make_full.py's pause-cut plan + edit/edits_v3.json (plan_v3.py).

    /usr/bin/python3 edit/make_full_v3.py series/Nora_Full_Session_v3.mp4      (run in the Nora folder)
    DRY=1 ... prints the plan, the audits and the picture-jump list, writes the _clips.csv and .edits.json, no render.

New in v3 (on top of make_full_v2.py):
  * 'join' edits (L, R, pause): sound muted to digital zero from the exact end of the last kept word (L) to the exact
    start of the next one (R); a frame-aligned piece is cut from the middle so `pause` s of silence remain. The silence
    is taken from real pauses next to L or R first; if it still holds the removed words, the speaker's picture is frozen
    over it (John's half of the site picture, or the whole OBS frame). Pause cuts never cut inside a join.
  * mutes ramp over 5 ms *inside* the muted span, so the kept words keep every sample.
  * loudness: each speaker turn (from the transcripts' speaker labels) is brought to the same speech level, with
    gentle gain ramps in the gaps between turns, then a look-ahead peak limiter at -1.5 dBFS catches any peak.
  * picture jumps: every join between two kept pieces is scored by the change in the picture; where it jumps, the
    last frame before the cut dissolves over the next shot for 0.2 s (timing and lip sync unchanged).
  * freeze overlays are short inputs placed in time (setpts), not a still looped over the whole section.
"""
import csv, json, math, os, subprocess, sys, wave
import concurrent.futures as cf
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NORA = os.path.dirname(HERE)
OUT = sys.argv[1]
DRY = os.environ.get('DRY') == '1'
sys.argv = [sys.argv[0], OUT + '.dry']
src = open(os.path.join(HERE, 'make_full.py')).read()
src = src.split("filt.append(''.join(labels)")[0]          # stop before make_full's concat/render
G = {'__file__': os.path.join(HERE, 'make_full.py')}
exec(compile(src, 'make_full.py', 'exec'), G)
segs, plan, X, INFO = G['segs'], G['plan'], G['X'], G['INFO']
sys.path.insert(0, HERE)
import review_words as RW

EDITS = json.load(open(os.path.join(HERE, 'edits_v3.json')))['edits']
SR = 48000
FADE = 0.010           # fade at both ends of every kept piece (the join is at zero on both sides)
MUTE_RAMP = 0.005      # ramp inside a muted span
TARGET = -25.0         # speech level for every turn: median RMS of its words, dB (John's site level is about -25.7)
CEILING = 10 ** (-1.5 / 20)
DISSOLVE = 0.20
JUMP = float(os.environ.get('JUMP', '9.0'))    # picture-change score above which a cut gets a dissolve
hm = lambda s: f'{int(s // 60)}:{s % 60:04.1f}'


def ceil_g(t, fr):
    return round(math.ceil(t / fr - 1e-6) * fr, 4)


def floor_g(t, fr):
    return round(math.floor(t / fr + 1e-6) * fr, 4)


def peaks10(f, a, b):
    s = X[f][max(0, int(a * 8000)):max(0, int(b * 8000))]
    n = len(s) // 80
    return 20 * np.log10(np.abs(s[:n * 80]).reshape(n, 80).max(1) + 1e-9) if n else np.array([])


def quiet_len(f, t, direction, limit, thr):
    """Length of the quiet stretch next to t (after it if direction > 0, before it otherwise); the first 20 ms may be a word's tail."""
    p = peaks10(f, t, t + limit) if direction > 0 else peaks10(f, t - limit, t)[::-1]
    n = 0
    for i, v in enumerate(p):
        if v < thr:
            n = i + 1
        elif i >= 2:
            break
    return n * 0.01


def subtract(keep, cuts, fr):
    out = []
    for ka, kb in keep:
        pieces = [(ka, kb)]
        for ca, cb in cuts:
            nxt = []
            for a, b in pieces:
                if cb <= a or ca >= b:
                    nxt.append((a, b))
                    continue
                if ca > a:
                    nxt.append((a, ca))
                if cb < b:
                    nxt.append((cb, b))
            pieces = nxt
        out += [(a, b) for a, b in pieces if b - a >= 1.5 * fr]
    return out


def union(keep, extra):
    iv = sorted(keep + extra)
    out = []
    for a, b in iv:
        if out and a <= out[-1][1] + 1e-6:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


# ---------- per section: keep lists, joins, cuts, mutes, freezes ----------
sec_plans = []
for k, (label, f, a, b, thr, words, strict) in enumerate(segs):
    fr = INFO[f][1]
    keep, pauses = plan(X[f], a, b, thr, words, strict, fr)
    cuts, mutes, freezes, spans = [], [], [], []
    for e in EDITS:
        if e.get('file') != f:
            continue
        if e['kind'] == 'join':
            L, R, P = e['L'], e['R'], e['pause']
            if not (a - 0.01 <= L <= b + 0.01):
                continue
            spans.append((floor_g(L, fr), ceil_g(R, fr)))
            mutes.append((L, R, e))
            ql = quiet_len(f, L, +1, R - L, thr)
            qr = quiet_len(f, R, -1, R - L, thr)
            if R - L <= P + 2 * fr:
                ca = cb = None
                left, right = R - L, 0.0
            else:
                left = min(ql, P / 2)
                right = min(qr, P - left)
                left = P - right                       # whatever is still missing comes from the left side
                ca, cb = ceil_g(L + left, fr), floor_g(R - right, fr)
                if cb - ca < 1.5 * fr:
                    ca = cb = None
            e['cut'] = [ca, cb]
            e['quiet'] = [round(ql, 2), round(qr, 2)]
            # does the silence that stays still hold the removed words? then freeze the speaker's picture
            kept = [(L + 0.02, ca if ca else R - 0.02)] + ([(cb, R - 0.02)] if cb else [])
            loud = max([float(peaks10(f, x0, x1).max()) for x0, x1 in kept if x1 - x0 >= 0.02] or [-99])
            e['freeze'] = None
            if loud > thr + 6:
                e['freeze'] = 'right' if f.startswith('nuance') else 'full'
                freezes.append((L, R, e))
            if ca:
                cuts.append((ca, cb, e))
            continue
        if e['kind'] not in ('cut', 'mute', 'freeze'):
            continue
        ea = e['a'] if e['a'] is not None else a
        eb = e['b'] if e['b'] is not None else b
        if e['a'] is None and not (a <= e['b'] <= b + 0.01):
            continue
        if e['b'] is None and not (a - 0.01 <= e['a'] <= b):
            continue
        if eb <= a or ea >= b:
            continue
        if e['kind'] == 'cut' and e.get('changed'):       # a hand-placed cut: keep its length a whole number of frames
            ea = floor_g(ea, fr)
            eb = round(ea + round((e['b'] - e['a']) / fr) * fr, 4)
        item = (max(ea, a - 1), min(eb, b + 1), e)
        {'cut': cuts, 'mute': mutes, 'freeze': freezes}[e['kind']].append(item)
        if e['kind'] == 'freeze':
            e['freeze'] = 'right'
    keep = union(keep, [(max(a, x0), min(b, x1)) for x0, x1 in spans])
    keep2 = subtract(keep, [(ca, cb) for ca, cb, _ in cuts], fr)
    sec_plans.append(dict(k=k, label=label, f=f, a=a, b=b, fr=fr, thr=thr, keep=keep2, n_pause=len(pauses),
                          cuts=cuts, mutes=mutes, freezes=freezes))

# ---------- output timeline ----------
t_out, rows = 0.0, []
for sp in sec_plans:
    sp['t0'] = t_out
    sp['map'] = []
    words = segs[sp['k']][5]
    for ka, kb in sp['keep']:
        sp['map'].append((ka, kb, t_out))
        txt = ' '.join(w[2] for w in words if ka - 0.05 <= w[0] < kb)
        rows.append([len(rows), f'{t_out:.3f}', f'{t_out + kb - ka:.3f}', f'{ka:.3f}', f'{kb:.3f}', sp['f'], sp['label'], txt[:300]])
        t_out += kb - ka
    sp['t1'] = t_out
TOTAL = t_out


def out_time(f, t):
    best = None
    for sp in sec_plans:
        if sp['f'] != f:
            continue
        for ka, kb, o in sp['map']:
            if ka - 1e-6 <= t <= kb + 1e-6:
                return o + t - ka
            if kb <= t and (best is None or kb > best[0]):
                best = (kb, o + kb - ka)
    return best[1] if best else None


V1C = list(csv.DictReader(open(os.path.join(NORA, 'series', 'Nora_Full_Session_clips.csv'))))


def v1_time(f, t):
    best = None
    for r in V1C:
        if r['source'] != f:
            continue
        a, b = float(r['src_start']), float(r['src_end'])
        d = 0 if a <= t <= b else min(abs(t - a), abs(t - b))
        o = float(r['out_start']) + min(max(t, a), b) - a
        if best is None or d < best[0]:
            best = (d, o)
    return best[1] if best else None


def pk(f, a, b):
    s = X[f][max(0, int(a * 8000)):int(b * 8000)]
    return 20 * math.log10(float(np.abs(s).max()) + 1e-9) if len(s) else -99


# ---------- edit times, ids, audit ----------
EDITS.sort(key=lambda e: (out_time(e.get('file') or e['at'][0], e['at'][1] if e['kind'] == 'subtitle' else (e['a'] if e.get('a') is not None else e['b'])) or 0))
print(f'total {hm(TOTAL)}')
for sp in sec_plans:
    print(f"{hm(sp['t0']):>7}-{hm(sp['t1']):>7}  {sp['label']}: {len(sp['keep'])} pieces, {len(sp['cuts'])} edit cuts, {len(sp['freezes'])} freezes")
audit = []
for i, e in enumerate(EDITS):
    e['id'] = i + 1
    f = e.get('file') or e['at'][0]
    if e['kind'] == 'subtitle':
        e['v2'] = round(out_time(f, e['at'][1]), 2)
        e['v1'] = round(v1_time(f, e['at'][1]), 2)
        continue
    a = e['a'] if e['a'] is not None else e['b']
    e['v2'] = round(out_time(f, a) or 0, 2)
    e['v1'] = round(v1_time(f, a) or 0, 2)
    if e.get('changed'):
        e['flags'] = [f"changed in v3 (v2 #{e['v2_id']}: {e['v2_verdict']}" + (f" — “{e['v2_comment']}”)" if e['v2_comment'] else ')')]
    if e['kind'] == 'join':
        ca, cb = e['cut']
        kept = (ca - e['L'] if ca else e['R'] - e['L']) + (e['R'] - cb if cb else 0)
        e['pause_kept'] = round(kept, 2)
        print(f"  #{e['id']:>2} join {hm(e['v2']):>7} {f[:14]:14} L {e['L']:.3f} R {e['R']:.3f} cut {ca}–{cb} silence {kept:.2f}s"
              f" (quiet next to L/R {e['quiet']}) freeze {e['freeze']}  {e['desc'][:70]}")
    elif e['kind'] == 'cut':
        thr = -45.0 if f.startswith('nuance') else G['floor_thr'](X[f], max(0, a - 20), a + 20)
        edges = []
        if e['a'] is not None:
            edges.append(pk(f, e['a'] - 0.01, e['a'] + 0.005))
        if e['b'] is not None:
            edges.append(pk(f, e['b'] - 0.005, e['b'] + 0.01))
        e['edge_db'] = [round(x, 1) for x in edges]
        e['edge_thr'] = round(thr, 1)
        if any(x > thr + 12 for x in edges) and not e.get('changed'):
            audit.append(e)
print(f'{len(audit)} approved v2 cuts with an edge inside speech (unchanged from v2)')

# ---------- picture jumps at every join between kept pieces ----------
def grab(f, t):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{max(0, t):.3f}', '-i', os.path.join(NORA, f), '-frames:v', '1',
                          '-vf', 'scale=64:36,format=gray', '-f', 'rawvideo', '-'], capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).astype(np.float32) if len(raw) == 64 * 36 else None


joins = []      # (out time, file_before, src_time_before_last_frame, file_after, src_time_after)
prev = None
for sp in sec_plans:
    for ka, kb, o in sp['map']:
        if prev is not None:
            joins.append((o, prev[0], prev[1], sp['f'], ka))
        prev = (sp['f'], kb - sp['fr'])
with cf.ThreadPoolExecutor(8) as ex:
    fb = list(ex.map(lambda j: grab(j[1], j[2]), joins))
    fa = list(ex.map(lambda j: grab(j[3], j[4]), joins))
scores = [float(np.abs(x - y).mean()) if x is not None and y is not None else 0.0 for x, y in zip(fb, fa)]
dissolves = [(j, s) for j, s in zip(joins, scores) if s > JUMP]
print(f'picture jumps: {len(joins)} joins; score median {np.median(scores):.1f}, p90 {np.percentile(scores, 90):.1f}, '
      f'max {max(scores):.1f}; {len(dissolves)} above {JUMP} get a {DISSOLVE}s dissolve')
for (o, f0, t0, f1, t1), s in sorted(dissolves, key=lambda x: -x[1])[:15]:
    print(f'   {hm(o):>7} score {s:5.1f}  {f0[:14]} {t0:.2f} -> {f1[:14]} {t1:.2f}')

# ---------- outputs that don't need the render ----------
base = OUT.rsplit('.', 1)[0]
with open(base + '_clips.csv', 'w', newline='') as fh:
    w = csv.writer(fh)
    w.writerow(['clip', 'out_start', 'out_end', 'src_start', 'src_end', 'source', 'section', 'text'])
    w.writerows(rows)
json.dump(EDITS, open(base + '.edits.json', 'w'), indent=1, ensure_ascii=False)
json.dump([dict(t=round(j[0], 3), score=round(s, 1)) for j, s in dissolves], open(base + '.dissolves.json', 'w'))
print('wrote', base + '_clips.csv', base + '.edits.json')
if DRY:
    sys.exit(0)

# ---------- audio, pass 1: pieces, OBS gain + hiss expander, mutes ----------
def load48(f, a, b):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{a:.3f}', '-to', f'{b:.3f}', '-i', f, '-vn', '-ac', '2', '-ar', str(SR),
                          '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


SITE_LEVEL = -21.3


def speech_level(x):
    m = x.mean(1)
    n = len(m) // 2400
    r = 20 * np.log10(np.sqrt((m[:n * 2400].reshape(n, 2400) ** 2).mean(1)) + 1e-9)
    fl = np.percentile(r, 20)
    sp = r[r > fl + 15]
    return float(np.percentile(sp, 75)) if len(sp) > 20 else None, float(fl)


def expander(x, floor_db, depth_db=10.0):
    m = np.abs(x).max(1)
    hop = 480
    n = len(m) // hop + 1
    pad = np.zeros(n * hop)
    pad[:len(m)] = m
    pk_db = 20 * np.log10(pad.reshape(n, hop).max(1) + 1e-9)
    open_ = (pk_db > floor_db + 9).astype(float)
    held = np.minimum(1, np.convolve(open_, np.ones(15), mode='full')[:n] + np.convolve(open_[::-1], np.ones(3), mode='full')[:n][::-1])
    g_db = np.convolve(-depth_db * (1 - held), np.ones(8) / 8, mode='same')
    return x * np.repeat(10 ** (g_db / 20), hop)[:len(x), None]


chunks = []
for sp in sec_plans:
    f = sp['f']
    s0, s1 = sp['keep'][0][0], sp['keep'][-1][1]
    x = load48(f, s0, s1)
    if not f.startswith('nuance'):
        lev, fl = speech_level(x)
        if lev is not None:
            x = expander(x, fl) * 10 ** (max(0.0, min(20.0, SITE_LEVEL - lev)) / 20)
    for ka, kb, o in sp['map']:
        n = int(round((o + kb - ka) * SR)) - int(round(o * SR))
        i0 = int(round((ka - s0) * SR))
        piece = x[i0:i0 + n].copy()
        if len(piece) < n:
            piece = np.vstack([piece, np.zeros((n - len(piece), 2), np.float32)])
        t = ka + np.arange(n) / SR
        env = np.ones(n, np.float32)
        for ma, mb, _ in sp['mutes']:
            if mb <= ka or ma >= kb:
                continue
            r = MUTE_RAMP
            down = np.clip((t - ma) / r, 0, 1)            # 1 -> 0 over [ma, ma + r]
            up = np.clip((mb - t) / r, 0, 1)              # 0 -> 1 over [mb - r, mb]
            m = np.where(t < ma, 1.0, np.where(t > mb, 1.0, 1 - np.minimum(down, up)))
            env *= m.astype(np.float32)
        piece *= env[:, None]
        fl_ = min(int(FADE * SR), n // 3)
        if fl_ > 1:
            ramp = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fl_))).astype(np.float32)
            piece[:fl_] *= ramp[:, None]
            piece[-fl_:] *= ramp[::-1, None]
        chunks.append(piece)
    del x
audio = np.vstack(chunks)
del chunks
print(f'audio {len(audio) / SR:.2f} s, video plan {TOTAL:.2f} s')

# ---------- audio, pass 2: same speech level for every speaker turn ----------
wl = []      # (out_start, out_end, speaker)
for sp in sec_plans:
    for s, e, w, spk in RW.words_for(sp['f']):
        if e - s < 0.08 or any(ma <= s and e <= mb for ma, mb, _ in sp['mutes']):
            continue
        for ka, kb, o in sp['map']:
            if ka - 0.02 <= s and e <= kb + 0.02:
                wl.append((o + s - ka, o + e - ka, spk or 'JOHN'))
                break
wl.sort()
mono = audio.mean(1)


def rms_db(a, b):
    s = mono[int(a * SR):int(b * SR)]
    return 20 * np.log10(np.sqrt((s.astype(np.float64) ** 2).mean()) + 1e-9) if len(s) else -99


turns = []
for s, e, spk in wl:
    lv = rms_db(s, e)
    if lv < -55:
        continue
    if turns and turns[-1]['sp'] == spk and s - turns[-1]['e'] < 1.5:
        turns[-1]['e'] = e
        turns[-1]['lv'].append(lv)
    else:
        turns.append(dict(sp=spk, s=s, e=e, lv=[lv]))
anchors_t, anchors_g = [0.0], []
for tn in turns:
    tn['level'] = float(np.median(tn['lv']))
    tn['gain'] = float(np.clip(TARGET - tn['level'], -6.0, 9.0)) if len(tn['lv']) >= 2 else None
turns = [tn for tn in turns if tn['gain'] is not None]
pts_t, pts_g = [], []
for tn in turns:
    pts_t += [tn['s'] - 0.05, tn['e'] + 0.05]
    pts_g += [tn['gain'], tn['gain']]
order = np.argsort(pts_t, kind='stable')
pts_t, pts_g = np.array(pts_t)[order], np.array(pts_g)[order]
hop = 480
tg = (np.arange(len(audio) // hop + 1) + 0.5) * hop / SR
g_db = np.interp(tg, pts_t, pts_g)
g_db = np.convolve(g_db, np.ones(10) / 10, mode='same')          # 100 ms smoothing
before = {spk: np.median([tn['level'] for tn in turns if tn['sp'] == spk]) for spk in ('JOHN', 'NORA')}
print('speech level before leveling (median of turns):', {k: round(float(v), 1) for k, v in before.items()},
      f'-> every turn to {TARGET} dB; gains used {np.percentile(g_db, 5):+.1f} to {np.percentile(g_db, 95):+.1f} dB (5-95%)')
g = np.repeat(10 ** (g_db / 20), hop)[:len(audio)].astype(np.float32)
audio *= g[:, None]
del g, mono

# ---------- audio, pass 3: look-ahead peak limiter ----------
blk = 48                                    # 1 ms blocks
m = np.abs(audio).max(1)
nb = len(m) // blk + 1
pad = np.zeros(nb * blk, np.float32)
pad[:len(m)] = m
bp = pad.reshape(nb, blk).max(1)
need = np.minimum(1.0, CEILING / np.maximum(bp, 1e-9))
la = 5                                       # 5 ms look-ahead: the gain is down before the peak arrives
need_la = need.copy()
for s in range(1, la + 1):
    need_la[:-s] = np.minimum(need_la[:-s], need[s:])
rel = 1 - math.exp(-1 / 80.0)                # ~80 ms release
gl = np.empty(nb, np.float32)
cur = 1.0
for i in range(nb):
    v = need_la[i]
    cur = v if v < cur else cur + (1 - cur) * rel
    if cur > v:
        cur = v
    gl[i] = cur
n_lim = int((gl < 0.999).sum())
gs = np.interp(np.arange(len(audio)), np.arange(nb) * blk + blk / 2, gl).astype(np.float32)
audio *= gs[:, None]
np.clip(audio, -CEILING, CEILING, out=audio)
print(f'limiter active in {n_lim / 1000:.1f} s of {len(audio) / SR:.0f} s; final peak {20 * math.log10(float(np.abs(audio).max())):.1f} dBFS')

wav_path = base + '.audio.wav'
wf = wave.open(wav_path, 'wb')
wf.setnchannels(2)
wf.setsampwidth(2)
wf.setframerate(SR)
for i in range(0, len(audio), SR * 60):
    wf.writeframes((audio[i:i + SR * 60] * 32767).astype('<i2').tobytes())
wf.close()
del audio
if os.environ.get('AUDIO_ONLY') == '1':
    print('wrote', wav_path, '(audio only)')
    sys.exit(0)

# ---------- video ----------
inputs, filt, labels, extra = [], [], [], []
FONT = '/System/Library/Fonts/Supplemental/Arial Bold.ttf'
SCALE = "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1"
for sp in sec_plans:
    k, f = sp['k'], sp['f']
    s0, s1 = sp['keep'][0][0], sp['keep'][-1][1]
    inputs += ['-ss', f'{s0:.3f}', '-to', f'{s1:.3f}', '-i', f]
for sp in sec_plans:
    k, f = sp['k'], sp['f']
    s0 = sp['keep'][0][0]
    expr = '+'.join(f'between(t,{ka - s0:.4f},{kb - s0 - 0.0005:.4f})' for ka, kb in sp['keep'])
    chain = f"[{k}:v]select='{expr}',setpts=N/FRAME_RATE/TB"
    cur = f'sel{k}'
    filt.append(f'{chain}[{cur}]')
    for n_f, (fa, fb, e) in enumerate(sp['freezes']):
        png = f'{base}.freeze{e["id"]}.png'
        crop = ',crop=iw/2:ih:iw/2:0' if e.get('freeze') == 'right' else ''
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{fa:.3f}', '-i', f, '-frames:v', '1', '-vf', 'null' + crop, png], check=True)
        oa, ob = out_time(f, fa) - sp['t0'], out_time(f, fb) - sp['t0']
        extra.append((png, ob - oa + 0.2))
        idx = len(segs) + len(extra) - 1
        x = 'W/2' if crop else '0'
        filt.append(f"[{idx}:v]setpts=PTS+{oa:.4f}/TB[fz{k}_{n_f}];[{cur}][fz{k}_{n_f}]overlay=x={x}:y=0:eof_action=pass:enable='between(t,{oa:.3f},{ob:.3f})'[o{k}_{n_f}]")
        cur = f'o{k}_{n_f}'
    filt.append(f"[{cur}]fps=30,{SCALE},format=yuv420p,trim=duration={sp['t1'] - sp['t0']:.4f}[v{k}]")
    labels.append(f'[v{k}]')
filt.append(''.join(labels) + f'concat=n={len(segs)}:v=1:a=0[vc]')
last = 'vc'
for n_d, ((o, f0, t0, f1, t1), s) in enumerate(dissolves):
    png = f'{base}.dis{n_d}.png'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t0:.3f}', '-i', f0, '-frames:v', '1', '-vf', SCALE, png], check=True)
    extra.append((png, DISSOLVE + 0.1))
    idx = len(segs) + len(extra) - 1
    filt.append(f"[{idx}:v]format=rgba,fade=t=out:st=0:d={DISSOLVE}:alpha=1,setpts=PTS+{o:.4f}/TB[d{n_d}];"
                f"[{last}][d{n_d}]overlay=eof_action=pass:enable='between(t,{o:.3f},{o + DISSOLVE:.3f})'[x{n_d}]")
    last = f'x{n_d}'
for n_s, e in enumerate([e for e in EDITS if e['kind'] == 'subtitle']):
    tf = f'{base}.sub{e["id"]}.txt'
    open(tf, 'w').write(e['text'])
    a, b = e['v2'], e['v2'] + e['dur']
    filt.append(f"[{last}]drawtext=fontfile='{FONT}':textfile='{tf}':fontsize=38:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=16:"
                f"x=(w-text_w)/2:y=h-text_h-34:enable='between(t,{a:.2f},{b:.2f})'[s{n_s}]")
    last = f's{n_s}'
script = OUT + '.filter.txt'
open(script, 'w').write(';\n'.join(filt))
loops = []
for p, dur in extra:
    loops += ['-loop', '1', '-framerate', '30', '-t', f'{dur:.3f}', '-i', p]
cmd = ['ffmpeg', '-v', 'error', '-y'] + inputs + loops + ['-i', wav_path, '-filter_complex_script', script,
       '-map', f'[{last}]', '-map', f'{len(segs) + len(extra)}:a',
       '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', OUT]
subprocess.run(cmd, check=True)
print('wrote', OUT)

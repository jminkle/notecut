#!/usr/bin/python3
"""Turn John's review notes on Nora_Full_Session.mp4 into an edit list for make_full_v2.py.

    /usr/bin/python3 edit/plan_edits.py          (run in the Nora folder)
    -> edit/edits_v2.json  and a readable check list on stdout

Every edit is stored in SOURCE time (file + seconds), so it survives re-rendering.
Kinds:
  cut       remove [a, b) of a source file (a/b sit in the quiet between words, on the frame grid)
  mute      silence [a, b) of a source file (picture stays)
  freeze    hold John's half of the site picture still over [a, b)
  subtitle  burn in text over [a, b)

How each note becomes cuts:
  * quoted text with [] (or a [bracketed passage]) is lined up with the transcript (difflib); the
    transcript words the quote leaves out are removed;
  * "cut <quote>" removes exactly the quoted words;
  * a filler/sniff/tsk that the transcript doesn't contain is removed by collapsing the gap it sits in
    to a natural pause, cutting only where the audio is quiet.
Cut points: the left one goes a short 'tail' after the last kept word stops sounding, the right one a short
'lead' before the next kept word starts; both found from 10 ms audio peaks against the recording's own floor.
"""
import csv, difflib, json, math, os, re, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NORA = os.path.dirname(HERE)
V1 = os.path.join(NORA, 'series', 'Nora_Full_Session')
OUT = os.path.join(HERE, 'edits_v2.json')

W = json.load(open(V1 + '.words.json'))
C = list(csv.DictReader(open(V1 + '_clips.csv')))
NOTES = list(csv.DictReader(open(V1 + '_notes.csv')))
FPS = {}


def clip_at(t):
    for r in C:
        if float(r['out_start']) <= t < float(r['out_end']):
            return r
    return C[-1]


def to_src(t):
    r = clip_at(t)
    return r['source'], float(r['src_start']) + t - float(r['out_start'])


for i, w in enumerate(W):
    w['i'] = i
    r = clip_at(w['s'])
    w['f'] = r['source']
    w['ss'] = float(r['src_start']) + w['s'] - float(r['out_start'])
    w['se'] = w['ss'] + (w['e'] - w['s'])
    w['sp'] = w['sp'] or 'JOHN'

# ---------- audio ----------
AUD = {}


def audio(f):
    if f not in AUD:
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', os.path.join(NORA, f), '-vn', '-ac', '1', '-ar', '8000', '-f', 's16le', '-'],
                             capture_output=True, check=True).stdout
        AUD[f] = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
        j = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'stream=r_frame_rate',
                                       '-of', 'json', os.path.join(NORA, f)], capture_output=True, text=True).stdout)
        n, d = map(int, j['streams'][0]['r_frame_rate'].split('/'))
        FPS[f] = n / d
    return AUD[f]


def peaks(f, a, b):
    x = audio(f)
    s = x[max(0, int(a * 8000)):int(b * 8000)]
    n = len(s) // 80
    return 20 * np.log10(np.abs(s[:n * 80].reshape(n, 80)).max(1) + 1e-9)


def thr(f, t):
    if f.startswith('nuance'):
        return -45.0                       # site recordings are noise-gated (floor -68 dB)
    p = peaks(f, max(0, t - 20), t + 20)  # OBS: own floor + 8 dB, as in make_full.py
    return float(np.percentile(p, 20)) + 8.0


def quiet_runs(f, a, b, minlen=0.03):
    p = peaks(f, a, b)
    th = thr(f, (a + b) / 2)
    q = p < th
    runs, i = [], 0
    while i < len(q):
        if q[i]:
            j = i
            while j < len(q) and q[j]:
                j += 1
            if (j - i) * 0.01 >= minlen:
                runs.append((a + i * 0.01, a + j * 0.01))
            i = j
        else:
            i += 1
    return runs


def valley(f, a, b):
    p = peaks(f, a, b)
    return a + (int(np.argmin(p)) + 0.5) * 0.01


def snap(f, t, lo, hi):
    """Nearest frame boundary to t that stays inside [lo, hi] if possible."""
    audio(f)
    fr = 1 / FPS[f]
    for k in sorted(range(math.floor(t / fr) - 2, math.ceil(t / fr) + 3), key=lambda k: abs(k * fr - t)):
        if lo - 1e-6 <= k * fr <= hi + 1e-6:
            return round(k * fr, 4)
    return round(round(t / fr) * fr, 4)


def pause_for(word):
    """(tail, lead) of pause to keep around a join, from the punctuation of the last kept word."""
    w = word['w'] if word else '.'
    if w.endswith(('.', '?', '!', '...')):
        return 0.30, 0.18
    if w.endswith((',', ';', ':')):
        return 0.14, 0.10
    return 0.07, 0.06


def best_point(f, center, half=0.22, side='left', tail=0.1, lead=0.08, lo_lim=None, hi_lim=None):
    """Cut point near `center` (a word boundary from the aligner, which can be 0.1-0.15 s off).
    Prefers a real gap (quiet run >= 60 ms); otherwise the softest moment, 2 dB penalty per 0.1 s from center.
    Returns (time, in_gap)."""
    lo, hi = center - half, center + half
    if lo_lim is not None:
        lo = max(lo, lo_lim)
    if hi_lim is not None:
        hi = min(hi, hi_lim)
    if hi - lo < 0.04:
        lo, hi = center - 0.02, center + 0.02
    runs = [r for r in quiet_runs(f, lo, hi) if r[1] - r[0] >= 0.06]
    if runs:
        s, e = min(runs, key=lambda r: abs((r[0] + r[1]) / 2 - center) - 0.5 * (r[1] - r[0]))
        if side == 'left':
            t = s + min(tail, (e - s) * 0.5)
            return snap(f, t, s + 0.015, e), True
        t = e - min(lead, (e - s) * 0.5)
        return snap(f, t, s, e - 0.015), True
    p = peaks(f, lo, hi)
    # 30 ms window max, so a single quiet 10 ms frame inside a word doesn't win
    pm = np.array([p[max(0, i - 1):i + 2].max() for i in range(len(p))])
    ts = lo + (np.arange(len(p)) + 0.5) * 0.01
    score = pm + 20 * np.abs(ts - center)
    t = float(ts[int(np.argmin(score))])
    return snap(f, t, t - 0.02, t + 0.02), False


def boundary(prev, nxt, rem_first=None, rem_last=None, tail=None, lead=None, note=''):
    """Cut [a, b) in source time between kept word prev and kept word nxt (same file).
    Left point: tail after prev stops sounding. Right point: lead before nxt starts sounding."""
    f = (prev or nxt)['f']
    t0, l0 = pause_for(prev)
    tail = t0 if tail is None else tail
    lead = l0 if lead is None else lead
    flags = []
    a = b = None
    if prev:
        if rem_first:      # between the last kept word and the first removed word
            c = (prev['se'] + rem_first['ss']) / 2
            a, gap = best_point(f, c, side='left', tail=tail, lo_lim=prev['ss'] + 0.05)
        else:              # gap collapse: the first quiet stretch after prev
            lo = prev['se'] - 0.12
            hi = (nxt['ss'] if nxt else prev['se'] + 0.6)
            runs = [r for r in quiet_runs(f, lo, hi) if r[1] - r[0] >= 0.06]
            if runs:
                s, e = runs[0]
                a, gap = snap(f, s + min(tail, (e - s) * 0.9), s + 0.02, e), True
            else:
                a, gap = best_point(f, prev['se'], side='left', tail=tail)
        if not gap:
            flags.append('no pause before the cut (words run together): cut at the softest moment')
    if nxt:
        if rem_last:
            c = (rem_last['se'] + nxt['ss']) / 2
            b, gap = best_point(f, c, side='right', lead=lead, hi_lim=nxt['se'] - 0.05)
        else:
            lo = (prev['se'] if prev else nxt['ss'] - 0.6)
            hi = nxt['ss'] + 0.12
            runs = [r for r in quiet_runs(f, lo, hi) if r[1] - r[0] >= 0.06]
            if runs:
                s, e = runs[-1]
                b, gap = snap(f, e - min(lead, (e - s) * 0.9), s, e - 0.02), True
            else:
                b, gap = best_point(f, nxt['ss'], side='right', lead=lead)
        if not gap:
            flags.append('no pause after the cut (words run together): cut at the softest moment')
    return f, a, b, flags


# ---------- edits ----------
EDITS = []


def ctx_text(i0, i1, removed):
    out = []
    for w in W[max(0, i0 - 12):i1 + 13]:
        out.append(('[[' + w['w'] + ']]') if w['i'] in removed else w['w'])
    return ' '.join(out).replace(']] [[', ' ')


def add_cut_words(note_ids, idxs, desc, kind='words', tail=None, lead=None, extra_flags=()):
    """Remove transcript words idxs (a consecutive run); keep a natural pause."""
    idxs = sorted(idxs)
    prev = W[idxs[0] - 1] if idxs[0] > 0 else None
    nxt = W[idxs[-1] + 1] if idxs[-1] + 1 < len(W) else None
    if prev and prev['f'] != W[idxs[0]]['f']:
        prev = None
    if nxt and nxt['f'] != W[idxs[-1]]['f']:
        nxt = None
    f, a, b, flags = boundary(prev, nxt, W[idxs[0]], W[idxs[-1]], tail, lead)
    if a is None or b is None or b <= a:
        print('  !! could not place cut for', desc)
        return
    # other speaker talking inside the cut but not removed?
    rem = set(idxs)
    sp = W[idxs[0]]['sp']
    for w in W:   # someone else talking inside the cut whose words are kept
        if w['f'] == f and w['i'] not in rem and w['sp'] != sp and a < (w['ss'] + w['se']) / 2 < b:
            flags.append(f"{w['sp']}'s word '{w['w']}' is inside the cut")
    EDITS.append(dict(kind='cut', notes=note_ids, file=f, a=a, b=b, desc=desc,
                      before=ctx_text(idxs[0], idxs[-1], rem), flags=list(flags) + list(extra_flags)))


def add_gap(note_ids, prev_i, desc, tail=None, lead=None):
    """Collapse the gap after word prev_i (a filler / sniff / tsk the transcript doesn't have) to a natural pause."""
    prev, nxt = W[prev_i], W[prev_i + 1]
    f, a, b, flags = boundary(prev, nxt, None, None, tail, lead)
    if b - a < 0.05:
        print('  !! gap too small for', desc)
        return
    EDITS.append(dict(kind='cut', notes=note_ids, file=f, a=a, b=b, desc=desc,
                      before=ctx_text(prev_i, prev_i + 1, set()).replace(f" {nxt['w']} ", f" ‹gap› {nxt['w']} ", 1), flags=flags))


def norm(t):
    return re.sub(r"[^a-z0-9']", '', t.lower().replace('’', "'"))


def find_seq(words, t, before=60, after=10, prefer='last_before'):
    """Index of the transcript run matching `words` (list of str) nearest to time t."""
    toks = [norm(x) for x in words if norm(x)]
    best = None
    for i, w in enumerate(W):
        if not (t - before <= w['s'] <= t + after):
            continue
        if [norm(W[i + k]['w']) for k in range(len(toks)) if i + k < len(W)] == toks:
            d = (t - w['s']) if w['s'] <= t else 1000 + w['s'] - t
            if best is None or d < best[0]:
                best = (d, i)
    if best is None:
        raise SystemExit(f'not found near {t}: {" ".join(words)}')
    return list(range(best[1], best[1] + len(toks)))


def runs_of(idxs):
    idxs = sorted(idxs)
    out = []
    for i in idxs:
        if out and i == out[-1][-1] + 1:
            out[-1].append(i)
        else:
            out.append([i])
    return out


def diff_note(n, text, before=90, after=12, allow_gap=False, only=None):
    """Line up quoted text (with [] = removed) against the transcript; return the transcript indices to remove."""
    t = float(NOTES[n]['seconds'])
    txt = text.replace('][', ' [] ')
    txt = re.sub(r'\[([^\]]+)\]', ' ', txt, flags=re.S)
    toks = [norm(x) for x in txt.split() if norm(x) and x not in ('NORA', 'JOHN')]
    idx = [w['i'] for w in W if t - before <= w['s'] <= t + after]
    A = [norm(W[i]['w']) for i in idx]
    sm = difflib.SequenceMatcher(None, A, toks, autojunk=False)
    blocks = [b for b in sm.get_matching_blocks() if b.size]
    # keep the main chain: drop single-word edge matches far from their neighbour (stray 'a', 'the', partial words)
    while len(blocks) > 1 and not allow_gap and blocks[0].size == 1 and (blocks[1].a - blocks[0].a) > (blocks[1].b - blocks[0].b) + 3:
        blocks.pop(0)
    while len(blocks) > 1 and not allow_gap and blocks[-1].size == 1 and (blocks[-1].a - blocks[-2].a - blocks[-2].size) > (blocks[-1].b - blocks[-2].b - blocks[-2].size) + 3:
        blocks.pop()
    lo, hi = blocks[0].a, blocks[-1].a + blocks[-1].size
    keep = set()
    for b in blocks:
        keep.update(range(b.a, b.a + b.size))
    # a partial word typed in the note (e.g. 'And s' for 'And so') keeps that transcript word
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'replace' and lo <= i1 < hi and toks[j1] and A[i1].startswith(toks[j1]):
            keep.add(i1)
    removed = [idx[k] for k in range(lo, hi) if k not in keep]
    if only:
        removed = [i for i in removed if norm(W[i]['w']) in only]
    return removed


def note_quote(n):
    s = NOTES[n]['note']
    if 'should be' in s:
        s = s.split('should be', 1)[1]
    m = re.search(r'"(.*?)("|$)', s, re.S) if s.count('"') >= 1 else None
    q = m.group(1) if m and len(m.group(1)) > 8 else s
    return q.strip()


def cut_text_note(n, text=None, desc=None, **kw):
    text = text or note_quote(n)
    rem = diff_note(n, text, **kw)
    for run in runs_of(rem):
        words = ' '.join(W[i]['w'] for i in run)
        add_cut_words([n], run, desc or f'remove “{words}”')


def cut_quote_note(n, words, before=40, after=8, desc=None, **kw):
    idx = find_seq(words.split(), float(NOTES[n]['seconds']), before, after)
    add_cut_words([n], idx, desc or f'remove “{words}”', **kw)


def w_at(text, t, before=30, after=10):
    return find_seq(text.split(), t, before, after)[0]


def section_end_cut(note_ids, prev_i, desc):
    """Cut from just after word prev_i to the end of its OBS section (the join to the site recording follows)."""
    prev = W[prev_i]
    f, a, _, flags = boundary(prev, None, W[prev_i + 1], None)
    EDITS.append(dict(kind='cut', notes=note_ids, file=f, a=a, b=None, desc=desc,
                      before=ctx_text(prev_i, prev_i + 8, set(range(prev_i + 1, prev_i + 30))), flags=flags))


def by_out(note_ids, t0, t1, desc, kind='cut', text=None):
    """An edit given in v1 output time, split per source file."""
    f0, a = to_src(t0)
    f1, b = to_src(t1)
    words = ' '.join(w['w'] for w in W if t0 <= w['s'] < t1)
    base = dict(kind=kind, notes=note_ids, desc=desc, before=words[:400], flags=[])
    if text:
        base['text'] = text
    if f0 == f1:
        EDITS.append(dict(base, file=f0, a=round(a, 4), b=round(b, 4)))
    else:
        EDITS.append(dict(base, file=f0, a=round(a, 4), b=None))
        EDITS.append(dict(base, file=f1, a=None, b=round(b, 4)))


# ===== the notes, in video order =====
N = {i: n['note'] for i, n in enumerate(NOTES)}

# --- OBS intro (whisperX has no fillers here, so sniffs / ums / tsks are found as sounds inside gaps) ---
i_all = w_at('All right, people.', 2, 5, 5)
EDITS.append(dict(kind='cut', notes=[0], file=W[i_all]['f'], a=0.0,
                  b=boundary(None, W[i_all], None, None, lead=0.15)[2],
                  desc='start right before “All right” (removes the sniff at the start)', before=ctx_text(i_all, i_all, set()), flags=[]))
add_gap([1], w_at('now.', 9) , 'remove the tsk before “And they\'re”')
add_gap([2], w_at('I feel like', 13.2, 5, 3), 'remove the um between “I” and “feel like”', tail=0.10, lead=0.10)
add_gap([3, 8], w_at('is. Obviously,', 19.9, 5, 3), 'remove the sniff and the um before “Obviously…” (kept: “Obviously there\'s a lot … about it”)')
# notes 4 + 5: the um after "about it." and everything up to "I just saw"
i_it = w_at('about it. So...', 23, 5, 5) + 1
i_I = w_at('I just saw', 41.4, 5, 5)
add_cut_words([4, 5], list(range(i_it + 1, i_I)), 'remove the um and “So… So, you know, it\'s pretty fascinating. So anyway,” — up to “I just saw”')
cut_quote_note(6, 'I mean,', before=6, after=1)
add_gap([7], w_at('appreciate that. But', 60.4, 3, 3) + 1, 'remove the um and the tsk before “But AI is not a person”')
i_int = w_at('interesting. I hope', 70.2, 3, 3)
i_bec = w_at('because I think I know', 73.6, 3, 3)
add_cut_words([9], list(range(i_int + 1, i_bec)), 'remove the um and “I hope it will be” — “…interesting, because I think I know something about AI”', tail=0.22, lead=0.10)
section_end_cut([10, 11, 12], w_at('going here.', 84.0, 3, 3) + 1,
                'cut from “Hopefully she can see me…” through “…I\'m in a pretty quiet space.”, straight to Nora\'s “Hey.”')

# --- conversation 1 ---
i_q = w_at('started it?', 160, 10, 3) + 1
i_th = w_at('there was one actually', 164, 10, 3)
add_cut_words([13], list(range(i_q + 1, i_th)), 'cut “Well, I would say so. Um,” — from the end of her question to “there was one actually”')
EDITS.append(dict(kind='subtitle', notes=[14, 15], at=list(to_src(208.3)), dur=4.3, text='Yes, her answer shocked me!',
                  desc='subtitle “Yes, her answer shocked me!”', flags=[]))
EDITS.append(dict(kind='subtitle', notes=[14, 16], at=list(to_src(212.6)), dur=5.5,
                  text='But, after thinking about it for a day, regarding plants, she is kind of right!',
                  desc='subtitle “But, after thinking about it for a day, regarding plants, she is kind of right!”', flags=[]))
cut_text_note(25, before=40, after=8)
cut_quote_note(17, "So let's, here we go.", before=15, after=8, desc='cut “So let\'s, here we go.” — between “…touches on that.” and “What\'s the next question?”')
# note 18: tighten the gaps inside "The next one is... Why do you think people are afraid of you?"
i_is = w_at('one is... Why', 520, 5, 3) + 1
add_gap([18], i_is, 'tighten “The next one is… [pause] Why do you think…” (the bit before “Why”)', tail=0.30, lead=0.15)
i_pp = w_at('people are afraid', 522.7, 3, 3)
if W[i_pp + 1]['s'] - W[i_pp]['e'] > 0.4:
    add_gap([18], i_pp, 'tighten the hesitation in “…think people [ ] are afraid of you?”', tail=0.08, lead=0.06)
cut_quote_note(19, "I mean, I work with it. I've been working with AI now for We'll say about a year and within the last maybe two months, or three months, maybe. I mean, it's just like, like this weekend, like the weekends are me doing projects on my computer, using AI tools. And these projects,", before=40, after=40)
cut_quote_note(20, 'right', before=4, after=1, desc='cut “right” — “I\'m always trying to do things for people”')
cut_quote_note(21, 'you know, and I', before=6, after=1)
i_bc = w_at('threatening. Because I think', 653, 5, 3) + 1
add_cut_words([22], [i_bc], 'cut “um Because” — “And it feels threatening. I think that people…”')
cut_text_note(23, before=20, after=20)
cut_quote_note(24, 'Oh, I have to get off? Is that we only have so much time?', before=6, after=3)
i_so = w_at('So if you want to keep going', 888, 5, 5)
i_one = w_at('start another one', 891, 5, 5) + 2
EDITS.append(dict(kind='freeze', notes=[26], file=W[i_so]['f'], a=round(W[i_so]['ss'] - 0.1, 3), b=round(W[i_one]['se'] + 0.1, 3),
                  desc='freeze John\'s picture during “So if you want to keep going … start another one”', flags=[]))

# --- OBS between 1 and 2: note 27 cuts the whole sign-up (and the email on screen) ---
i_try = w_at('try that.', 912, 5, 5) + 1
i_had = w_at('So I had a guest conversation', 979.3, 5, 5)
add_cut_words([27], list(range(i_try + 1, i_had)), 'cut from “…I\'m going to try that.” to “So I had a guest conversation” (removes the sign-up and the email on screen)')

# --- conversation 2 ---
cut_text_note(28, before=30, after=30)
cut_text_note(29, before=20, after=12)
for run in runs_of(diff_note(30, note_quote(30), before=25, after=30, only={'um', 'uh'})):
    add_cut_words([30], run, 'cut “um”')
cut_text_note(31, before=40, after=5)
cut_text_note(32, before=20, after=10)
cut_text_note(33, before=10, after=30)
cut_text_note(34, before=20, after=5)
cut_text_note(35, before=20, after=12)
cut_text_note(36, before=20, after=20)
add_gap([36], w_at('question is... Okay,', 1277, 5, 5) + 1, 'tighten the pause after “So I guess my question is…”', tail=0.35, lead=0.25)
cut_text_note(37, before=25, after=10)
cut_text_note(39, before=25, after=5)    # 39 corrects 38
cut_text_note(40, before=20, after=12)
cut_text_note(41, text=N[41], before=30, after=12, allow_gap=True)
cut_text_note(42, before=10, after=10)

# --- the cut between conversation 2 and 3, then silence until Nora's "Hey" ---
by_out([43], 1862.3, 1978.8, 'cut 31:02.3 – 32:58.8 (end of conversation 2 OBS footage and the coughing before conversation 3)')
i_hey = w_at('Hey, back again.', 1983, 5, 5)
by_out([44], 1978.8, W[i_hey]['s'] - 0.05, 'silence until Nora says “Hey…”', kind='mute')

# --- conversation 3 ---
i_s1 = w_at("What you said is, oh,", 2103, 5, 5) + 2          # first "What you said"
i_was = w_at('what you said was something', 2123, 5, 5) + 3     # the "was" of the second one
add_cut_words([45], list(range(i_s1 + 1, i_was)), 'cut from the first “What you said” to “was” (the hunt for the notes)', tail=0.12, lead=0.08)
cut_quote_note(45, 'something something to the effect of', before=15, after=5)
cut_text_note(46, before=90, after=10)
cut_text_note(47, before=110, after=5)
cut_text_note(48, before=12, after=10)
cut_text_note(49, before=15, after=10)
cut_text_note(50, before=12, after=10)
i_and = w_at('rolling. And I wanted to', 2365, 10, 5) + 1
i_rw = w_at('I really wanna get to know you', 2378, 10, 8)
add_cut_words([51], list(range(i_and + 1, i_rw)), 'cut “I wanted to, we only have 15 minutes again, right? … So there is, so” — “And I really wanna get to know you”')
cut_text_note(52, before=20, after=15)
cut_text_note(53, before=8, after=6)

# --- closing thoughts (whisper.cpp words, no punctuation) ---
cut_text_note(54, text=N[54], before=150, after=100)

# merge overlapping/duplicate cuts (two notes can name the same words)
EDITS.sort(key=lambda e: (e.get('file') or e.get('at', [''])[0], e.get('a') if e.get('a') is not None else -1))
merged = []
for e in EDITS:
    m = merged[-1] if merged else None
    if (m and e['kind'] == 'cut' and m['kind'] == 'cut' and m['file'] == e['file'] and e['a'] is not None
            and m['b'] is not None and e['a'] <= m['b'] + 0.02):
        m['b'] = max(m['b'], e['b']) if e['b'] is not None else None
        m['notes'] = sorted(set(m['notes'] + e['notes']))
        m['desc'] += ' + ' + e['desc']
        m['flags'] += e['flags']
        continue
    merged.append(e)
EDITS = merged


def v1_time(f, t):
    best = None
    for r in C:
        if r['source'] != f:
            continue
        a, b = float(r['src_start']), float(r['src_end'])
        d = 0 if a <= t <= b else min(abs(t - a), abs(t - b))
        o = float(r['out_start']) + min(max(t, a), b) - a
        if best is None or d < best[0]:
            best = (d, o)
    return best[1] if best else None


for e in EDITS:
    f = e.get('file') or e['at'][0]
    t = e.get('a') if e.get('a') is not None else (e['at'][1] if 'at' in e else (e['b'] - 0.01))
    e['v1'] = round(v1_time(f, t) or 0, 2)
EDITS.sort(key=lambda e: e['v1'])
for k, e in enumerate(EDITS):
    e['id'] = k + 1
    e['note_text'] = [NOTES[n]['note'] for n in e['notes']]
    e['note_time'] = [NOTES[n]['time'] for n in e['notes']]

json.dump(EDITS, open(OUT, 'w'), indent=1, ensure_ascii=False)
hm = lambda s: f'{int(s // 60)}:{s % 60:04.1f}'
for e in EDITS:
    span = '' if e['kind'] == 'subtitle' else f" {e['file'][:12]} {e['a']}–{e['b']}" + (f" ({e['b'] - e['a']:.2f}s)" if e['a'] is not None and e['b'] is not None else '')
    print(f"#{e['id']:>2} v1 {hm(e['v1']):>7} {e['kind']:8} notes {e['notes']}{span}\n     {e['desc']}")
    if e.get('before'):
        print('     ' + e['before'][:500])
    for fl in e['flags']:
        print('     !! ' + fl)
print(f'{len(EDITS)} edits -> {OUT}')

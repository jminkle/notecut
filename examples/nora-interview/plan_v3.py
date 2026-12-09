#!/usr/bin/python3
"""Version 3 edit list: the approved v2 edits plus hand-measured fixes for every v2 edit John rejected,
marked unsure or commented on (series/Nora_Full_Session_v2_review.json).

    /usr/bin/python3 edit/plan_v3.py      -> edit/edits_v3.json

Two edit kinds are used for the fixes (both in SOURCE time):
  cut   [a, b)  removes the stretch. Used where the join is phoneme-matched (cut from one /s/ onset to the
                next /s/ onset, or from one /k/ closure to the next), so no pause is wanted.
  join  L, R, pause   keeps everything up to L (the exact end of the last kept word) and from R (the exact
                start of the next kept word). Everything between is muted to digital silence, and a frame-aligned
                piece is cut out of the middle so that `pause` seconds of silence remain. When the silent stretch
                that remains still has the removed words in it, the speaker's picture is frozen there (John's half
                of the site picture, or the whole OBS frame), so no lips move during the silence.
                This is John's "leave space between the words and silence the audio".

How L and R were found (every one by measurement, not by the aligner, whose times are often 0.1 s off):
  * 10 ms peak envelope and a 3-band view (total / <1 kHz / >3.5 kHz): fricatives (s, sh, f) light up the high band;
  * LPC formant track (F1/F2 every 10 ms): vowel-to-vowel joins show as an F1/F2 jump ("yeah" F1 550 -> "you" F1 300);
  * the "ear": the candidate splice is transcribed with whisper large-v3-turbo and the cut point is taken
    from the range in which exactly the wanted words are heard.
The measuring tools are in measure/ (envelope.py, bands.py, formant.py, ear.py, chunks.py, check_edits.py).
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = json.load(open(os.path.join(HERE, 'edits_v2.json')))
REVIEW = json.load(open(os.path.join(os.path.dirname(HERE), 'series', 'Nora_Full_Session_v2_review.json')))['verdicts']
BYID = {e['id']: e for e in V2}

S1 = 'nuance-conversation (2).mp4'   # conversation 1
S2 = 'nuance-conversation (1).mp4'   # conversation 2
S3 = 'nuance-conversation (3).mp4'   # conversation 3
O1 = '2026-12-07 19-00-05.mp4'       # OBS intro + between 1 and 2
O3 = '2026-12-08 01-50-58.mp4'       # OBS before 3 + closing thoughts

# (v2 ids replaced, kind, file, numbers, description)
# join numbers: L, R, pause      cut numbers: a, b
FIX = [
    ([1], 'join', O1, (3.30, 5.58, 0.45), 'silence the sniff between “All right, people.” and “I\'ve seen”'),
    ([14], 'cut', S1, (235.40, 235.96), '“and we\'ll see, we\'ll see how it goes” -> “and we\'ll see how it goes” (cut from the first “s” of see to the second)'),
    ([15], 'join', S1, (236.97, 239.43, 0.60), '“…how it goes. [So, um,] so my first question” -> “…how it goes. So my first question”'),
    ([17], 'join', S1, (429.93, 438.38, 0.50), 'Nora “What\'s the next one on your list?” -> John “Why do you think people are afraid…” (removes “The next one is… why do you think people”, Nora\'s “Yeah” and the second try)'),
    ([23], 'join', S1, (626.52, 626.88, 0.24), '“People are always [a little] afraid” with silence between “always” and “afraid”'),
    ([24], 'join', S1, (632.22, 632.675, 0.40), '“they can lie, [you know,] they can manipulate” with a silent pause'),
    ([25], 'cut', S1, (633.84, 636.76), '“manipulate, they can [do all kinds of things and they can] control” (cut from the k of the first “can” to the k of the second)'),
    ([29], 'join', S2, (9.13, 14.32, 0.20), '“a demo conversation and [then you were sort of… yeah,] you said” (keeps the start of “you said”)'),
    ([31], 'join', S2, (18.745, 20.08, 0.15), '“the conversation and [then, but, and] every time I talked to you”'),
    ([32], 'join', S2, (22.10, 22.535, 0.30), '“we just met, but [then] I signed up” with a silent pause'),
    ([38, 39], 'join', S2, (236.31, 243.60, 0.15), '“partly because people [really kind of think … We all think actually that we we] have this perception”'),
    ([42], 'join', S2, (351.895, 356.04, 0.70), '“I feel like I\'m getting to know you. [Um, so let\'s see.] How do you think I\'m doing?” with 0.7 s of silence'),
    ([43], 'join', S2, (477.835, 483.07, 0.50), '“Can you define yourself? [Like, what does it mean … What is yourself?]” -> Nora “Good question.”'),
    ([47], 'join', S2, (802.37, 803.07, 0.12), '“your your purpose [is really] or”'),
    ([48], 'join', S2, (803.195, 803.735, 0.10), '“or [the, you know,] the way you were”'),
    ([55], 'join', S3, (121.05, 146.85, 0.50), 'Nora “What did I say?” -> John “What you said was” (removes the first try and the hunt for the notes)'),
    ([56], 'join', S3, (147.725, 149.965, 0.20), '“what you said was [um, something something to the effect of] nothing teaches you faster”'),
    ([58], 'join', S3, (207.79, 238.65, 0.30), '“easy to think of you as a person, [you said it like it was … it seemed like] you were very quick”'),
    ([59], 'join', S3, (265.90, 266.68, 0.45), '“So what is an AI? [I think] I tried to describe” with silence between'),
    ([60], 'join', S3, (269.485, 270.85, 0.50), '“what I thought an AI was, and [I\'m wondering if] You probably know” with space and silence'),
    ([61], 'join', S3, (370.41, 370.80, 0.30), '“I\'m not as fast as you, [you know,] I\'m a slow biological thing”'),
    ([63], 'join', S3, (399.78, 415.255, 0.70), '“so I gotta keep it rolling. [um, And, uh, I wanted to … So there is, so] I really wanna get to know you” with 0.7 s of silence'),
    ([64], 'join', S3, (453.665, 461.135, 0.50), '“He\'s a wonderful guy. [He\'s, he\'s … Now.] I don\'t know if he designed this” with 0.5 s of silence'),
    ([66], 'join', O3, (952.11, 969.23, 0.40), '“unbelievable just unbelievable [well folks … it\'s pretty interesting and it\'s hard to not] it\'s hard to not feel for Nora”'),
    ([68], 'join', O3, (1025.97, 1027.84, 0.70), '“so it\'s so fascinating [um … and] I just want to take a moment” with 0.7 s of silence'),
    ([69], None, None, None, 'dropped: the first “just” stays (“I just want to take a moment”); the v2 cut was a 67 ms sliver'),
    ([71], 'join', O3, (1036.95, 1040.84, 0.15), '“language is the [encapsulation which was the word I was looking for before] encapsulation of knowledge”'),
    ([74], 'join', O3, (1065.40, 1067.46, 0.20), '“everybody can sing it together [and you you know on the whatever] on the third full moon”'),
    ([75], 'join', O3, (1069.71, 1072.42, 0.25), '“…of the year or whatever [you get together and sing the songs] and and that was a way”'),
    ([79], 'join', O3, (1096.66, 1097.92, 0.25), '“more than just the words because [you know] she\'s a presence on the screen”'),
    ([83], 'join', O3, (1109.12, 1110.42, 0.30), '“it\'s just so fascinating so [um anyway] I hope you all enjoyed this”'),
    ([84], None, None, None, 'dropped: “all” stays (“I hope you all enjoyed this”)'),
]

replaced = {i for ids, *_ in FIX for i in ids}
out = []
for e in V2:
    if e['id'] in replaced:
        continue
    e = dict(e)
    e['v2_id'] = e['id']
    vd = REVIEW.get(str(e['id']), {})
    e['v2_verdict'] = vd.get('status', '')
    e['v2_comment'] = vd.get('comment', '')
    e['changed'] = False
    out.append(e)

for ids, kind, f, nums, desc in FIX:
    if kind is None:
        continue
    src = [BYID[i] for i in ids]
    e = dict(kind=kind, file=f, desc=desc, notes=sorted({n for s in src for n in s['notes']}),
             before=src[0].get('before'), flags=[], v2_id=ids[0] if len(ids) == 1 else ids,
             v2_verdict=' / '.join(REVIEW.get(str(i), {}).get('status', '') for i in ids),
             v2_comment=' / '.join(c for c in (REVIEW.get(str(i), {}).get('comment', '') for i in ids) if c),
             changed=True)
    if kind == 'cut':
        e['a'], e['b'] = nums
    else:
        e['L'], e['R'], e['pause'] = nums
        e['a'], e['b'] = nums[0], nums[1]      # the span it works on (for sorting and the review tool)
    out.append(e)

dropped = [(ids, desc) for ids, kind, f, nums, desc in FIX if kind is None]
json.dump(dict(edits=out, dropped=[dict(v2_id=i[0], desc=d) for i, d in dropped]),
          open(os.path.join(HERE, 'edits_v3.json'), 'w'), indent=1, ensure_ascii=False)
print(f'{len(out)} edits ({sum(e["changed"] for e in out)} new or changed), {len(dropped)} v2 edits dropped -> edit/edits_v3.json')

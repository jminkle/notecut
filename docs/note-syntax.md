# Writing edit notes

You write notes while the video plays in `review/video_feedback.py`. Each note is saved with the moment you
paused. You can type plain English, and a few conventions make a note exact. Every example below is a real note
from editing the Nora interview, typos and all. The planner copes with typos, and so does a person reading it.

Copy the words from the transcript box beside the video (click a word to jump there), then mark what should change.

## Removing words

### `[]` marks where words come out

Quote the passage as it should sound and put `[]` wherever words are left out. The planner lines your quote up
against the transcript, and every transcript word your quote skips is cut.

> `edit "Cool. So we had a demo conversation and [] you said, [] you wouldn't remember the conversation [] and every time I talked to you, it'd be like, we just met, but [] I signed up for the free account"`

> `Okay. So what is an AI? [] I tried to describe what I thought an AI was, and [] You probably know a lot better`

Speaker names pasted along with the transcript lines (`NORA`, `JOHN`) are ignored. So are partial words at either
end. They just anchor the quote:

> `ng. And s [] I'm not as fast as you [] I'm a slow biological thing.`

> `maybe try "nipulate, they can [] control "`

### "should be": the before and the after

> `" People are always a little afraid of things that are more intelligent than them because they..." should be " People are [] afraid of things that are more intelligent than them because they can lie, [] they can manipulate, [] and they can control you, essentially."`

### A bracketed passage is cut

Paste the transcript and put brackets around what goes:

> `It's, you know, [I think that the more you can say, oh, I realize now that I'm just like totally going off the camera half the time. I'm sorry. ... So you'll have to be the judge of that.]`

`][` is read as `[]`, which is handy when your fingers type the brackets the wrong way round:

> `I ][ want to ][ take a moment to go back to this idea`

### `cut "…"` removes exactly those words

> `cut "right"` · `cut " you know, and I"` · `cut "um Because"` · `cut " Oh, I have to get off? Is that we only have so much time?"`

### Ranges

By time, from the note page's clock:

> `cut from 0:31:02.3 to 0:32:58.8`

By words. Several notes can build one range:

> `probably can cut from here to...` → `to just after "...connecting"` → `actuall cut up to and including "...quiet space"`

> `cut from the end of her question up to just before "there was one actually"`

> `cut between "So, and I have a question coming up later that touches on that." and "What's the next question? Oh, do you know who I am?"`

### Sounds the transcript doesn't have

Sniffs, tsks and ums often aren't in the transcript. Name them and say where they are. They're found as sounds
inside the gap and removed by shrinking the gap to a natural pause:

> `cut the tsck before "and they're"` · `cut the snif and the um` · `cut um a tsck`

### Keeping something

> `keep "obviously there's alot...about it"`

## Silence and pauses

Sometimes a tight cut sounds wrong, or there isn't enough quiet to cut cleanly. Then ask for space and silence
instead. This became the most useful construct of all:

> `"People are always [drop the audio between these words] afraid of things that are m`

> ` so it's so fascinating [.7 secons of silence between these two words]  I just want to just take a moment t`

> `"We have limited time here, so I gotta keep it rolling. [if possible create a .7 second pause here] I really wanna get to know you."`

> `i can hear He's after guy - can you create a .5 second pause with silence there`

> `can you do better ? some edits work better if you can leave space between the words in this case "and" and "you" and then silence the audio`

What happens (a **join** edit): everything between the exact end of the last kept word and the exact start of
the next one is muted to digital zero. A frame-aligned piece is then cut from the middle, so that the pause you
asked for remains (0.25 s if you don't say). The silence comes from real pauses next to the words where there
are some. If what's left of the silence still holds the removed words, the speaker's picture is frozen over it
so no lips move without sound.

Silence over a longer stretch, picture running:

> `keep the sound at zero till Nora says "hay..."`

## Picture

> `freeze my video frame during "So if you..start another one"`

On a split-screen recording this freezes only your half: it's a still of the right half laid over the running
picture.

Big jumps in the picture at a cut get a short dissolve automatically: the last frame before the cut fades over
the next shot in 0.2 s, and timing and lip sync stay the same. You can still ask for one by name ("crossfade
here", "fade to black here").

## Subtitles

Two or three notes, at the moments the text should appear and change:

> `put in a subtitle to say yes that answer shocked me, but after thinking about it for a`
> `this is where the subtitle goes, just put "yes her answer shocked me!"`
> `about here change the subtitle to "But, after thinking about it for a day, regarding plants, she is kind of right!`

## Notes about notes

> `xorrection to last note: "want people to know about yourself? Can you define yourself? [] What is yourself?"`

> `ignore this note`

General instructions can go in a note anywhere. They apply to the whole video:

> `Also Normalize the audio for the obs files so it is closer to the volumne of the nora files`

> `as you make all the edits above, i realize some may be difficult to do. It is important there is a natural flow so you might need to get creative with freeze frames and audio blending. please do your best.`

## Review comments (on the next version)

In `review/review_edits.py` every edit gets Approve / Reject / Not sure and an optional comment. Comments use
the same conventions, and they can refer to the edits next to them:

> `sounds like "and we'll we'll see how it goes", edit so it sounds like "and we'll see how it goes"`

> `try "onversation and [] every time I talked to you, i"`

> `i think the previous edit gets this` · `this is covered by the previous edit`

> `delete the you know from "is really or the you know the way you were"`

A rejection with no comment means "this join doesn't sound right". The fix is to measure the boundaries again,
or to use a silent pause instead of a tight cut.

# Guide: General

How to edit for this profile. The local planner, the local model (instruction box, titles, hooks) and any coordinator
agent working in this folder follow it closely: the more exact the rules, the better the first cut.
Write your own rules as plain lines under each heading. The lines between the "learned" markers are rewritten by
`pipeline.py learn` after every approval and hand edit; everything else is yours and is never touched.

Format for every short: a 4:3 picture (1440x1080) centred on a 9:16 canvas (1080x1920), black bars above and below.
Two approvals: the cut (picture + voice), then the finish (captions, titles, transitions, sfx, music).

## Pacing

- Keep the speaker's complete sentences; cut only in real pauses, never inside a word (0.1 s before, 0.2 s after speech).
- Jump-cut pauses longer than 0.6 s; alternate gentle punch-ins (1.00 -> 1.08) across jump cuts so they feel deliberate.
- Uneven holds: cutaways 2-5 s, the longest on the most interesting shot. Never pad to fill time.
- Photos sit together in one slideshow near the end, never between clips; 3-4 s each with slow alternating pushes.
- No near-duplicate shots or photos. A shot the user removed never comes back.
- Silent clips where people look like they are talking are left out.

## Captions

- Word-by-word captions on speech only, 3 words per chunk at most, centred in the bottom black bar.
- White words, the spoken word in the accent colour with a small pop. Styles: pop (default), bounce, slide, karaoke, plain.
- Fix recurring mishears with style/caption_fixes.json (heard -> meant).

## Titles and on-screen text

- Titles sit in the top black bar; nothing covers the picture except an end card.
- Words on screen come only from the user or the transcript; never invent text.
- The on-screen hook in the first seconds is at most 6 words.

## Moments

- From a long video, keep every good moment (rated 50+ of 100), at most 7, never overlapping.
- A moment is 15-55 s of whole sentences; 25-45 s is the sweet spot.
- Rating: hook 25, payoff 20, energy 20 (against the speaker's own average), emotion 15, standalone 10, pace 10;
  swearing -5 and flagged. A moment that needs earlier context ("like I said") loses its standalone points.

## Bleeps

- In the finish, mute only the swear word itself and play a 1 kHz beep over it; the caption keeps the first letter (f***).
- The cut stage plays the raw words so the user hears what was said.

## Sound effects

- Few and soft. A hit or whoosh on a cut peaks exactly on the cut; cuts snap to the music's beat (talk never moves).
- Client work uses only client-safe sounds (free, no attribution, no subscription).

## Music

- One fixed volume (0.3), ducked to 0.1 under speech by the plan, never by a sidechain; voice 12-15 dB over it.
- Skip a quiet intro with a start offset; the music fades out over the last 2 s.
- No-attribution, royalty-free tracks only.

## YouTube text

- Title: curiosity-driven and conversational, from a real line or moment, max 90 characters.
- Description: a one-line hook, what happens (only facts from the video), a comment question ending in 👇, the link
  line, the sign-off, then the hashtags.

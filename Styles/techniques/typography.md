# Typography and on-screen text

From the local model's TEXT answers (it quotes words well; sizes and fonts are approximate).

## Short hook cards (motion design)
- 2-5 words per card, clean sans-serif, bold for the hook: "Upload file", "Save everything, share anything.",
  "When did you last", "Read more", "make it count!", "Start your", "tell the truth, bae", "Where should we start?".
- Centered, on a plain background or inside a UI card / speech bubble.
- Refs: saas 2-6.

## Build-on text
- Words appear in pieces ("Going fo..." then the rest), slide or punch in, the last word gets a zoom punch.
- Refs: saas-4 0.0-1.2 s, saas-3 3.87 s ("here's a simple matchcut").
- Remotion: per-letter or per-word `spring` with 2-3 frame stagger.

## Brand end card
- Logo or handle alone, large, centered, on a solid colour: "STRAVA" (red), "henryexists" (purple), "Read more".
- Refs: saas-4 9.87 s, saas-6 14.73 s, saas-5 14.37 s.

## No text
- Push & Spin (car ref), color grading and dark-fan-edit carry no added text (only text in the footage: dashboards, number plates).

## Our fonts
- Default profile fonts: captions Archivo Condensed Black Italic, place names Permanent Marker (both free for client work).
- SaaS: pick an OFL sans from `Assets\fonts` (Inter-like) per client brand; avoid the personal-use Space Age font.

## Kinetic type presets (Kenyset, After Effects)
42 text-animation presets in `Assets/library/presets/after-effects/kenyset/` (README lists each one's expression). Typical recipe: a per-character delay (`textIndex * delay`) driving a damped spring `amp*cos(2*pi*freq*t)/exp(decay*t)`, the overshoot letter pop seen in the saas references. In Remotion: per-letter `spring()` or the same formula on each character with `delay * index` frames.

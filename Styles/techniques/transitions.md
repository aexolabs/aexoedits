# Transitions

Each entry: what it is, the measured numbers, how to rebuild it, where it shows up (ref, time). Times are in the ref's own clock.

## Hard cut on the hit
- Cut lands on a music hit; the hit peaks **0-3 frames after the cut** (picture leads the sound).
- Measured: car edit 14/14 cuts (+0.01 to +0.10 s), color grading 12/13 (+0.06 to +0.11 s).
- Rebuild: plan cuts on the beat grid; render's beat snap already moves b-roll/photo cuts onto beats.
- Refs: push-spin-edit (all), color-grading (all).

## 2-beat cut grid
- Every shot exactly 2 beats (0.92 s at 129 BPM); openers or heroes 4 beats.
- Refs: push-spin-edit, color-grading.

## Strobe cuts (3-frame montage)
- 10-16 shots of 3 frames (0.10 s) in a row, near-identical compositions, no sound per cut.
- Refs: dark-fan-edit 0.0-1.6 s, 6.6-7.0 s.
- Rebuild: segments of `dur: 0.1`; pick shots with the same framing so it reads as one image flickering.

## Flash / white frame
- 1-3 frames brightening to 0.6-0.99, at the scene change, usually with a hit.
- Refs: saas-3 2.70, 3.87, 5.41, 29.06 s; saas-4 1.10, 9.87, 15.90 s; saas-5 4.57, 4.70, 8.13 s; saas-6 0.30, 4.47, 5.07, 7.33 s; saas-2 13.47 s.
- Rebuild: ffmpeg `fade=t=in:st=<cut>:d=0.07:color=white` on the incoming shot (or overlay a white solid for 2 frames);
  Remotion: white `AbsoluteFill` with opacity 1 to 0 over 3 frames.

## Dip to black (1-2 frames)
- Brightness drops to 0.04-0.12 for 1-2 frames between shots.
- Refs: saas-6 (8 times: 0.20, 2.73, 4.40, 8.20, 12.57 s), dark-fan-edit 6.30 s, push-spin-edit 14.77 s (into the last shot).
- Rebuild: `fade=t=out:d=0.05:color=black` + `fade=t=in:d=0.03`.

## Zoom-out whip
- Scale falls 100-140 %/s for 4-6 frames with motion blur, cutting into the next shot mid-move.
- Refs: dark-fan-edit 12.13-12.43 s (B&W outro).
- Rebuild: zoompan 1.4 to 1.0 over 5 frames on the outgoing shot + `tmix=frames=3`; next shot starts at 1.1 easing to 1.0.

## Zoom pull reveal
- A big pull (-10 to -32 % per frame) from a small shape into the scene.
- Refs: saas-2 0.30 s (yellow shape to the UI), saas-4 0.47 s.
- Rebuild (Remotion): scale 6 to 1 with `Easing.bezier(0.16,1,0.3,1)` over 8 frames + motion blur.

## Match-cut zoom (UI to UI)
- The second UI continues the first: same direction of travel, the second starts scaled up, mirrored speed curves, a flash at the join.
- Refs: saas-3 (the tutorial itself; recipe in saas-motion-graphics\style.md).

## Glitch cut
- 2 frames of pixelation / RGB split / sliced offsets, then the next shot.
- Refs: dark-fan-edit 10.10-10.33 s.
- Rebuild: `rgbashift=rh=10:bh=-10,noise=alls=30:allf=t` for 2 frames; optionally a horizontal slice offset with `crop`+`overlay`.

## Colour switch as the transition
- No movement; the cut swaps full colour for a red-only grade (or back).
- Refs: color-grading every cut.
- Rebuild: `colorhold` on every other shot.

## Light leak / blur burst at a change
- 2-12 frames where sharpness drops below a third of the shot, often with warm light.
- Refs: saas-4 0.03 s, 15.93 s; saas-6 0.03 s; saas-2 0.03 s.
- Rebuild: `gblur=sigma=20` ramping in and out + a warm gradient blended in screen mode.

# Camera motion and speed

All numbers are measured from the picture (block phase correlation on every frame): % of frame width per second for moves,
% scale per second (or per frame) for zooms.

## Living push (never a locked frame)
- Push & Spin (car ref): 6-77 %/s, typically ~20 %/s (1.00 to 1.18 across a 0.9 s shot). SaaS: 2-7 %/s on every UI shot.
- Rebuild: zoompan scale over the segment (`zoom: [1.0, 1.18]` in our edit.json); Remotion `scale` interpolated across the scene.
- Refs: push-spin-edit (all shots), saas 1-6.

## Slow spin
- Rotation 3-8 deg/s (car edit), 5-15 deg/s (dark-fan-edit), with the push.
- Rebuild: over-scale 1.15x, `rotate=a='t*0.09'`, crop back. Not yet in render (needs a `rot` segment option).
- Refs: push-spin-edit shots 2, 9-13; dark-fan-edit 6.6-10.3 s.

## Zoom shake / bounce on a hit
- Scale jumps in and out 1.5-3 % per frame (car, dark-fan-edit) or 2-13 % (SaaS overshoot) for 2-10 frames.
- Rebuild: keyframes 1.00, 1.03, 0.98, 1.02, 1.00 over 5 frames (ffmpeg zoompan expression / AE); Remotion `spring` on scale.
- Refs: push-spin-edit 1.30, 4.20, 4.50 s; dark-fan-edit 5.13, 6.43, 7.10, 12.17, 13.00 s; saas-1 2.47, 5.83, 8.40, 10.70 s; saas-2 1.20, 3.10 s.

## Punch-in
- One frame of +1.3 to +9 % scale (or 2-11 frames of +1.2-6 %), on a hit or a key word.
- Refs: push-spin-edit 0.53, 3.63 s; saas-6 5.17, 10.63, 14.53 s; saas-4 8.03 s.

## Shake (handheld feel)
- High-frequency position jitter 0.6-1.4 % of frame width.
- Refs: dark-fan-edit most of 4.8-14.4 s (0.6-1.1 %); saas-4 shot 1 (1.41 %); saas-6 shot 6 (1.27 %).
- Rebuild: `crop` with `x/y` = small sine sums (two frequencies) on an over-scaled frame.

## Speed ramp inside a shot
- Motion speed changes x4.5-19 within one shot (slow then fast, or fast then settle).
- Push & Spin (car ref) (real footage): x4.5-15.5 at 1.20, 6.57, 8.90, 12.97 s, each on a hit.
- SaaS (animation): x6-19 everywhere = ease-out animation (fast arrive, slow settle).
- Rebuild (footage): `setpts` segments 0.5x then 2-3x, `minterpolate=fps=60` on the slow part. Animation: expo-out easing.

## Hold / freeze
- 8-39 frames with no change, to let text read.
- Refs: saas-2 13.53-14.30 s, saas-3 (10 holds), saas-5 14.37 s (30 frames), saas-4 6.87 s.

# VFX / image effects

Mostly named by the local model (it sees these better than the numbers), so treat them as likely, not measured.

## Highlight glow
- Soft glow on headlights, taillights, logos, active UI elements and cursors.
- Refs: push-spin-edit shots 6, 7, 10, 12, 14; saas-2 (cursor), saas-1 8.10 s.
- Rebuild: split, `gblur=sigma=12` on a brightness-keyed copy, blend `screen` at 40-60 %.

## Vignette
- Edges darkened, on most car and dark-fan-edit shots.
- Rebuild: `vignette=PI/4.5` (car), `PI/4` (dark-fan-edit, stronger).

## Motion blur bursts
- Sharpness falls below a third for 2-12 frames on fast moves.
- Refs: every SaaS ref (5-11 bursts each), dark-fan-edit 9.5 s, 12.9-13.8 s.
- Rebuild: Remotion motion blur on the moving layer; ffmpeg `tmix=frames=3` over the fast frames.

## Glitch / pixelation
- Refs: dark-fan-edit 10.10-10.33 s.
- Rebuild: `rgbashift`, `noise=allf=t`, sliced offsets, 2 frames.

## Light leak / lens flare / bloom
- Refs: dark-fan-edit 9.40 s (flare), 9.90 s (bloom); saas-4 0.03, 15.93 s; saas-6 0.03 s; saas-5 12.90 s.
- Rebuild: warm gradient overlay in `screen`/`add` with a fast opacity ramp; client-safe overlays from `Assets\library\vfx\overlays` (check licence).

## Grain
- Refs: dark-fan-edit (film grain).
- Rebuild: `noise=alls=7:allf=t`.

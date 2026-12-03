# Colour and grade

Numbers per shot: brightness (luma 0-1), saturation (0-1), warm/cool (mean red minus blue), black and white levels,
and the top colours by share of the coloured pixels.

## Named grades (ask for them by name)
| name | what | from |
|---|---|---|
| **Red Pop** | everything grey but red, alternated with full colour every 2 beats | color-grading |
| **<Colour> Pop** | the same with another key colour (brand orange, beer amber, teal) | color-grading |
| **Dark Studio Two-Tone** | crushed blacks, low whites, cool exteriors against warm interiors, glow on lights | push-spin-edit |
| **Cold Teal** | dark, blue/cyan dominant, saturation ~0.35, grain + vignette | dark-fan-edit |
| **Mono Outro** | the last section in black and white | dark-fan-edit |
| **One-Accent UI** | near-black or near-white background with a single accent colour | saas-motion-graphics |
New grades get a name here when a reference teaches one (there are many LUT families: teal-orange, bleach bypass,
film emulation, cross-process...; add them as references arrive).

## Selective colour (red pop)
- Everything grey except red: overall saturation 0.06-0.19 while red is 71-98 % of the remaining colour.
- Alternated with full-colour shots every 2 beats.
- Refs: color-grading shots 2, 5, 7, 9, 11, 13.
- Rebuild: `colorhold=color=0xC81E1E:similarity=0.28:blend=0.08`.

## Dark studio, two temperatures
- Brightness 0.10-0.32, blacks ~0.01, whites ~0.60. Cool silver/blue/purple exteriors cut against warm orange/red interiors.
- Refs: push-spin-edit.
- Rebuild: curves (crush blacks, lower whites), saturation x0.8, keep reds.

## Cold teal
- Brightness 0.17-0.31, blue+cyan 70-98 % of colour, saturation 0.27-0.51, then B&W outro.
- Refs: dark-fan-edit.
- Rebuild: `colorbalance=bs=0.12:ms=0.05:rh=-0.05`, `eq=saturation=0.85`; outro `hue=s=0`.

## UI palettes: one accent
- Dark UI: background 0.01-0.2 brightness, one accent (blue 96-98 %, or purple).
- Light UI: white/lavender/pale pink 0.85-0.97, black/grey text, one accent (red, orange, blue).
- Refs: saas 1-6.

## Brewery travel shorts (for contrast)
- No grading (user's decision). If ever asked: an orange pop (#F07A1A, beer amber) with `colorhold` is the closest fit.

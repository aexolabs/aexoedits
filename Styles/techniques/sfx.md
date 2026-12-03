# Sound design

How the study classifies a sound hit: rise = time from 12 dB (or 70 % of the local range) below the peak up to the peak;
decay = back down again; bands = low < 200 Hz, mid 200-2000, high > 2000; "on beat" = on the 8th-note grid at the
music's tempo, phase fitted to the hits.

| kind | measured shape | what it does | refs |
|---|---|---|---|
| impact / boom | rise 12-35 ms, low band > 50 % | scene change, big punch, the drop | saas-1 (25), dark-fan-edit 10.97-11.62 s, push-spin-edit intro off-8ths |
| hit | short, broadband | motion accents, cuts | push-spin-edit (38), saas-5 (32) |
| click / pop / ui | rise < 35 ms, decay < 70-150 ms, high band | cursor clicks, toggles, pops | saas-2 (12), saas-4 (3) |
| whoosh | rise 0.15-0.8 s into the peak, mid+high | slides, swipes, pulls | saas-2 (7), saas-6 (3) |
| riser | rise 1-2.5 s | build into a reveal / end card | saas-4 17.8-19.5 s, saas-1 9.0-9.5 s, saas-6 8.7-9.4 s |
| hit with long tail | decay 0.8-1.9 s | section change, big moment | dark-fan-edit 4.85, 12.6 s; color-grading 3.23 s |

## Placement rules seen in the refs
- **On the cut**: hit peak 0-3 frames after the cut (car, color grading).
- **Music carries the cuts** in fan edits (dark-fan-edit: only 5/48 cuts have their own hit); sound effects are saved for the drop.
- **Every motion gets a sound** in motion design (saas: 70-218 hits/min); clicks exactly on the click frame (±0.1 s).
- **Riser leads into the end card**; the end card lands on an impact or the riser's peak.
- Loudness: all refs -14 ± 1 LUFS; fan edits are flat (range 3 LU), motion graphics vary (8-24 LU, quiet bed with loud hits).

## Our free (safe) matches
- whoosh: Sonniss 344 Audio "WINDDsgn Wind Rush Whoosh", Cinematic Sound Design "Woosh Sweep Slide Infographics".
- ui pops: CB Sounddesign "UIMisc Kalimba" and the Applicable Sounds pack.
- Search `Assets\library\catalog.csv` by tag (impact, riser, click) and keep `safe=True` for client work.

# AexoEdits design rules (v4, Aexo Labs brand, 2026-12-03; layout from v3 "Volt", 2026-11-19)

Taken from your references: the "Rules for UI Design" sheet, Dieter Rams' ten principles, the three phone screens
(stores/sales) and the two card boards (project dashboard, sales/market). Applied to every screen in `app/`.
Code: `app/src/styles.css` (tokens at the top), `app/src/ui.tsx` (shared pieces).

## Principles we hold (in our words, applied to this app)
1. **Useful first.** Every card answers "what is going on, what do I do next". A card that answers neither is cut.
2. **Understandable without thinking.** One focal point per screen (the greeting + the thing that needs you), plain
   labels, the same control looks and works the same everywhere (predictable).
3. **Unobtrusive.** The footage and the work are the content; the interface stays neutral and quiet around them.
4. **Honest.** Numbers are real (no decorative charts). An empty state says so plainly. Estimates say "about".
5. **Thorough to the detail.** Same radius family, same spacing steps, same arrow buttons, tabular numbers, focus rings.
6. **As little design as possible.** Cards have no borders in light mode (fill against the page is enough), one
   shadow, one accent. Advanced controls sit behind a second click (progressive disclosure).
7. **Long-lasting.** No trend effects that date fast (no heavy glass, no gradients on text, no neon glows).
8. **Inclusive.** Contrast ≥ 4.5:1 for text, status never by colour alone (dot + word), reduced motion respected,
   keyboard focus visible, touch targets ≥ 40 px on the phone.

## The system
- **60-30-10 colour (Aexo Labs brand kit v3; user, 2026-12-05: "use the dark and the white colors, green and the others
  for secondaries only").** 60 = white/starked surfaces (light) or near-black (dark). 30 = black and white: rail, dock,
  primary pills, type. Forest #1F3D2B only on the deep cards. 10 = **brass `#C2A16A`**: the one featured card per
  screen, the active nav item, progress fills on dark. Never brass text on a light surface (it fails contrast); brass is
  a fill with black ink on it. The CSS still calls it `volt`.
- **Neutrals:** black #0A0A0A #161616 #262626, greys #5E5E5B #A8A8A4 #DADAD6, starked #F7F7F7, tuatara #373634.
- **Cards:** big radius (26 px; 18 px inner pieces, pills fully round). Kinds: plain (surface), `ink` (dark slate,
  light text, brass fills), `volt` (brass, forest ink, dark round action button). At most one volt card per screen.
- **Notch:** the hero card has a cut-out corner holding round icon buttons (from the project card reference).
- **Progress:** filled part solid (black on light, brass on dark), the remainder hatched with diagonal lines, never
  an empty grey track. Used for meters, the video strip on Home and the queue.
- **Round arrow buttons** (↗) open the thing a card is about; on volt cards they are solid slate with a light arrow.
- **Numbers:** large, medium weight, tight tracking, units smaller and dimmer ("14 /14", "645 h").
- **Headline:** sentence-style greeting, second half dimmer ("Good evening, here's what's going on in your edits.").
- **Segmented filters:** pill group; the chosen one is solid slate with light text.
- **Grid:** 4 / 2 / 1 columns (desktop / tablet / phone), 14 px gaps, 16 px phone gutters with safe areas.
- **Type:** Instrument Sans (UI), Red Hat Display 680 (page titles; the wordmark is outlined), JetBrains Mono (timecodes, readouts). Scale 12.5 / 14 / 15 / 28.

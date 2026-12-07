# Getting started

This walks through one short from start to finish. Install first: [Install](install.md).

## 1. Drop footage in

Open AexoEdits and drop files on **Home** ("Drop a video or footage here"):

- **Several clips, photos or a folder** (for example everything from one place you visited): becomes one short.
- **One long video (3 minutes or more)**: AexoEdits finds up to 7 good moments and makes a short from each.
- **One short video (under 3 minutes)**: opens in the **Editor** so you can add captions, music and so on.

Everything runs on your computer. Nothing is uploaded.

## 2. Let it work

Jobs run one at a time in the **Queue**: speech-to-text, a short description of each shot by a local model, then a
first plan and a render. You can close the window: the work carries on in the background (tray icon).

## 3. Review the cut

Every short is made in two stages.

1. **Cut**: just the picture and the voice, levelled. Open the video from **Work** or **To review**, watch it and
   leave notes. Press **M** to pin the current time into a note, **D** to draw on the frame. When the cut is right,
   press **Approve cut**. The cut is locked.
2. **Finish**: captions, titles, transitions, sound effects and music are added on the locked cut. Review it the same
   way, then press **Approve final**.

Want to change something yourself? **Open in editor** gives you a timeline with layers for video, captions, titles,
overlays, sound effects and music. Saving makes the next version.

## 4. Get the final

The approved short is saved as a 1080x1920 file (9:16, ready for Shorts, Reels and TikTok) in your profile's
`shorts_edited` folder inside the work folder, with a title and description in `titles_descriptions.txt`.

## Profiles

A profile holds the style for one kind of work: fonts, colours, captions, music choices and what the app has learned
from your approved edits. You start with **General**. Add more in **Settings -> Profiles**.

## Optional

- **Assets**: **Library** has the free starter sounds and music. Import your own with a licence.
- **Premiere / After Effects**: the video page's Adobe card exports an editable timeline, captions and titles.
- **Phone**: review and approve from your phone over Tailscale (private, your devices only). See
  [the README](../README.md#setup-from-source-windows), step 6.

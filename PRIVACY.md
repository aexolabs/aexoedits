# Privacy

AexoEdits runs on your computer. It has no account, no analytics and no telemetry, and it never uploads your
footage, audio, frames, transcripts or plans.

## What leaves your computer, and only when you turn it on

| When | What is sent | To |
|---|---|---|
| Setup downloads the local AI models | A normal download request | Ollama's model library, Hugging Face (whisper) |
| You press Download in Library -> Get assets | A request for the link you pasted | That site |
| You set up phone alerts | A short generic alert ("New render ready", "A job failed") with a random topic name and links to your private Tailscale address (its machine name); never profile or video names or content | ntfy.sh (public server), then the ntfy app on your phone |
| You use the app from your phone | The app's pages and your videos, over your own private Tailscale network (HTTPS) | Your phone only; the engine accepts only your own Tailscale account |

AexoEdits only starts or stops Tailscale after you set up the phone in Settings -> Phone. Leave phone alerts off and nothing leaves the computer after setup.

## What stays on your computer

- Everything in your work folder (Settings -> Paths): profiles, footage, plans, notes, renders, finals, the asset library.
- Crash logs: `%LOCALAPPDATA%\AexoEdits\logs` on Windows (Settings -> Paths shows the folder on any system). They are never sent anywhere; attach one to a bug report only if you want to.

## AI models

All models run locally through Ollama and faster-whisper. Their licences are in [THIRD_PARTY.md](THIRD_PARTY.md);
Gemma models come with Google's Gemma Terms of Use (https://ai.google.dev/gemma/terms), shown before setup downloads one.

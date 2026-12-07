# Troubleshooting

## Windows says "Windows protected your PC"

The installer isn't code-signed (it's a free project). Click **More info -> Run anyway**, after checking the file:
[Install, step 2](install.md#2-check-the-file-recommended).

## The setup window stopped with an error

Read the last red line. It usually names what's missing:

- **winget is missing**: install **App Installer** from the Microsoft Store, then start AexoEdits again.
- **A download failed**: check your connection and start AexoEdits again. Setup skips what it already has.
- Don't run setup as administrator. It installs for your user and winget asks for permission itself.

To run setup again by hand, open PowerShell in `%LOCALAPPDATA%\Programs\AexoEdits\resources\code` (installed copy) or
the `aexoedits` folder (from source) and run `powershell -ExecutionPolicy Bypass -File setup.ps1`.

## The app stays on "Starting AexoEdits…"

The app waits for its engine. Quit from the tray icon and start it again. If it still hangs, look at
`%LOCALAPPDATA%\AexoEdits\logs\engine.log` (the last lines say why) and include them in a bug report.

## Jobs are slow

- Without an NVIDIA GPU, speech-to-text and encoding run on the CPU. Everything works, it just takes longer.
- Jobs wait while Premiere Pro or After Effects is open, so they don't fight over the GPU (switch: **Run with Adobe
  open**).
- The queue pauses if the GPU gets too hot (80 °C) and carries on at 60 °C.
- AexoEdits keeps itself under 90 % of the CPU so your computer stays usable.

## Captions or shot descriptions are missing

They come from the local models through Ollama. AexoEdits starts Ollama when it isn't running. If it still fails,
start Ollama from the Start menu and run the job again from the **Queue**.

## Out of disk space

Renders and proxies add up. **Drop** a video you don't need, then **Clear renders** (they go to the Recycle Bin).
Preview proxies are capped at 5 GB.

## The phone address doesn't open

Tailscale must be signed in with the same account on the PC and the phone, and AexoEdits must be running (the phone
address turns on with the app and off when you quit). **Settings -> Phone** shows the state and **Connect phone**.

## Still stuck?

[Open a bug report](https://github.com/aexolabs/aexoedits/issues/new/choose) with your version, what you did and the
last lines of the log. Please don't attach client footage. For security problems use the private route in
[SECURITY.md](../SECURITY.md).

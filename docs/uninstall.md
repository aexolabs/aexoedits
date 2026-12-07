# Uninstall

## Windows (installed copy)

1. Quit AexoEdits from its tray icon.
2. **Settings -> Apps -> Installed apps -> AexoEdits -> Uninstall.** If the install folder (by default
   `%LOCALAPPDATA%\Programs\AexoEdits`) is still there afterwards, delete it.

## What stays on your disk

Uninstalling removes the app only. These stay, so a reinstall picks up where you left off. Delete them if you want
everything gone:

| What | Where (default) | Size |
|---|---|---|
| Your work: footage, plans, renders, finals, asset library | `Documents\AexoEdits` (Settings -> Paths shows yours) | depends |
| Settings (which work folder to use) | `%APPDATA%\AexoEdits` | tiny |
| Logs and crash dumps (never uploaded) | `%LOCALAPPDATA%\AexoEdits\logs` | small |
| Local AI models | `ollama rm gemma3:4b` and `ollama rm qwen3.5:4b` | about 6.7 GB |
| Whisper model | `%USERPROFILE%\.cache\huggingface\hub`, the `faster-whisper-large-v3-turbo` folder | about 1.6 GB |

Setup also installed some free tools with winget. Other apps may use them, so remove them only if you know you don't
need them: **Settings -> Apps -> Installed apps** -> ffmpeg, uv, Ollama (and Node.js and Tailscale if you installed
them for AexoEdits).

## From source (Windows or Mac)

Quit the app and delete the `aexoedits` folder, then remove the items in the table above. On a Mac the settings are in
`~/Library/Application Support/AexoEdits` and the work folder is `~/Documents/AexoEdits`. Remove the Homebrew tools
with `brew uninstall` if you don't need them.

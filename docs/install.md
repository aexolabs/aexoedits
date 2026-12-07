# Install

## What you need

- Windows 10 or 11, 16 GB RAM (32 GB for long videos), about 20 GB free disk space.
- An NVIDIA GPU with 6 GB is recommended. Without one everything still works on the CPU, just slower.
- An internet connection for the first start: setup downloads about 9 GB of free tools and local AI models, once.

Mac: there is no installer. Run it from source, see [Mac from source](#mac-from-source).

## 1. Download

Get `AexoEdits-Setup-<version>.exe` and `SHA256SUMS.txt` from the
[latest release](https://github.com/aexolabs/aexoedits/releases/latest).

## 2. Check the file (recommended)

The installer is not code-signed. Signing certificates cost money and this is a free personal project. The checksum
proves the file is exactly the one GitHub built. In PowerShell, in your Downloads folder:

```powershell
Get-FileHash .\AexoEdits-Setup-*.exe -Algorithm SHA256
```

The long code it prints must match the line for that file in `SHA256SUMS.txt`. If it doesn't, delete the file and
download it again.

With the GitHub CLI you can also check the build attestation, which proves the file came from this repository's
release workflow:

```powershell
gh attestation verify .\AexoEdits-Setup-<version>.exe -R aexolabs/aexoedits
```

## 3. Run it

Because the installer is unsigned, Windows SmartScreen shows **"Windows protected your PC"**. Click **More info**,
check that the file name is `AexoEdits-Setup-<version>.exe`, then click **Run anyway**. The installer installs for your
user only (no admin needed) and lets you pick the folder.

## 4. First start

The first time AexoEdits opens, a setup window installs the free tools it needs (ffmpeg, uv/Python, Ollama) and the
local models (qwen3.5:4b 3.4 GB, gemma3:4b 3.3 GB, Whisper large-v3-turbo 1.6 GB). It asks before each download and
shows the Gemma terms before that one. When it says **Done**, the app opens by itself and you can close the window.

Your work (footage, plans, renders, finals and the asset library) goes in `Documents\AexoEdits`. Change it in
**Settings -> Paths**.

Next: [Getting started](getting-started.md).

## Windows from source

For people who want the latest code or to change it. Free tools only, nothing runs as admin:

```powershell
git clone https://github.com/aexolabs/aexoedits
cd aexoedits
powershell -ExecutionPolicy Bypass -File setup.ps1
```

Then start it with the "AexoEdits" desktop shortcut or `app\node_modules\electron\dist\electron.exe app`. The
[README](../README.md#setup-from-source-windows) has the manual steps.

## Mac from source

```bash
git clone https://github.com/aexolabs/aexoedits
cd aexoedits
bash setup.sh          # Homebrew installs ffmpeg, uv, Node.js and Ollama; it asks first
cd app && npx electron .
```

On a Mac, encoding uses VideoToolbox and Whisper runs on the CPU.

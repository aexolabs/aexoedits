# Updating

AexoEdits doesn't update itself and doesn't check for updates in the background. You decide when to update. What's new
in each version is in the [changelog](../CHANGELOG.md). Watch the repository (**Watch -> Custom -> Releases** on GitHub)
to get an email when a new version comes out.

Your work folder (footage, plans, renders, finals, assets) and the downloaded models are never touched by an update.

## Installed copy

1. Quit AexoEdits from its tray icon (right-click -> Quit). If jobs are running, let them finish or choose to stop.
2. Download the new `AexoEdits-Setup-<version>.exe` from the
   [latest release](https://github.com/aexolabs/aexoedits/releases/latest) and check it like the first time
   ([Install, step 2](install.md#2-check-the-file-recommended)).
3. Run it and install into the same folder. No need to uninstall first.
4. Start AexoEdits. If the setup window opens again, let it finish. It reuses the models you already have, so it is
   much quicker than the first time.

## From source

```powershell
# Windows, in the aexoedits folder, with the app quit
git pull
powershell -ExecutionPolicy Bypass -File setup.ps1
```

```bash
# Mac
git pull
bash setup.sh
```

Setup skips what is already there. It updates the Python packages and rebuilds the app. Then start AexoEdits again.

## Going back

If a new version gives you trouble, install the previous one from the
[releases list](https://github.com/aexolabs/aexoedits/releases) (or `git checkout v<version>` and run setup), and
please [report it](https://github.com/aexolabs/aexoedits/issues/new/choose). Plans made by a newer version may not
open in an older one if the major version number changed.

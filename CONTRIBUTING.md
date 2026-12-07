# Contributing

Thanks for looking! AexoEdits is a free personal project under Aexo Labs, built and kept up by one person in spare
time, so replies can take a few days.

## Bugs and ideas

- **Bug:** [open a bug report](https://github.com/aexolabs/aexoedits/issues/new?template=bug_report.yml) with your
  version, what you did, what you expected and the last lines of `%LOCALAPPDATA%\AexoEdits\logs\engine.log`.
  Never attach footage or audio you don't own.
- **Idea:** [suggest a feature](https://github.com/aexolabs/aexoedits/issues/new?template=feature_request.yml). Say
  what you're trying to do, not only the button you'd like.
- **Security problem:** report it privately, see [SECURITY.md](SECURITY.md).

## Code

1. Open an issue first for anything bigger than a small fix, so we agree on the approach before you spend time on it.
2. Set up from source ([docs/install.md](docs/install.md#windows-from-source)).
3. Keep the change small and in the style of the code around it. No new dependencies unless there's no other way.
   Everything must stay free and local: no paid services, no telemetry, nothing uploaded.
4. Run the checks before opening a pull request:
   ```powershell
   venv\Scripts\python.exe tools\pipeline.py test
   venv\Scripts\python.exe tools\adobe.py test
   cd app; npm run build
   ```
   For engine changes also run `tools\sectest.py` against a test engine (see the README).
5. UI changes follow [notes/design.md](notes/design.md).

By contributing you agree that your work is released under the [MIT licence](LICENSE).

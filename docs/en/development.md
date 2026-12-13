# GUI Development Guide

Japanese: [../ja/development.md](../ja/development.md)

This document is for developers who build `Photo Date Restore.app` from source. Python, Tk, and PyInstaller are not needed to use the distributed `.app`; see [usage.md](usage.md) for the end-user workflow.

## Requirements

- Python 3.14 with Tk
- PyInstaller
- ExifTool (an external runtime dependency)

On macOS, installing `python-tk@3.14` through Homebrew also installs `python@3.14` and `tcl-tk` as dependencies.

```bash
brew install python-tk@3.14
brew install exiftool
```

## GUI preferences and tests

The first launch uses English. Select **日本語** under **Language / 言語** at the top right to use Japanese now and on subsequent launches. Translations live in `gui/i18n.py`. The `gui/preferences.py` module saves only the language using a temporary file in the same directory and `os.replace`. On macOS it uses `~/Library/Application Support/Photo Date Restore/preferences.json`. Elsewhere it uses `$XDG_CONFIG_HOME/photo-date-restore/preferences.json`, defaulting to `~/.config/photo-date-restore/preferences.json`.

Pass a temporary path to `PhotoDateRestoreApp(root, preference_path=...)` in tests and stub confirmation dialogs. Test both preview and apply in both save modes. Use synthetic files in temporary folders for in-place GUI tests. Sidecar archival (`--move-json`) remains CLI-only. Provide a graphical Tk session and ExifTool. The synthetic video test also uses ffmpeg.

The tests in `tests/test_gui_in_place.py` that create hidden Tk windows require a normal logged-in macOS GUI session, so run that file separately to isolate sandbox failures during Tk startup.

```bash
"$HOME/.venvs/takeout-album-exporter/gui/bin/python" -m pytest -q -p no:cacheprovider
```

## GUI environment and build

At the repository root, prepare the external GUI environment at `$HOME/.venvs/takeout-album-exporter/gui`, refresh the installed package metadata, then build.

```bash
"$HOME/.venvs/takeout-album-exporter/gui/bin/pip" install -e . --no-deps
"$HOME/.venvs/takeout-album-exporter/gui/bin/python" -c 'from importlib.metadata import version; from photo_date_restore import __version__; print(version("photo-date-restore"), __version__)'
"$HOME/.venvs/takeout-album-exporter/gui/bin/pyinstaller" --noconfirm packaging/photo-date-restore-gui.spec
```

The result is `dist/Photo Date Restore.app`. The build uses `packaging/photo-date-restore-gui.spec`.

The app's About information and bundle version (`CFBundleShortVersionString` / `CFBundleVersion`) come from installed package metadata. The CLI `--version` and report field `app_version` use the source `__version__`. After changing the version, repeat the editable install above and check that the next command prints `1.4.0 1.4.0` before building.

The launched `.app` does not bundle ExifTool; it searches `PATH`, `/opt/homebrew/bin`, then `/usr/local/bin`.

For distribution ZIP creation, verification, and manual GUI testing, see [release.md](release.md).

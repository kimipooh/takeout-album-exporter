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

## Local Takeout tests

The real-data tests use the project's private, Git-ignored sample set under `sources/Takeout/` and ExifTool. They skip if either is absent. Keep the originals read-only. All writes go to temporary copies or output directories.

No path configuration is needed. The pipeline tests identify the two albums by case-sensitive suffixes (for example, `Mixed/sample.PNG` and `JPEG/sample.jpg`). The write tests select a unique file by suffix, matching sidecar title and `photoTakenTime` at the test's +09:00 offset. Missing or ambiguous matches fail the test. An arbitrary export may have different contents.

## Review tracked files before publication

From the repository root, reuse the release detector on tracked working files. The package CLI rejects development files such as tests in a ZIP. This review prints only the one-based position in `git ls-files -z` and the matching rules.

```bash
"$HOME/.venvs/takeout-album-exporter/default/bin/python" - <<'PY'
from argparse import Namespace
from pathlib import Path
from subprocess import check_output
from scripts.check_release_privacy import Scanner, sensitive_terms

scanner = Scanner(*sensitive_terms(Namespace(sensitive=[], sensitive_file=None)))
paths = check_output(["git", "ls-files", "-z"]).decode().split("\0")[:-1]
for index, path in enumerate(paths, 1):
    rules = set()
    scanner.scan(path.encode(), rules, path=True)
    scanner.scan(Path(path).read_bytes(), rules)
    if rules:
        print(index, *sorted(rules))
PY
```

Review each hit locally, including synthetic detector tests and documentation examples. To check private names, set `sensitive_file` to a private UTF-8 file outside the repository with one term per line. Also review names, share links, media IDs and screenshots manually. Run the [package checks](release.md) separately.

## Development install

From the repository root, use an editable install in the external GUI environment for development and testing only. Reinstall after changing the version.

```bash
"$HOME/.venvs/takeout-album-exporter/gui/bin/pip" install -e . --no-deps
"$HOME/.venvs/takeout-album-exporter/gui/bin/python" -c 'from importlib.metadata import version; from photo_date_restore import __version__; print(version("photo-date-restore"), __version__)'
```

## Official and test builds

Never distribute a build from an editable environment. Run these commands from the repository root in a dedicated shell with HEAD at the intended commit. Uncommitted changes are excluded. Use a fresh export, virtual environment, work directory and output directory outside synced storage each time. Build from the temporary working directory so source-tree egg-info cannot shadow installed metadata.

```bash
set -e
work=$(mktemp -d /private/tmp/photo-date-restore.XXXXXX)
mkdir "$work/src"
git archive --format=tar --output="$work/source.tar" HEAD
tar -xf "$work/source.tar" -C "$work/src"
python3.14 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install PyInstaller==6.22.2
"$py" -m pip install --no-deps --no-compile "$work/src"
(
  cd "$work"
  "$py" -I -c 'from importlib.metadata import version; from photo_date_restore import __version__; print(version("photo-date-restore"), __version__)'
  "$py" -I -m PyInstaller --clean --workpath "$work/build" --distpath "$work/dist" \
    "$work/src/packaging/photo-date-restore-gui.spec"
)
built="$work/dist/Photo Date Restore.app"
"$py" "$work/src/scripts/check_release_privacy.py" "$built"
```

For the official build, verify that the version command prints `1.4.0 1.4.0`. About and the bundle use installed metadata. The CLI and report use the source version. Even a regular install records a local URL, so the spec excludes only `direct_url.json` from all `*.dist-info` directories, including those PyInstaller collects automatically, and retains `METADATA`, `RECORD` and licenses. The app looks for external ExifTool on `PATH`, then in `/opt/homebrew/bin` and `/usr/local/bin`.

Continue in the same shell with the [release procedure](release.md). Run the same mandatory check on the ZIP and a freshly extracted app.

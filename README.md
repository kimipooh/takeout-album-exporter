# Photo Date & Metadata Restorer for Google Photos with Google Takeout

Japanese: [README-ja.md](README-ja.md) | [Changelog](CHANGELOG.md)

Version 1.3.0 / MIT License / <https://github.com/kimipooh/takeout-album-exporter>

This safety-oriented Python CLI restores and adjusts missing capture timestamps and filesystem `mtime` for photos and videos exported from Google Photos Takeout. It uses Google JSON metadata alongside existing EXIF/XMP metadata. An Apple Silicon build of `Photo Date Restore.app` provides the same workflow through a macOS GUI.

[Use the macOS GUI](#gui-version-macos) | [Use the CLI](#quick-start)

- Detailed guide: [docs/en/usage.md](docs/en/usage.md) (translated from the canonical Japanese [docs/ja/usage.md](docs/ja/usage.md))
- Build the GUI from source: [docs/en/development.md](docs/en/development.md)
- Maintainer release procedure: [docs/en/release.md](docs/en/release.md)
- Design and safety specification: [docs/en/design.md](docs/en/design.md)

## How to use the app version (macOS Apple Silicon)

1. Download the Apple Silicon ZIP from [GitHub Releases](https://github.com/kimipooh/takeout-album-exporter/releases).
2. Extract the ZIP.
3. Install ExifTool. Homebrew is the recommended way to do this on macOS; see [Homebrew and ExifTool](#homebrew-and-exiftool), including if Homebrew is not yet installed.
4. Open `Photo Date Restore.app` and begin with a dry run.

The distributed `.app` includes the Python/Tk runtime, so end users do not need to install Python, Tk, or PyInstaller. See the [GUI section](#gui-version-macos) and [usage guide](docs/en/usage.md) for details.

## Overview

Google Takeout can separate a photo from its capture time:

```text
photo.jpg
photo.jpg.supplemental-metadata.json
```

The tool uniquely matches JSON in the same directory and does not overwrite a trustworthy existing capture time. When a JSON `photoTakenTime` is uniquely matched and timezone evidence is sufficient, it restores the capture time and writes `DateTimeOriginal` / `CreateDate` for JPEG/TIFF. If a JPEG/TIFF originally has no EXIF, ExifTool may create a new EXIF metadata block. When timezone cannot be determined, it does not guess or write capture metadata and repairs only `mtime`. It never uses JSON `creationTime` as capture time.

Filesystem `mtime` is the file's modification time. EXIF/XMP capture datetime is embedded metadata. On HEIC/HEIF and video, date restoration sets only `mtime` and leaves embedded metadata untouched.


## v1.3.0 mtime restoration for files without JSON

In normal mode (the default), a trustworthy embedded capture date and sufficient timezone evidence let the tool restore `mtime` for files without a matching JSON sidecar. The tool checks the valid `OffsetTimeOriginal` associated with `EXIF:DateTimeOriginal` first, then a GPS-derived offset, then the requested timezone. If you know the capture timezone, use `--timezone Asia/Tokyo` in the CLI or the `Timezone` field in the GUI. When that setting differs from valid file evidence, the tool uses the file evidence and records `TIMEZONE_ARG_DIFFERS`. These files neither provide nor use sibling timezone evidence. The tool preserves embedded metadata and leaves JSON files in place.

CLI `--strict-json-match` and the GUI checkbox `Require a unique JSON match to change dates` (off by default) require a unique match to valid media JSON for any date change. Copies of files without JSON retain their input `mtime` in strict mode.

| Status | `review_reason` | Result |
| --- | --- | --- |
| `EXIF_TZ_RESOLVED_NO_JSON` | Blank | Restore only `mtime` |
| `NO_JSON` | `TIMEZONE_UNRESOLVED`, `EVIDENCE_CONFLICT`, `DST_AMBIGUOUS`, `DST_NONEXISTENT` | Leave dates as-is and flag for review because the timezone is unknown, conflicting, or affected by a DST overlap or gap |
| `NO_JSON` | `NO_CAPTURE_DATETIME`, `LOW_CONFIDENCE_CAPTURE_DATETIME` | Leave dates as-is because there is no trustworthy capture date |
| `NO_JSON` | `STRICT_JSON_MATCH` | Leave dates as-is because strict mode requires a unique match |

## v1.2.0: normal/strict modes and detailed reports

v1.2.0 made normal mode the default. This changes v1.1.0, which always stopped date changes for ambiguous JSON matches. CLI `--strict-json-match` or GUI `Require a unique JSON match to change dates` (default OFF) enables strict mode, which reports ambiguous JSON matches as `AMBIGUOUS_JSON` and skips date restoration for both embedded metadata and `mtime`.

| Situation | Normal | Strict |
| --- | --- | --- |
| Unique JSON | Standard unique-match rules | Same |
| No JSON | See the v1.3.0 rules | No date change (`NO_JSON`) |
| Ambiguous JSON + EXIF capture date + explicit offset / GPS / safe siblings / `--timezone` | Set mtime from file evidence; keep JSON and record a note | No change, needs review |
| Ambiguous JSON + EXIF, no timezone evidence | No change, needs review (`TIMEZONE_UNRESOLVED`) | No change |
| Ambiguous JSON + EXIF, conflicting strong evidence or DST-repeated local time | No change, needs review | No change |
| Ambiguous JSON + EXIF + evidence, candidate JSON time differs | Set mtime from file evidence; note `CANDIDATE_JSON_MISMATCH` | No change |
| Ambiguous JSON, no EXIF or other capture date | No change; JSON alone is never used | Same |

Capture datetime, timezone evidence, and JSON matching are judged separately. The ambiguous path never writes embedded metadata, never moves JSON, and never contributes sibling-inference evidence. See the v1.3.0 rules for files without JSON.

Offset priority in the ambiguous path is `EXPLICIT` → `GPS` → `INFERRED` → `CLI`. An explicit offset is used only for `EXIF:DateTimeOriginal` with its own `OffsetTimeOriginal`. Conflicting EXPLICIT and GPS evidence stops with `EVIDENCE_CONFLICT`. Sibling inference uses at least three consistent, uniquely matched witnesses. `--timezone` is evaluated at the capture wall-clock time: repeated/non-existent DST times need review with `DST_AMBIGUOUS` / `DST_NONEXISTENT`. When stronger evidence already resolves the instant, it is retained and a differing or DST-unresolved CLI timezone is recorded as `TIMEZONE_ARG_DIFFERS`. Machine timezone is never used. An ambiguous file with only fallback `EXIF:ModifyDate` remains unchanged as low confidence; normal mode reports `LOW_CONFIDENCE_CAPTURE_DATETIME`. Unique-match ModifyDate behavior is unchanged.

To save details in the GUI, enable `Save detailed report` (default OFF) and choose a path with the existing `Select...` button. CSV is the default; JSONL remains selectable. CLI uses `--report PATH`, optionally `--report-format csv|jsonl`. CSV defaults to UTF-8 with a BOM. The CLI's `--csv-no-bom` option omits it. The GUI saves CSV with a BOM. A dry run can save an explicitly requested report and create its parent directories, including OUTPUT if the report is saved there. Media and sidecar JSON stay untouched.

Report paths inside INPUT, protected `sources/`, or the `--move-json` destination are rejected, as are existing directories/special files and media or `.json` extensions. Checks resolve symlinks. Paths inside OUTPUT are allowed. Existing reports are never silently overwritten: CLI needs `--overwrite-report` or a TTY `[y/N]` prompt; non-interactive unapproved replacement is rejected before processing. GUI asks `Replace existing report?` before Start; No cancels starting. Report-save failure is shown separately, retaining media results without rerunning processing (CLI exit 4). On Cancel, the log says the report contains only processed files with finalized rows.

CLI keeps its existing first line and per-status lines, then adds `results:` counts (changed / planned / not needed / unchanged / error, needs review), plus `notes:` when present. `-v` adds an indented explanation/code line for rows with review reasons or notes. GUI puts result counts, review counts, and a short explanation first using the same shared summary. An unconfirmed JSON-match note is separate from successful date processing.

See the [usage guide](docs/en/usage.md#compatibility-appended-columns-and-exit-codes) for appended columns, status-to-result/review mappings, exit codes 0/1/2/3/4, and compatibility changes.

## Features

- Restores capture datetime and filesystem `mtime` for Google Photos images and videos by matching sidecar JSON against existing EXIF/XMP; with sufficient evidence, JPEG/TIFF can gain missing EXIF capture timestamps, and a new EXIF metadata block may be created when none existed
- Dry run by default; writes only when `--apply` is given explicitly
- Copy mode first, leaving the original data untouched (the GUI is copy mode only). A copy with no date change inherits the input's `mtime`. On apply, the detailed report records the output copy's actual `mtime` in `new_mtime`.
- Verbose output with a user-facing explanation for each processed file
- Audit report (CSV / JSONL) recording the internal statuses
- Safety-first timezone handling that uses only evidence-backed timezones
- ExifTool-based metadata read/write with read-back verification
- macOS GUI (distributed as a `.app`), Cancel during a run, and an About dialog

## Required and recommended software by workflow

### Using the macOS GUI

- **Required:** ExifTool only
- **Not required:** Python, Tk, or PyInstaller; the distributed `.app` includes the Python/Tk runtime
- **Recommended:** Download the Apple Silicon ZIP from GitHub Releases and install ExifTool through Homebrew; see [Homebrew and ExifTool](#homebrew-and-exiftool)

### Using the CLI

- **Required:** Python 3.9 or later and ExifTool
- **Recommended:** a Python virtual environment and a package manager such as Homebrew
- See the [usage guide](docs/en/usage.md) for options, the safe workflow, and troubleshooting.

### Building the GUI from source

This is a developer workflow and needs Python 3.14 with Tk, PyInstaller, and a GUI virtual environment. See the [development guide](docs/en/development.md), rather than treating those as requirements for the distributed app.

## Homebrew and ExifTool

ExifTool is an external dependency for both the GUI and CLI and is not bundled in the `.app`. Homebrew is not required, but is a recommended package manager for macOS. If it is not installed, see the [official Homebrew site](https://brew.sh/).

```bash
brew install exiftool
exiftool -ver
```

The GUI looks briefly for ExifTool on `PATH`, `/opt/homebrew/bin`, and `/usr/local/bin`. It still opens when ExifTool is absent, then gives installation guidance when you press `Start`.

## Quick Start

This is the shortest CLI path. Run these commands **at the repository root**.

```bash
cd /path/to/takeout-photo-date-restorer
python3 -m venv "$HOME/.venvs/takeout-album-exporter/default"
source "$HOME/.venvs/takeout-album-exporter/default/bin/activate"
python -m pip install -e .
```

### Test run (dry-run)

```bash
python -m photo_date_restore \
  "/path/to/Google Photos/Album" \
  --output "./output" \
  --report "./report-dry-run.csv"
```

No photos are copied and no EXIF or `mtime` changes are made. Review the report.

### Actual run

After reviewing the dry-run report, add `--apply`.

```bash
python -m photo_date_restore \
  "/path/to/Google Photos/Album" \
  --output "./output" \
  --report "./report-apply.csv" \
  --apply
```

`--output DIR` leaves the input unchanged and creates repaired copies in another directory when used with `--apply`. See the [usage guide](docs/en/usage.md) for the complete workflow.

### Verbose output and audit reports

Add `-v` / `--verbose` to print a user-facing explanation for each processed file, including during a dry run. `--report` saves a CSV / JSONL audit report containing the unchanged internal statuses.

## GUI version (macOS)

The distributed `Photo Date Restore.app` does not need Python/Tk. However, ExifTool is not bundled in the `.app` and must be installed separately. Homebrew is the recommended way to do this on macOS; see [Homebrew and ExifTool](#homebrew-and-exiftool), including if Homebrew is not yet installed. Download the ZIP from [GitHub Releases](https://github.com/kimipooh/takeout-album-exporter/releases), extract it, and open `Photo Date Restore.app`.

The `.app` is unsigned and not notarized. If macOS warns on first launch, allow it in System Settings > Privacy & Security.

The GUI is copy mode only. Select Input and Output folders, keep the default-on dry run and Verbose output for the first pass, configure timezone, overwrite, and an audit report, then press `Start`. `Cancel` takes effect at the next metadata-read batch boundary or after the file currently being written, preserving partial results and the audit report. See [the GUI chapter of the usage guide](docs/en/usage.md#4-gui-version-macos) for details.

For launching or building the GUI from source, see the [development guide](docs/en/development.md).

## Safety notes

- Always proceed as **dry run → review report → apply → verify output**.
- Do not begin by running `--in-place --apply` against the original Google Takeout. `--in-place` is for a backed-up working copy.
- Use `--timezone Asia/Tokyo` only for an album known to have been captured in Japan. Do not apply it without evidence to a whole Takeout that might include overseas photos.
- `--move-json` is for advanced use. It archives successful sidecars; it does not delete JSON.

## Author

Kimiya Kitani

## Project

<https://github.com/kimipooh/takeout-album-exporter>

## License

MIT License. Copyright (c) 2026 Kimiya Kitani. See [LICENSE](LICENSE).

# Photo Date Restore for Google Photos

日本語: [README-ja.md](README-ja.md) | [Usage guide](docs/en/usage.md) | [Changelog](CHANGELOG.md)

Version 1.4.0 / MIT License / <https://github.com/kimipooh/takeout-album-exporter>

Do your photos and videos show the day you downloaded them from Google Photos instead of the day you took them? Photo Date Restore uses embedded capture dates and Google Takeout JSON files to restore file modification times. It can also fill in missing capture dates in supported photos when there is enough evidence.

[Use the macOS GUI](#gui-version-macos) | [Compare save modes](#compare-save-modes) | [Use the CLI](#quick-start)

## Using the app on macOS with Apple Silicon

The distribution targets **Apple Silicon (arm64) Macs**. The app declares **macOS 11.0** as its minimum OS version. It includes Python and Tk, so you can use it without installing Python, Tk or PyInstaller.

### Homebrew and ExifTool

Both the GUI and CLI require **ExifTool** to work with photo and video metadata. Install it separately. If you have [Homebrew](https://brew.sh/), run these commands in Terminal. The second command should print the installed version.

```bash
brew install exiftool
exiftool -ver
```

The GUI looks for ExifTool on `PATH`, then in `/opt/homebrew/bin` and `/usr/local/bin`. If it cannot find ExifTool, the app opens but cannot start processing.

### Installation and first launch

1. Download `Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip` from v1.4.0 on [GitHub Releases](https://github.com/kimipooh/takeout-album-exporter/releases).
2. Extract the ZIP, move `Photo Date Restore.app` to Applications and open it.
3. The app has an ad-hoc signature and has not been notarized by Apple. If Gatekeeper blocks the first launch, check the download source. Allow the app to open in System Settings → Privacy & Security only if you trust the source.
4. The first launch uses English. Choose **English** or **日本語** under **Language / 言語** at the top right. You can switch while idle without restarting. Only the language carries over to the next launch.

## GUI version (macOS)

1. Extract the downloaded album and select it under **Input folder**. Start with **Save copies to another folder (recommended)** and choose a separate, empty output folder.
2. If you want a report, select **Save detailed report** and choose a location outside the input folder.
3. Leave **Dry run (only the requested report is saved)** checked and press **Start**. This previews changes without copying or modifying photos or videos. Check the log or report to see which dates would change for each file and why any changes are on hold.
4. When the plan looks right, clear **Dry run** and press **Start** again to apply changes in the selected save mode. Use **Open Output Folder** or **Open Source Folder** to check the results.

Reports are off by default. If requested, even a dry run saves a CSV (default) or JSONL report and creates missing parent folders, including the output folder if you save the report there. Replacing an existing report requires separate confirmation.

### Compare save modes

| Save mode | Original photos and videos | Where results go on apply | Output folder setting | Recommended use |
| --- | --- | --- | --- | --- |
| Save copies to another folder (recommended) | Unchanged | Copies in a separate folder with relative paths preserved | Required. Neither folder may equal or contain the other | First runs and keeping originals intact |
| Update source files in place | Updates affected files directly | Input folder only, no separate copies | Unused. Output and overwrite controls are disabled | Working folders you can restore from a backup |

Every launch starts in copy mode with Dry run on. **Overwrite existing files in the output folder** applies only to same-named output files. Copies with no date change retain the input modification time. The GUI leaves JSON files in place without copying or editing them.

Switching to in-place mode turns Dry run back on. Each time you apply changes, check the absolute path in the confirmation dialog and select **Update source files**. Cancel is the default. The GUI rejects in-place folders that overlap the protected `sources/` directory.

## What can be restored from each type of download?

The filesystem tracks the **modification time (`mtime`)**. The **capture date and time** are recorded inside a photo or video. If the EXIF data says “10:00”, for example, you need the timezone or UTC offset at the capture location to identify the exact instant.

### Direct Google Photos album download without JSON

In normal mode (default), a trustworthy embedded capture date and sufficient timezone evidence let the tool restore **only the modification time**. It checks the following in order.

1. The EXIF `OffsetTimeOriginal` associated with `DateTimeOriginal`, such as `+09:00`
2. The offset derived from the capture time and GPS time in UTC
3. The timezone you specify, such as `Asia/Tokyo`

The tool does not infer offsets from other files in this case. It leaves dates unchanged if there is no capture date or only `EXIF:ModifyDate`. An unresolved timezone or a conflict between valid explicit and GPS offsets also leaves dates unchanged and flags the file for review.

### Google Takeout export with JSON

Keep each photo or video together with its companion JSON file in the same folder. The tool compares filenames and the JSON `title` and uses the JSON capture time only for a unique one-to-one match.

```text
photo.jpg
photo.jpg.supplemental-metadata.json
```

- **Existing capture date.** The tool preserves the EXIF/XMP value. If it agrees with the JSON `photoTakenTime.timestamp` (an absolute UTC instant) or the difference fits a timezone offset, the tool uses the JSON instant for the modification time. An unexplained difference leaves dates unchanged.
- **Missing capture date.** The tool can restore the modification time from `photoTakenTime`. It uses an offset confirmed by EXIF or GPS on at least three uniquely matched files in the same folder if all such offsets agree, then falls back to your specified timezone. With a known offset, it can fill in the local capture date in JPEG/TIFF EXIF or PNG XMP. Only the modification time can change if the offset is unknown or the file is HEIC/HEIF or video. A sidecar with only `creationTime` leaves dates unchanged. The tool never guesses capture dates from filenames.
- **Missing or ambiguous JSON.** Missing JSON follows the direct download rules. With an ambiguous match, the tool never fills in dates from a candidate JSON. In normal mode, a trustworthy embedded capture date can still restore just the modification time. It checks the explicit offset, GPS, evidence from uniquely matched files in the same folder and your specified timezone, in that order. A corrupt matching sidecar produces an error.

Select **Require a unique JSON match to change dates** (strict mode, CLI `--strict-json-match`) to leave dates unchanged for both missing and ambiguous matches. See the [album examples](docs/en/usage.md#43-album-examples).

## Safety notes

- Back up photos, videos and JSON separately before updating files in place. ExifTool removes its temporary `<file>_original` after successful verification, so you still need your own backup. If recovery fails, keep the recovery file shown in the log.
- Cancelling leaves completed changes in place. The report includes only finalized results.
- Specify a timezone only when you know the capture location. Avoid applying `Asia/Tokyo` to a whole folder that includes photos taken overseas.

## Quick Start

The CLI requires Python 3.9 or later and ExifTool. Run these commands **at the repository root**.

```bash
cd /path/to/takeout-album-exporter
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

CSV uses UTF-8 with a BOM by default. The CLI option `--csv-no-bom` omits it. See the [usage guide](docs/en/usage.md#compatibility-appended-columns-and-exit-codes) for report restrictions, status codes and exit codes.

Use `--in-place` only on a backed-up working copy. The CLI-only `--move-json` option archives uniquely matched sidecars for successfully processed files.

## Developer resources

- [Build the GUI](docs/en/development.md) with Python 3.14, Tk and PyInstaller
- [Release procedure](docs/en/release.md)
- [Design and safety specification](docs/en/design.md)

## Author

Kimiya Kitani

## Project

<https://github.com/kimipooh/takeout-album-exporter>

## License

MIT License. Copyright (c) 2026 Kimiya Kitani. See [LICENSE](LICENSE).

# Changelog

## v1.4.0 (2026-12-13)

### Added

- Switch between English and Japanese using **Language / 言語** at the top right of the GUI. The first launch uses English. Only the language choice carries over to the next launch.
- Update source files in place from the GUI. Each in-place apply asks you to confirm the absolute path of the source folder. Cancel is the default.
- Every launch starts in copy mode with Dry run on. Switching to in-place mode turns Dry run back on. The GUI rejects in-place folders that overlap the protected `sources/` directory.

### Changed

- The output folder and overwrite controls are disabled during in-place updates. Switching back to copy mode restores their values.
- The Japanese GUI and CLI help now use “テスト実行” for Dry run and explain that a requested detailed report is saved during a dry run.
- The English and Japanese READMEs and guides now give separate instructions for direct Google Photos album downloads and Google Takeout exports. The v1.3.0 date rules still apply. Only the CLI supports `--move-json`.

### Fixed

- On ExifTool write errors, read-back errors or verification failures, the CLI and GUI attempt to restore the temporary backup, record `VERIFY_FAILED` and continue with the next file.
- If recovery fails, the tool keeps `<file>_original` and records its path in the report row and GUI log. If a recovery file already exists, in-place mode skips the metadata write and reports `ERROR` (`Existing recovery file`).
- When launched from Finder without Homebrew directories in `PATH`, the GUI can now use the ExifTool it detected throughout processing.
- Release packages now exclude local installation metadata and undergo a privacy check before publication.

## v1.3.0

- In normal mode, restore `mtime` even without a matching JSON sidecar when an embedded capture datetime is available along with timezone evidence from an explicit offset, GPS, or the requested timezone. Record `EXIF_TZ_RESOLVED_NO_JSON` and preserve embedded metadata and JSON.
- In strict mode, any date change requires a unique match to a valid media JSON sidecar. Updated CLI and GUI output and the reason for skipping date changes under `NO_JSON`. The CSV and JSONL columns and exit code rules remain the same as in v1.2.0.
- Ignore EXIF offsets whose minute component is out of range. When the JSON match is missing or ambiguous and the capture datetime cannot be converted to UTC, record `CAPTURE_DATETIME_OUT_OF_RANGE` and skip date changes.

## v1.2.0

- Made normal mode the default. Even when a JSON match is ambiguous, set only mtime using a trustworthy existing capture datetime and independent timezone evidence. Use `--strict-json-match` or the GUI strict-mode checkbox to skip date changes as in v1.1.0. Behavior for files without JSON was extended in v1.3.0.
- For ambiguous JSON matches, skip embedded metadata writes based on JSON, leave the sidecars in place, and exclude those matches from sibling inference. Low-confidence ModifyDate, conflicting strong evidence, an unresolved timezone, and repeated or nonexistent DST times require review.
- Added the `EXIF_TZ_RESOLVED_AMBIGUOUS_JSON` status, shared result and needs_review summaries, and columns for evidence and planned and actual outcomes. Existing statuses and columns retain their order and meaning. The CLI adds results and notes after the existing summary, and `-v` adds explanations and codes.
- Consolidated optional GUI report saving under Save detailed report (off by default, CSV or JSONL). Added shared report path validation, checks for existing reports, `--overwrite-report` and TTY confirmation, and a separate notification for report save failures. A dry run still saves an explicitly requested report, and Cancel saves only finalized rows.
- Compatibility: Ambiguous cases with a resolved datetime now exit with code 0 (previously 1). The argparse usage error code changed from 2 to 3. Report prevalidation failures and overwrites without permission return 3. Report save failures after processing return the new code 4, with the photo processing results preserved and no rerun.
- Updated the English and Japanese READMEs, user guides, design and release documentation, and AGENTS.md. The user guide documents the added columns and the meanings of all exit codes (0/1/2/3/4).

### Fixed

- In copy mode, preserve the input mtime when copying media whose dates do not change, and record the output's actual mtime in the detailed report.
- Fixed apply failures for formats without embedded metadata write support, such as HEIC and video, so that only mtime is restored as planned.

## v1.1.0 (2026-08-29)

### Added

- The CLI options `-v` / `--verbose` print user-facing explanations one file at a time as processing proceeds (output and exit codes are unchanged when neither option is specified)
- GUI Verbose output enabled by default, cooperative Cancel, and confirmation before quitting during processing
- About dialog showing the version, author, MIT License, and Project URL
- Tkinter GUI for macOS (`photo-date-restore-gui` / `python -m photo_date_restore.gui`) that runs in copy mode only and lets users configure dry-run, timezone, output overwrites, and audit reporting
- PyInstaller spec for reproducible builds of `Photo Date Restore.app`. ExifTool remains an external dependency and is not bundled
- Optional per-directory progress callback in the pipeline to notify the GUI of progress (CLI behavior is unchanged)
- Optional per-directory directory_start callback in the pipeline to notify the GUI when reading begins (CLI behavior is unchanged)
- Optional per-directory analysis_progress callback in the pipeline to report progress during analysis (CLI behavior is unchanged)
- Automatic ExifTool detection on GUI launch (checks `PATH`, then `/opt/homebrew/bin`, then `/usr/local/bin`. If ExifTool is missing, the GUI still launches, displays installation instructions when Start is pressed, and stops processing)
- `~` expansion in GUI input paths and `Open Output Folder` to open the output folder in Finder
- Set the `.app` bundle version (`CFBundleShortVersionString` / `CFBundleVersion`) and copyright notice from the installed package metadata

### Changed

- Verbose output now shows user-facing explanations while the audit report retains its internal statuses
- Cancel preserves finalized partial results and saves the audit report when requested
- Changed ExifTool metadata reads from one bulk read per directory to batches of 50 files. Decisions, including sibling offset inference such as TZ_INFERRED, still run after metadata for the entire directory is available and produce the same results
- Added an optional metadata_progress callback to show metadata read progress in the GUI (`Reading metadata:` → `Analyzing:`) (CLI behavior is unchanged)
- Cancel now responds at batch boundaries, reducing the wait when canceling in large directories
- The GUI progress bar switches from indeterminate to determinate as metadata reading and analysis progress
- The GUI now reports successful completion and cancellation in the main window's log and status instead of separate popups (error dialogs remain)

### Fixed

- Fixed `--version` used by itself exiting with an error that required `input` and `--output` / `--in-place` (behavior with other arguments is unchanged)

### Documentation

- Added `README-ja.md` as the canonical Japanese README and made `README.md` its English translation
- Split the user guide and design specification into `docs/ja/` and `docs/en/`, keeping the old `docs/design.md` as a compatibility pointer
- Added a Quick Start checked against the actual CLI, a dry-run example using real data, and guidance on reports and statuses, timezones, in-place mode, sidecar archival, and a recommended safe workflow
- Reorganized the READMEs and user guide for end users and clarified GUI distribution and CLI software requirements
- Moved GUI source build instructions and maintainer release procedures into separate documents and placed the release ZIP in `release/`

## v1.0.0 (2026-08-27)

Initial release. See [`docs/design.md`](docs/design.md) for the design.

### Added

- `photo-date-restore` CLI (also runnable as `python -m photo_date_restore`)
- Media matching through a reverse index of JSON sidecars (supports `.json` / `.supplemental-metadata.json` /
  truncation / `(n)` duplicate suffixes / title matching / NFC and NFD normalization)
- EXIF/XMP comparison with JSON `photoTakenTime` and classification of timezone differences by evidence
  (`EXIF_JSON_MATCH_TZ_EXPLICIT` / `_GPS` / `_INFERRED` / `EXIF_JSON_POSSIBLE_TZ`)
- When the timezone is unresolved, skip capture metadata writes and restore only `mtime`
  (`JSON_TIME_MTIME_ONLY`). The system's local timezone is never used as a default
- Non-destructive metadata writes to JPEG/TIFF/PNG using `write_media_datetime()` with read-back verification
- Copy mode (default and recommended) / in-place mode (must be explicitly selected and requires `--apply`)
- Dry-run by default, with actual writes enabled by `--apply`
- CSV (UTF-8 with BOM) / JSONL audit reports
- Idempotency (reruns return `NO_CHANGE`)
- Safe archival of only uniquely matched sidecars for successful results via `--move-json DIR` (preserves relative paths, previews moves in dry-run, and prevents overwrites)

### Outside the v1.0 scope (design only, retained for future work)

- `--json-fallback creation-time` (use JSON `creationTime` as a capture datetime fallback)
- Metadata writes to HEIC and video (MP4, MOV, etc.) (`--enable-heic` / `--enable-video`)
- Explicit control of macOS birth time

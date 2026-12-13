# photo-date-restore Usage Guide

日本語: [../ja/usage.md](../ja/usage.md)

This guide translates the canonical Japanese document. For a short introduction see [README.md](../../README.md); for design and safety decisions see [the Japanese design specification](../ja/design.md).

## 1. Rules to follow first

Keep a separate copy of the original Google Takeout. Do not start by running `--in-place --apply` on the original. Normally, use `--output DIR`, which leaves the input unchanged. Always proceed in this order:

1. dry run
2. review the report
3. apply
4. verify the output

Any command without `--apply` is a dry run. It changes no media, EXIF/XMP, media `mtime`, or sidecar JSON. With `--report`, it can save the report and create any missing parent directories.

The tool does not use JSON `creationTime` or filenames as capture times, and it does not guess a timezone without evidence. When timezone is unknown, it may still repair only `mtime` from the UTC instant in JSON `photoTakenTime`.

Filesystem `mtime` is the file's modification time. EXIF/XMP capture datetime is embedded metadata. On HEIC/HEIF and video, date restoration sets only `mtime` and leaves embedded metadata untouched.

For the distributed app, skip to [4. GUI version (macOS)](#4-gui-version-macos). For the CLI, follow the steps below.

## 2. CLI installation (macOS example)

Run every command below **at the repository root**. First move there.

```bash
cd /path/to/takeout-album-exporter
```

### 2.1 Check Python

```bash
python3 --version
```

`pyproject.toml` declares `requires-python = ">=3.9"`. Python 3.9 or later is required. On macOS, use `python3` before the virtual environment is created.

### 2.2 Create and activate a virtual environment

```bash
python3 -m venv "$HOME/.venvs/takeout-album-exporter/default"
source "$HOME/.venvs/takeout-album-exporter/default/bin/activate"

python --version
which python
```

After activation, `which python` normally points to `$HOME/.venvs/takeout-album-exporter/default/bin/python`. Use `python` in that activated environment.

In Windows PowerShell, at the same repository root, use:

```powershell
py -3 -m venv "$HOME\.venvs\takeout-album-exporter\default"
& "$HOME\.venvs\takeout-album-exporter\default\Scripts\Activate.ps1"
```

### 2.3 Install ExifTool

On macOS, this is the Homebrew example:

```bash
brew install exiftool
exiftool -ver
```

Without ExifTool, the CLI stops before processing with `ExifTool executable not found`. It is required to safely read and write photo metadata. You can also select another executable with `--exiftool PATH`.

### 2.4 Install the package and verify it

```bash
python -m pip install -e .
python -m photo_date_restore --version
python -m photo_date_restore --help
```

`python -m photo_date_restore` is the primary launch method in this guide. If you did not activate the virtual environment, start it reliably from the repository root as follows:

```bash
"$HOME/.venvs/takeout-album-exporter/default/bin/python" -m photo_date_restore --help
```

Installation also creates the `photo-date-restore` console script. It is a **shorthand only when installed and available through the current `PATH`**. You can check it:

```bash
photo-date-restore --help
```

Because some environments report `photo-date-restore: command not found`, all remaining examples use `python -m photo_date_restore`.

## 3. Quick Start: only these steps first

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

No photos are copied, no EXIF/XMP is changed, and no `mtime` is changed. It only shows what would be done. Review the report.

### Actual run

If it is safe, add `--apply` with the same conditions.

```bash
python -m photo_date_restore \
  "/path/to/Google Photos/Album" \
  --output "./output" \
  --report "./report-apply.csv" \
  --apply
```

## 4. GUI version (macOS)

The v1.4.0 GUI uses the same date rules as the CLI for saving copies and updating source files in place. Sidecar archival (`--move-json`) remains CLI-only. The GUI never edits, moves or deletes JSON.

### 4.1 Requirements and launch

To use the distributed `Photo Date Restore.app`, only ExifTool is required. The `.app` includes the Python/Tk runtime, so Python, Tk, and PyInstaller are not required. ExifTool is not bundled in the `.app`.

```bash
brew install exiftool
```

The app targets Apple Silicon (arm64) Macs and declares macOS 11.0 as its minimum OS version. Download `Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip` from [GitHub Releases](https://github.com/kimipooh/takeout-album-exporter/releases). Extract it, move `Photo Date Restore.app` to Applications and open it. The app has an ad-hoc signature and has not been notarized by Apple. If Gatekeeper blocks the first launch, check the download source. Allow the app to open in System Settings → Privacy & Security only if you trust the source.

### 4.2 Use

The first launch uses English regardless of the OS language. Choose **English** or **日本語** under **Language / 言語** at the top right. While idle, switching languages keeps your entries, options, log and last result. Only the language is remembered across launches.

1. Select the extracted album under **Input folder**. Every launch starts with **Save copies to another folder (recommended)** and **Dry run** selected.
2. Choose a **Save mode**. For copies, select an output folder separate from the input, with neither inside the other. **Overwrite existing files in the output folder** replaces same-named output files only. Using the input folder as output gives an error.
3. Choose **Update source files in place** only on a working folder when you can recover the originals from a separate backup. No separate copies are made. The output path and overwrite controls are disabled and retain their values for copy mode. Selecting in-place turns Dry run back on. The GUI rejects in-place folders that overlap the protected `sources/` directory.
4. Set the timezone if known. To **Save detailed report**, choose a CSV or JSONL path outside the input folder and protected `sources/`. Dry run saves a requested report and creates any missing parent folders. Replacing an existing report requires separate confirmation.
5. Press **Start** with Dry run on. ExifTool reads up to 50 files per batch in each folder. The log shows reading and analysis progress, then per-file descriptions with **Verbose output** enabled by default. Report codes such as `status` and `review_reason` stay the same in both languages.
6. Review the plan, clear Dry run and press Start again. Each in-place apply asks you to check the absolute folder path and choose **Update source files**. **Cancel** has initial focus. Pressing Return at that point, pressing Esc or closing the dialog cancels before processing starts.
7. During processing, **Cancel** stops at the next batch boundary or after the current file. Completed changes remain and the report contains only finalized rows. Completion and cancellation appear in the main log. **Open Output Folder** or **Open Source Folder** opens the folder from that run in Finder.

If an ExifTool write, read-back or verification fails, the tool attempts to restore the file from ExifTool's temporary backup. If recovery fails, preserve the `_original` file shown in the log and the report's `error` field and inspect it before retrying. The temporary backup is removed after successful verification, so keep an independent backup. The application menu or **Help** → **About Photo Date Restore** shows the version, author, license and project URL.

### 4.3 Album examples

- **Direct Google Photos download** with no JSON sidecars. Leave **Require a unique JSON match to change dates** off. A trustworthy embedded capture date with an offset such as `+09:00` lets the tool restore only the file modification time (`mtime`). If the timezone is unknown, changes are held. If you know the photos were taken in Tokyo, you can enter `Asia/Tokyo`.
- **Google Takeout export**. Keep the photos and their JSON files together. For example, a JPEG missing a capture date can gain one from a unique sidecar's `photoTakenTime` with timezone evidence. Existing trustworthy capture dates are preserved.

For building the GUI from source, see the [development guide](development.md). For creating and verifying the distribution ZIP and for pre-release testing, see the [release procedure](release.md).

## 5. `--output` and dry run / apply

Besides `INPUT`, exactly one of `--output DIR` or `--in-place` is required.

```text
python -m photo_date_restore INPUT (--output DIR | --in-place) [OPTIONS]
```

`--output DIR` is the recommended mode.

- It does not change the original input data.
- With `--apply`, it creates repaired media copies in another directory, preserving input-relative paths.
- A media copy with no planned date change keeps the input `mtime`. On apply, the detailed report records the output copy's actual `mtime` in `new_mtime`.
- In a dry run, no output media are created. OUTPUT is created only if needed as a parent directory of the requested report.
- Copy mode does not copy sidecar JSON to output.

Choose this mode to protect the original Takeout. With apply, media that cannot be repaired because of a conflict and similar conditions may still be copied unchanged. If existing output differs from the planned date restoration, the default result is `OUTPUT_EXISTS`. When a media item has no planned date change and its existing output is kept, the report retains the original decision status and records the existing output's actual mtime.

| Option | Role |
| --- | --- |
| `--output DIR` | Write to another directory; mutually exclusive with and preferred over `--in-place` |
| `--in-place` | Process the input in place; use only on a working copy |
| `--dry-run` | Preview changes (default). This compatibility flag still allows writes if combined with `--apply`. |
| `--apply` | Actually copy, write, and move; without it the run is dry |
| `-v`, `--verbose` | Show one progress line for each processed file |
| `--timezone NAME` | IANA timezone name, for example `Asia/Tokyo` |
| `--report PATH` | CSV or JSONL audit report |
| `--move-json DIR` | Archive successful sidecars; in-place only |
| `--exiftool PATH` | Select the ExifTool executable |

To show file-by-file progress during a dry run, add `-v` or `--verbose`:

```bash
python -m photo_date_restore \
  "/path/to/Google Photos/Album" \
  --output "./output" \
  -v
```

## 6. Handle timezone safely

JSON `photoTakenTime.timestamp` is an absolute UTC instant. `DateTimeOriginal`, on the other hand, is usually a local wall-clock value without a timezone. Writing UTC digits directly can shift the capture time by hours.

### When no timezone option is needed

An existing capture time with a corresponding EXIF offset or GPS time may be sufficient. Files without a matching JSON never use offsets inferred from other files.

To fill in a missing capture time from a unique JSON match, the tool first checks offsets confirmed by EXIF or GPS on uniquely matched files in the same folder. It uses that offset if at least three qualify and all agree. Your specified timezone comes next. The tool preserves existing capture dates.

### When a timezone option is needed

Use it when there is no EXIF capture time, only JSON `photoTakenTime`, and the capture location is known — for example, an album known to have been shot in Japan.

#### Test run (dry-run)

```bash
python -m photo_date_restore \
  "/path/to/Album" \
  --output "./output" \
  --timezone Asia/Tokyo
```

#### Actual run

Review the report, then apply under the same conditions if it looks correct.

```bash
python -m photo_date_restore \
  "/path/to/Album" \
  --output "./output" \
  --timezone Asia/Tokyo \
  --apply
```

### When not to specify it

Do not add this without evidence to a complete Google Photos tree that may contain overseas photos:

```text
--timezone Asia/Tokyo
```

When timezone is unknown, omit it and examine `JSON_TIME_MTIME_ONLY` in the report. Apply can safely repair only `mtime`; it does not write local capture metadata.

## 7. `--in-place` (advanced)

**Do not run in-place against the original Google Takeout from the start.** Keep a separate recoverable backup. If you need the JSON files, duplicate the whole folder including JSON. Copy mode omits JSON from its output.

### Test run (dry-run)

```bash
python -m photo_date_restore \
  "/path/to/copied-photos" \
  --in-place
```

### Actual run

```bash
python -m photo_date_restore \
  "/path/to/copied-photos" \
  --in-place \
  --apply
```

An interactive terminal asks for confirmation. Add `--yes` only for deliberate automation. After an ExifTool write, `<file>_original` remains until read-back verification succeeds. If a write, read-back or verification fails, the tool attempts recovery and reports `VERIFY_FAILED`. If recovery fails, keep the backup at the path recorded in `error`.

If `<file>_original` already exists, the tool skips the in-place metadata write, preserves the backup and reports `ERROR` (`Existing recovery file`).

## 8. How to read the report

Look at **`result` and `needs_review` first, then `status`**. Then inspect the evidence, planned action, and timestamps.

| Column | Why inspect it first |
| --- | --- |
| `file` | Target file |
| `status` | Final decision and the next action to take |
| `existing_datetime` | Existing capture time |
| `existing_datetime_source` | Tag/evidence for the existing time |
| `json_photo_taken_time` | UTC absolute instant from JSON |
| `selected_datetime` | Chosen capture time; may be blank when timezone is unknown |
| `selected_datetime_source` | Source, existing tag or `PHOTO_TAKEN_TIME` |
| `timezone_source` | `EXPLICIT`, `GPS`, `INFERRED`, `CLI`, or `NONE` |
| `difference_seconds` | EXIF/JSON difference; `32400` is nine hours |
| `planned_metadata_action` | For example `WRITE`, `SKIP_TIMEZONE_REQUIRED`, or `NONE` |
| `planned_mtime_action` | `SET` means apply will set `mtime` |
| `new_mtime` | Planned UTC instant in dry-run. On apply, the actual output `mtime` for a copy with no date change |

In a dry run, focus on `planned_*` and `new_mtime`. A `.csv` report defaults to UTF-8 with BOM; a `.jsonl` report is JSONL.

### Statuses and what to do

| Status | Meaning | What you should do |
| --- | --- | --- |
| `NO_CHANGE` | No repair needed or already correct | Leave it alone |
| `OK_EXIF` | Trustworthy existing time; JSON time is unavailable | Keep existing value |
| `EXIF_JSON_MATCH` | EXIF and JSON agree within tolerance | Normally leave it alone |
| `EXIF_JSON_MATCH_TZ_EXPLICIT` | Explicit offset or CLI timezone explains the difference | Normally leave it alone |
| `EXIF_JSON_MATCH_TZ_GPS` | GPS explains the timezone difference | Normally leave it alone |
| `EXIF_JSON_MATCH_TZ_INFERRED` | Same-directory evidence explains the timezone difference | Normally leave it alone |
| `EXIF_JSON_POSSIBLE_TZ` | Looks like a timezone difference but evidence is weak | Keep existing value; inspect if needed |
| `EXIF_JSON_CONFLICT` | Difference cannot be explained safely | Inspect before apply; no automatic repair |
| `JSON_TIME_USED` | JSON can safely restore the time | Candidate for apply |
| `JSON_TIME_MTIME_ONLY` | Timezone is missing, so metadata cannot be written | Add timezone only if location is known; otherwise apply only mtime if desired |
| `NO_JSON` | No matching sidecar and dates left as-is | Check `review_reason` |
| `EXIF_TZ_RESOLVED_NO_JSON` | Only `mtime` restored from embedded capture date and timezone evidence | Check `capture_datetime_basis` |
| `NO_DATE` | No trustworthy existing time or `photoTakenTime` | Inspect manually; never use `creationTime` |
| `AMBIGUOUS_JSON` | Unconfirmed match stopped by strict mode or insufficient evidence | Inspect `review_reason` |
| `EXIF_TZ_RESOLVED_AMBIGUOUS_JSON` | Mtime resolved from file capture date and timezone; JSON unconfirmed | Review notes; normal-mode apply candidate |
| `OUTPUT_EXISTS` | A different output file exists | Compare it; do not casually overwrite |
| `VERIFY_FAILED` | Write, read-back or verification failed | Check `error` for a recovery failure and the backup location |
| `ERROR` | Malformed JSON, I/O, or another processing error | Check `error` and `message`, then correct the cause |

`UNSUPPORTED` and `SKIPPED` are enum values but are not normally emitted by the current standard path. Unsupported HEIC/video metadata writes normally appear as `UNSUPPORTED_FORMAT_FOR_METADATA(...)` in `message`.

## 9. Real-data examples (read-only)

The following `sources/Takeout/...` paths are development samples. Substitute your paths as a normal user. Never use `--in-place --apply` on these samples.

### Album A

#### Test run (dry-run)

```bash
python -m photo_date_restore \
  "sources/Takeout/Google フォト/Album A" \
  --output "./test-output/group-photo" \
  --report "./reports/group-photo.csv"
```

When the timezone cannot be determined, `JSON_TIME_MTIME_ONLY` restores only `mtime` and does not change capture-time metadata.

#### Actual run (only when capture in Japan is known)

```bash
python -m photo_date_restore \
  "sources/Takeout/Google フォト/Album A" \
  --output "./test-output/group-photo" \
  --timezone Asia/Tokyo \
  --report "./reports/group-photo-apply.csv" \
  --apply
```

### Album B

```bash
python -m photo_date_restore \
  "sources/Takeout/Google フォト/Album B" \
  --output "./test-output/library-fair" \
  --report "./reports/library-fair.csv"
```

`EXIF_JSON_MATCH_TZ_GPS` means existing metadata and JSON agree with GPS-based timezone evidence; `EXIF_JSON_MATCH_TZ_INFERRED` means they agree using same-directory evidence.

Existing EXIF/XMP capture time is not overwritten here.

### Complete Google Photos tree

First dry run:

```bash
python -m photo_date_restore \
  "sources/Takeout/Google フォト" \
  --output "./test-output/google-photos" \
  --report "./reports/google-photos.csv"
```

Normally do not specify timezone here. Read the report, then decide by album only where capture location is certain.

## 10. `--move-json` (advanced)

`--move-json` is in-place only. It archives JSON rather than deleting it. Its destination must be outside INPUT and outside the repository's `sources/` tree.

### Test run (dry-run)

```bash
python -m photo_date_restore \
  "/path/to/copied-photos" \
  --in-place \
  --move-json "/path/to/json-backup"
```

### Actual run

```bash
python -m photo_date_restore \
  "/path/to/copied-photos" \
  --in-place \
  --move-json "/path/to/json-backup" \
  --apply
```

- Only the uniquely matched sidecar of a fully successful media result is archived. HEIC/HEIF and video with a resolved timezone are eligible when the applicable `mtime` operation succeeds.
- Conflict, `ERROR`, `AMBIGUOUS_JSON`, `JSON_TIME_MTIME_ONLY`, and similar results do not move JSON.
- The archive preserves INPUT-relative paths and creates `_sidecar_index.csv`.
- JSON is not deleted. Rescanning INPUT after archiving uses the v1.3.0 rules for files without JSON.
- A collision is not overwritten and is recorded as `planned_json_action=SKIP_DESTINATION_EXISTS`.

## 11. Common errors

### `photo-date-restore: command not found`

The console script is not on PATH. Run:

```bash
source "$HOME/.venvs/takeout-album-exporter/default/bin/activate"
python -m photo_date_restore --help
```

### `No module named photo_date_restore`

Confirm that you are at the repository root, then install the package:

```bash
python -m pip install -e .
```

### ExifTool not found

On macOS, install and check it:

```bash
brew install exiftool
exiftool -ver
```

### `invalid IANA timezone`

`Asia/Tokoyo` is incorrect. Use:

```text
Asia/Tokyo
```

### No output directory is created

This is normal in a dry run. After reviewing the report, add `--apply` to the same command to create output.

## 12. Safest recommended workflow

1. Preserve the original Google Takeout separately.
2. Move to the repository.
3. Create and activate the external default environment at `$HOME/.venvs/takeout-album-exporter/default`.
4. Check ExifTool.
5. Run `python -m pip install -e .`.
6. Dry run one album.
7. Review the report.
8. If needed, specify timezone only for an album with a known capture location.
9. Create repaired copies with `--output --apply`.
10. Check output media, report, and `mtime`.
11. Expand the scope only after that succeeds.

## v1.3.0 mtime restoration for files without JSON

In normal mode (the default), a trustworthy embedded capture date and sufficient timezone evidence let the tool restore `mtime` for files without a matching JSON sidecar. The tool checks the valid `OffsetTimeOriginal` associated with `EXIF:DateTimeOriginal` first, then a GPS-derived offset, then the requested timezone. If you know the capture timezone, use `--timezone Asia/Tokyo` in the CLI or the `Timezone` field in the GUI. When that setting differs from valid file evidence, the tool uses the file evidence and records `TIMEZONE_ARG_DIFFERS`. These files neither provide nor use sibling timezone evidence. The tool preserves embedded metadata and leaves JSON files in place.

CLI `--strict-json-match` and the GUI checkbox `Require a unique JSON match to change dates` (off by default) require a unique match to valid media JSON for any date change. Copies of files without JSON retain their input `mtime` in strict mode.

| Status | `review_reason` | Result |
| --- | --- | --- |
| `EXIF_TZ_RESOLVED_NO_JSON` | Blank | Restore only `mtime` |
| `NO_JSON` | `TIMEZONE_UNRESOLVED`, `EVIDENCE_CONFLICT`, `DST_AMBIGUOUS`, `DST_NONEXISTENT` | Leave dates as-is and flag for review because the timezone is unknown, conflicting, or affected by a DST overlap or gap |
| `NO_JSON` | `NO_CAPTURE_DATETIME`, `LOW_CONFIDENCE_CAPTURE_DATETIME` | Leave dates as-is because there is no trustworthy capture date |
| `NO_JSON` | `STRICT_JSON_MATCH` | Leave dates as-is because strict mode requires a unique match |

If converting the capture date to UTC falls outside the representable range, the row reports `NO_CAPTURE_DATETIME` with `CAPTURE_DATETIME_OUT_OF_RANGE` in `notes`.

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

Report paths inside INPUT, protected `sources/`, or the `--move-json` destination are rejected, as are existing directories/special files and media or `.json` extensions. Checks resolve symlinks. Paths inside OUTPUT are allowed. The GUI also checks before Start that the report's parent directory exists or can be created. On the CLI, inability to create that directory is reported as a save failure after processing. Existing reports are never silently overwritten: CLI needs `--overwrite-report` or a TTY `[y/N]` prompt; non-interactive unapproved replacement is rejected before processing. GUI asks `Replace existing report?` before Start; No cancels starting. Report-save failure is shown separately, retaining media results without rerunning processing (CLI exit 4). On Cancel, the log says the report contains only processed files with finalized rows.

CLI keeps its existing first line and per-status lines, then adds `results:` counts (changed / planned / not needed / unchanged / error, needs review), plus `notes:` when present. `-v` adds an indented explanation/code line for rows with review reasons or notes. GUI puts result counts, review counts, and a short explanation first using the same shared summary. An unconfirmed JSON-match note is separate from successful date processing.

### Compatibility, appended columns, and exit codes

The new status is `EXIF_TZ_RESOLVED_AMBIGUOUS_JSON`. All existing statuses and existing columns retain their order and meaning. Legacy `json_candidates` keeps its candidate/claim count, `json_photo_taken_time` contains only the uniquely matched JSON time (never an ambiguous candidate), and `new_mtime` still contains a planned value in dry-run. New columns are appended:

| New columns | Values / meaning |
| --- | --- |
| `run_id`, `run_started_at`, `app_version`, `run_mode`, `json_match_mode`, `timezone_arg` | Run ID, UTC start time (Z), version, `DRY_RUN` / `APPLY`, `NORMAL` / `STRICT`, timezone argument |
| `result`, `needs_review`, `review_reason`, `notes`, `explanation` | Result category, `TRUE` / `FALSE`, review code, `;`-joined note codes, English explanation |
| `json_match_state` | `UNIQUE` / `SHARED` / `MULTIPLE_CANDIDATES` / `NONE` / `PARSE_ERROR` |
| `json_candidate_count`, `json_candidate_files`, `json_shared_media_count` | Distinct JSON count, `;`-joined candidate names, sharing media count (one JSON shared by three media is 1 / 3) |
| `candidate_json_compared`, `candidate_json_photo_taken_time`, `candidate_json_difference_seconds` | Informational comparison when there is one ambiguous candidate; never an adopted time source |
| `datetime_consistency` | `MATCH` / `MATCH_WITH_OFFSET` / `OFFSET_POSSIBLE` / `MISMATCH` / `NOT_COMPARABLE` |
| `capture_datetime_utc`, `capture_datetime_basis` | Resolved instant and basis, e.g. `EXIF:DateTimeOriginal+EXPLICIT` or `JSON:photoTakenTime`; blank if unresolved |
| `mtime_basis` | `FILE_EVIDENCE` / `JSON_PHOTO_TAKEN_TIME` / `NONE` |
| `planned_mtime`, `applied_mtime` | Planned value and actual applied value (actual is blank in dry-run) |
| `mtime_result`, `metadata_result`, `json_move_result` | `PLANNED` / `DONE` / `NOT_NEEDED` / `NONE` / `SKIPPED` / `FAILED` |

Review codes are `STRICT_JSON_MATCH` / `NO_CAPTURE_DATETIME` / `LOW_CONFIDENCE_CAPTURE_DATETIME` / `TIMEZONE_UNRESOLVED` / `EVIDENCE_CONFLICT` / `DST_AMBIGUOUS` / `DST_NONEXISTENT` / `JSON_EXIF_CONFLICT` / `NO_DATE`. Note codes are `JSON_MATCH_UNCONFIRMED` / `CANDIDATE_JSON_MISMATCH` / `TIMEZONE_ARG_DIFFERS` / `GPS_NOT_TZ_SHAPED` / `CAPTURE_DATETIME_OUT_OF_RANGE`. With one candidate and unresolved timezone, a timezone-shaped clock difference only reports `OFFSET_POSSIBLE`; it permits no date change. Multiple candidates are not compared.

| Status / operation outcome | `result` | `needs_review` |
| --- | --- | --- |
| `ERROR`, `VERIFY_FAILED` | `ERROR` | `FALSE` |
| `AMBIGUOUS_JSON`, `EXIF_JSON_CONFLICT`, `NO_DATE` | `UNCHANGED` | `TRUE` |
| `NO_CHANGE`, `OK_EXIF` (no operation) | `NOT_NEEDED` | `FALSE` |
| `EXIF_TZ_RESOLVED_NO_JSON` | `PLANNED` / `CHANGED` | `FALSE` |
| `NO_JSON` | `UNCHANGED` | See the v1.3.0 `review_reason` rules |
| `OUTPUT_EXISTS`, `UNSUPPORTED`, `SKIPPED` (no operation) | `UNCHANGED` | `FALSE` |
| `EXIF_TZ_RESOLVED_AMBIGUOUS_JSON`, `EXIF_JSON_MATCH`, `EXIF_JSON_MATCH_TZ_EXPLICIT`, `EXIF_JSON_MATCH_TZ_GPS`, `EXIF_JSON_MATCH_TZ_INFERRED`, `EXIF_JSON_POSSIBLE_TZ`, `JSON_TIME_USED`, `JSON_TIME_MTIME_ONLY` | Any `DONE` → `CHANGED`; otherwise any `PLANNED` → `PLANNED`; otherwise `UNCHANGED` | `FALSE` |

Result depends on operations as well as status. Errors take priority, then `DONE`, `PLANNED`, not needed, unchanged. For example, `OK_EXIF` with a completed/planned JSON archive is `CHANGED` / `PLANNED`. An already correct rerun returns `NO_CHANGE` / `NOT_NEEDED` without unnecessary ExifTool writes.

| CLI exit code | Meaning |
| --- | --- |
| 0 | Normal completion, including ambiguous-but-resolved normal-mode results (previously 1) |
| 1 | Review needed: `AMBIGUOUS_JSON` / `EXIF_JSON_CONFLICT` / `NO_DATE` |
| 2 | `ERROR` / `VERIFY_FAILED` |
| 3 | Invalid arguments or fatal pre-run error, including report path / unapproved overwrite; argparse usage errors change from 2 to 3 |
| 4 | Report save failed after processing; media summary remains available and processing is not repeated |

Priority is report failure 4, media error 2, review 1, then 0. Report preflight errors return 3 before processing.

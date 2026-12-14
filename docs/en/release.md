# Release Procedure

Japanese: [../ja/release.md](../ja/release.md)

This document is for maintainers. End users should use [usage.md](usage.md).

## Mandatory release privacy checks

For both official and test builds, follow the [isolated build procedure](development.md) through the check of the newly built app. In the same shell, check the ZIP and the app extracted into a new empty directory. **Block publication if any check fails, is missing or is inconclusive.** Use a fresh workspace each time and a distinct filename for test builds. Use macOS `ditto` to preserve extended attributes and links.

```bash
archive="$work/Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip"
check="$work/src/scripts/check_release_privacy.py"
ditto -c -k --sequesterRsrc --keepParent "$built" "$archive"
"$py" "$check" "$archive"
verify_dir=$(mktemp -d "$work/verify.XXXXXX")
ditto -x -k "$archive" "$verify_dir"
app="$verify_dir/Photo Date Restore.app"
"$py" "$check" "$app"
```

### Reading the results

- Exit 0 means no errors (review warnings), 1 means publication-blocking ERRORs and 2 means inspection failed. Code 2 takes precedence over 1. Confirm the summary shows at least one embedded ZIP, PKG and PYZ each. Investigate missing coverage, rebuild and repeat all checks.
- `target#1!ZIP#6/…!PKG#2/…` identifies the argument and one-based member positions within each container. App traversal is depth-first in sorted name order. Asterisks and angle brackets mask names and excerpts. Counts are per rule per member. Never put personal values or raw paths in public logs, docs or tests.
- The checker looks for the home path and available Git email anywhere. Missing Git email produces INFO. It flags login names in paths and ignores standalone names to avoid matching public author credits. Repeat `--sensitive TERM` for additional terms. Keep real values out of shell history by using `--sensitive-file PATH` on every check with a private UTF-8 file outside the repository, one term per line.
- ERRORs include project or local `direct_url.json`, editable traces, file URLs, home, temporary and synced paths, sensitive terms, emails in local paths, credentials, absolute or escaping links and development files. Distributions have no need for `.git`, `.codex`, `.claude`, `tests`, `sources`, egg-info, `pyvenv.cfg`, `.DS_Store` or `.env*`.
- `FILE_URL` flags `file:/path`, `file:///path` and host references such as `file://host/share` as ERRORs. The path must start with an ASCII URL character (excluding whitespace, quotes and angle brackets) or a valid multibyte UTF-8 character. This excludes bare schemes and descriptions such as `file:// scheme is supported`.
- WARNINGs cover other emails (such as dependency authors), third-party nonlocal URL metadata, `__MACOSX` and `._*` extended attributes (payloads also scanned), and the image export paths in Tk's known `fileicon.tcl`. The last exception requires an exact SHA-256 match of the upstream file.

### Coverage and limits

The standard-library checker reads local builds without modifying them. It scans names, link targets, contents, nested ZIPs, PyInstaller PKG and PYZ in memory. It checks bytecode filenames as strings. It recognizes UTF-8, percent encoding, JSON escapes and some UTF-16LE. It cannot rule out text in images, unknown compression, obfuscation, data outside its patterns or all extracted extended attributes. Do not use it on untrusted external archives.

## Verify the extracted app

```bash
plutil -extract CFBundleShortVersionString raw "$app/Contents/Info.plist"
plutil -extract CFBundleVersion raw "$app/Contents/Info.plist"
codesign --verify --deep --strict "$app"
codesign -dv --verbose=4 "$app"
file "$app/Contents/MacOS/Photo Date Restore"
```

Check that both versions are `1.4.0`, the signature is ad-hoc and the executable is arm64. Launch the extracted app and check that About also shows `1.4.0`.

Keep only verified ZIPs in `release/` for official builds or `release/test/` for trials. Preserve existing artifacts and keep the workspace until verification finishes. Git ignores `release/` and `dist/`.

Calculate SHA-256 as the primary integrity value and MD5 as a supplementary check, then record them in the GitHub Release notes.

```bash
shasum -a 256 "$archive"
md5 "$archive"
```

Hashes change with each build, so do not embed them in the README or usage guide. The Apple Silicon (arm64) distribution has an ad-hoc signature and has not been notarized by Apple. Attach it to the GitHub Release manually.

## Manual GUI checks before release

Use backed-up working copies and check both languages.

- First launch uses English. Select `日本語` under `Language / 言語` at the top right. Entries, the log and the last result survive switching. Only language survives relaunch.
- Each launch starts in copy mode with Dry run on. Overwriting same-named output files leaves input unchanged. Reject the input folder as output.
- Selecting in-place turns Dry run back on and shows the no-copy notice. Output and overwrite controls are disabled. Their values return in copy mode.
- In-place preview needs no update confirmation. Each apply asks once and shows the entire long Japanese absolute path. Default Cancel, Return, Esc and closing the dialog prevent all processing and report writes.
- Report replacement has a separate prompt. Double-clicking Start launches one run. Language and mode are disabled during processing.
- A direct Google Photos download without JSON changes only file modification times in normal mode with trustworthy capture dates and timezone evidence. A unique Takeout match with timezone evidence can supply missing dates. JSON stays in place. `--move-json` is CLI-only.
- Cancel during in-place apply. Check that completed changes remain, the log says so, and the report contains only finalized rows. Open Source Folder opens the input used for that run.
- The GUI launches and Input / Output folders can be selected.
- Dry run, default-on Verbose output, timezone, output overwrite, and audit report toggles work.
- Verbose output shows each processed file during dry run while internal statuses remain in the report.
- A large directory shows progress from `Reading metadata:` to `Analyzing metadata:`.
- Cancel stops safely at the next batch boundary or after the current file, retaining partial results and the report.
- No popup appears after normal completion or cancellation.
- Verify the strict checkbox (default OFF) and startup log `JSON match mode: normal|strict`.
- Verify `Save detailed report` (default OFF, CSV / JSONL), dry-run report saving, replacement confirmation (No prevents starting), and invalid paths rejected before processing.
- Verify report-save failures are separate from media results and never rerun successful processing.
- About shows the Version, author, MIT License, and Project URL.
- With and without ExifTool, verify either its path or clear installation guidance.
- Dry run creates no output media. Apply creates copy-mode output.
- The app recovers from invalid input, and `Open Output Folder` opens Finder after success.

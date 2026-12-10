# Release Procedure

Japanese: [../ja/release.md](../ja/release.md)

This document is for maintainers. End users should use [usage.md](usage.md).

## Create and verify the distribution ZIP

`dist/` is PyInstaller output and `release/` holds distribution ZIPs; neither is tracked by Git. Build the ZIP from `dist/Photo Date Restore.app` with macOS `ditto`. Do not use `zip`, which can drop extended attributes.

```bash
ditto -c -k --sequesterRsrc --keepParent \
  "dist/Photo Date Restore.app" \
  "release/Photo-Date-Restore-v1.3.0-macOS-Apple-Silicon.zip"
```

Extract it and confirm that the `.app` launches.

```bash
verify_dir=$(mktemp -d "${TMPDIR:-/tmp}/photo-date-restore-test.XXXXXX")
ditto -x -k \
  "release/Photo-Date-Restore-v1.3.0-macOS-Apple-Silicon.zip" \
  "$verify_dir"
```

Check every level of the ZIP and the extracted tree. The first and third checks should return no `.DS_Store` or `._.DS_Store` entries. Review the `__MACOSX` and `._*` entries listed by the second and fourth checks.

```bash
archive="release/Photo-Date-Restore-v1.3.0-macOS-Apple-Silicon.zip"
zipinfo -1 "$archive" | grep -E '(^|/)(\._)?\.DS_Store$'
zipinfo -1 "$archive" | grep -E '(^|/)(__MACOSX(/|$)|\._[^/]+)'
find "$verify_dir" \( -name .DS_Store -o -name ._.DS_Store \)
find "$verify_dir" \( -name __MACOSX -o -name '._*' \)
```

`ditto -c` has no exclude option. If you find `.DS_Store` or its `._.DS_Store` counterpart, delete the `.DS_Store` files from the generated `dist/Photo Date Restore.app`, recreate the ZIP, and check again with an empty extraction directory. Leave the source files intact.

Calculate SHA-256 as the primary integrity value and MD5 as a supplementary check, then record them in the GitHub Release notes.

```bash
shasum -a 256 "release/Photo-Date-Restore-v1.3.0-macOS-Apple-Silicon.zip"
md5 "release/Photo-Date-Restore-v1.3.0-macOS-Apple-Silicon.zip"
```

Hashes change with each build, so do not embed them in the README or usage guide. The Apple Silicon (arm64) distribution is unsigned and not notarized; attach it to the GitHub Release manually.

## Manual GUI checks before release

- The GUI launches and Input / Output folders can be selected.
- Dry run, default-on Verbose output, timezone, output overwrite, and audit report toggles work.
- Verbose output shows each processed file during dry run while internal statuses remain in the report.
- A large directory shows progress from `Reading metadata:` to `Analyzing:`.
- Cancel stops safely at the next batch boundary or after the current file, retaining partial results and the report.
- No popup appears after normal completion or cancellation.
- Verify the strict checkbox (default OFF) and startup log `JSON match mode: normal|strict`.
- Verify `Save detailed report` (default OFF, CSV / JSONL), dry-run report saving, replacement confirmation (No prevents starting), and invalid paths rejected before processing.
- Verify report-save failures are separate from media results and never rerun successful processing.
- About shows the Version, author, MIT License, and Project URL.
- With and without ExifTool, verify either its path or clear installation guidance.
- Dry run creates no output media. Apply creates copy-mode output.
- The app recovers from invalid input, and `Open Output Folder` opens Finder after success.

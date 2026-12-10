"""Audit report writer (CSV / JSONL). Design reference: docs/design.md §15."""
from __future__ import annotations

import csv
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Iterable, List

from .models import Status

REPORT_COLUMNS: List[str] = [
    "file",
    "relative_path",
    "album_name",
    "media_type",
    "file_type",
    "json_sidecar",
    "json_match_tier",
    "json_candidates",
    "existing_datetime",
    "existing_datetime_source",
    "exif_offset",
    "gps_datetime",
    "json_photo_taken_time",
    "json_creation_time",
    "difference_seconds",
    "implied_offset_seconds",
    "selected_datetime",
    "selected_datetime_source",
    "timezone_source",
    "timezone_offset",
    "confidence",
    "planned_metadata_action",
    "planned_mtime_action",
    "planned_json_action",
    "planned_json_destination",
    "status",
    "old_mtime",
    "new_mtime",
    "error",
    "message",
]

REPORT_COLUMNS += [
    "run_id", "run_started_at", "app_version", "run_mode", "json_match_mode", "timezone_arg",
    "result", "needs_review", "review_reason", "notes", "explanation",
    "json_match_state", "json_candidate_count", "json_candidate_files", "json_shared_media_count",
    "candidate_json_compared", "candidate_json_photo_taken_time", "candidate_json_difference_seconds",
    "datetime_consistency", "capture_datetime_utc", "capture_datetime_basis", "mtime_basis",
    "planned_mtime", "applied_mtime", "mtime_result", "metadata_result", "json_move_result",
]


def write_csv(rows: Iterable[dict], path: Path, bom: bool = True) -> None:
    encoding = "utf-8-sig" if bom else "utf-8"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding=encoding) as f:
        writer = csv.DictWriter(f, fieldnames=REPORT_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: ("" if v is None else v) for k, v in row.items()})


def write_jsonl(rows: Iterable[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def write_report(rows: Iterable[dict], path: Path, fmt: str = None, csv_bom: bool = True) -> None:
    rows = list(rows)
    fmt = fmt or ("jsonl" if str(path).endswith(".jsonl") else "csv")
    if fmt == "jsonl":
        write_jsonl(rows, path)
    else:
        write_csv(rows, path, bom=csv_bom)


def summarize(rows: Iterable[dict]) -> dict:
    counts: dict = {}
    for row in rows:
        status = row.get("status", "")
        counts[status] = counts.get(status, 0) + 1
    return counts


def format_progress_line(index: int, row: dict) -> str:
    """One-line progress text shared by the CLI and GUI frontends."""
    name = row.get("relative_path") or row.get("file") or ""
    description = describe_status(row.get("status", ""), row.get("review_reason", ""), row.get("mtime_result", ""))
    return f"[{index}] {name} — {description}"


STATUS_DESCRIPTIONS = {
    Status.EXIF_TZ_RESOLVED_AMBIGUOUS_JSON.value:
        "File date resolved from existing capture date and time zone; JSON match unconfirmed",
    Status.EXIF_TZ_RESOLVED_NO_JSON.value:
        "File date restored from the capture date in the file (no JSON)",
    Status.NO_CHANGE.value: "Already up to date; no change needed",
    Status.OK_EXIF.value: "Kept the existing capture date already in the file",
    Status.EXIF_JSON_MATCH.value: "Existing date matched Google metadata",
    Status.EXIF_JSON_MATCH_TZ_EXPLICIT.value:
        "Existing date matched Google metadata (time zone from the file)",
    Status.EXIF_JSON_MATCH_TZ_GPS.value:
        "Existing date matched Google metadata (time zone from GPS)",
    Status.EXIF_JSON_MATCH_TZ_INFERRED.value:
        "Existing date matched Google metadata (time zone inferred from the album)",
    Status.EXIF_JSON_POSSIBLE_TZ.value:
        "Left unchanged: dates may match, but the time zone is uncertain",
    Status.EXIF_JSON_CONFLICT.value:
        "Skipped: the file date and Google metadata disagree",
    Status.JSON_TIME_USED.value: "Date restored from Google metadata",
    Status.JSON_TIME_MTIME_ONLY.value:
        "File date restored; embedded metadata left unchanged",
    Status.NO_JSON.value: "Left unchanged: no matching JSON",
    Status.NO_DATE.value: "Skipped: no usable date was found",
    Status.AMBIGUOUS_JSON.value: "Skipped: matching Google metadata was ambiguous",
    Status.UNSUPPORTED.value: "Skipped: this file type is not supported",
    Status.VERIFY_FAILED.value: "Failed: the written date could not be verified",
    Status.OUTPUT_EXISTS.value: "Skipped: a file already exists in the output folder",
    Status.SKIPPED.value: "Skipped",
    Status.ERROR.value: "Failed: an error occurred",
}


NO_JSON_DESCRIPTIONS = {
    "STRICT_JSON_MATCH": "Left unchanged: no unique JSON match (strict mode)",
    "NO_CAPTURE_DATETIME": "Left unchanged: no JSON and no usable capture date in the file",
    "LOW_CONFIDENCE_CAPTURE_DATETIME": "Left unchanged: no JSON and only a low-confidence modify date in the file",
    "TIMEZONE_UNRESOLVED": "Left unchanged: no JSON; capture time found but time zone is unknown (set Timezone to restore)",
    "EVIDENCE_CONFLICT": "Left unchanged: no JSON; the file's explicit offset and GPS evidence disagree",
    "DST_AMBIGUOUS": "Left unchanged: no JSON; the local time occurs twice during the DST transition",
    "DST_NONEXISTENT": "Left unchanged: no JSON; the local time does not exist during the DST transition",
}


def describe_status(status: str, review_reason: str = "", mtime_result: str = "") -> str:
    """Human-readable text for a status. Unknown values fall back to the raw code."""
    if status == Status.NO_JSON.value and review_reason in NO_JSON_DESCRIPTIONS:
        return NO_JSON_DESCRIPTIONS[review_reason]
    if status == Status.EXIF_TZ_RESOLVED_NO_JSON.value and mtime_result == "PLANNED":
        return "Would restore the file date from the capture date in the file (no JSON)"
    return STATUS_DESCRIPTIONS.get(status, status or "")


def validate_report_path(path: Path, opts) -> Path:
    """Read-only preflight; resolve symlinks before checking protected roots."""
    from .pipeline import MEDIA_EXTENSIONS_ALL, PROTECTED_SOURCES_ROOT

    path = Path(path)
    resolved = path.resolve(strict=False)
    roots = [(opts.input, "INPUT"), (PROTECTED_SOURCES_ROOT, "sources/")]
    if opts.move_json is not None:
        roots.append((opts.move_json, "--move-json destination"))
    for root, label in roots:
        root = root.resolve()
        if resolved == root or root in resolved.parents:
            raise ValueError(f"report path must be outside {label}")
    if resolved.exists() and (resolved.is_dir() or not resolved.is_file()):
        raise ValueError("report path must be a regular file, not a directory or special file")
    if path.suffix.lower() in MEDIA_EXTENSIONS_ALL | {".json"} or resolved.suffix.lower() in MEDIA_EXTENSIONS_ALL | {".json"}:
        raise ValueError("report path must not have a media or .json extension")
    return resolved


def save_report(rows, path: Path, fmt: str = None, csv_bom: bool = True, overwrite: bool = False) -> None:
    """Save exclusively, or atomically replace an explicitly approved report."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fmt = fmt or ("jsonl" if str(path).endswith(".jsonl") else "csv")
    # Use the existing serializers in a private temporary file. An exclusive
    # destination open protects against a file appearing after preflight.
    temporary = None
    created = False
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".report-", delete=False) as stream:
            temporary = Path(stream.name)
        write_report(rows, temporary, fmt=fmt, csv_bom=csv_bom)
        if overwrite:
            os.replace(temporary, path)
        else:
            with path.open("xb") as dest:
                created = True
                with temporary.open("rb") as source:
                    shutil.copyfileobj(source, dest)
        created = False
    except Exception:
        if created:
            path.unlink()
        raise
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def summary_lines(rows, apply: bool) -> List[str]:
    """Status-compatible summary plus independent result/review/note counts."""
    rows = list(rows)
    counts = summarize(rows)
    lines = [f"processed {len(rows)} files" + ("" if apply else " (dry-run)")]
    lines.extend(f"  {status}: {count}" for status, count in sorted(counts.items()))
    lines.append("results:")
    for result in ("CHANGED", "PLANNED", "NOT_NEEDED", "UNCHANGED", "ERROR"):
        lines.append(f"  {result.lower().replace('_', ' ')}: {sum(row.get('result') == result for row in rows)}")
    lines.append(f"  needs review: {sum(row.get('needs_review') == 'TRUE' for row in rows)}")
    notes = {}
    for row in rows:
        for note in set(filter(None, row.get("notes", "").split(";"))):
            notes[note] = notes.get(note, 0) + 1
    if notes:
        lines.append("notes:")
        lines.extend(f"  {note}: {count}" for note, count in sorted(notes.items()))
    return lines

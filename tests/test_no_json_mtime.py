"""Regression coverage for mtime restoration without an accepted sidecar."""
import csv
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from photo_date_restore import cli, pipeline
from photo_date_restore.gui import support
from photo_date_restore.metaread import parse_offset
from photo_date_restore.pipeline import Options, run
from photo_date_restore.report import format_progress_line

CAPTURE = "2020:01:01 09:00:00"
EXPECTED_UTC = "2020-01-01T00:00:00+00:00"
EXPECTED_NS = 1577836800000000000
ORIGINAL_NS = 1672531200123456789
RESOLVED = "EXIF_TZ_RESOLVED_NO_JSON"
EXPLICIT_TAGS = {"EXIF:DateTimeOriginal": CAPTURE, "EXIF:OffsetTimeOriginal": "+09:00"}


@pytest.fixture
def media(tmp_path, monkeypatch):
    root = tmp_path / "input"
    output = tmp_path / "output"
    tags = {}

    def add(name, extra_tags):
        path = root / "album" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"synthetic media")
        os.utime(path, ns=(ORIGINAL_NS, ORIGINAL_NS))
        tags[str(path)] = {"File:FileType": "JPEG", **extra_tags}
        return path

    def forbidden_write(*args, **kwargs):
        pytest.fail("sidecar-free runs must never write embedded metadata")

    monkeypatch.setattr(pipeline.et, "read_tags_batch", lambda paths, **kwargs: {
        str(path): tags[str(path)] for path in paths
    })
    monkeypatch.setattr(pipeline, "write_media_datetime", forbidden_write)
    monkeypatch.setattr(pipeline.et, "write_tags", forbidden_write)
    return SimpleNamespace(root=root, output=output, add=add)


def add_sidecar(path, title=None, suffix=".json", timestamp="1577836800"):
    sidecar = path.with_name(path.name + suffix)
    sidecar.write_text(json.dumps({
        "title": title or path.name, "photoTakenTime": {"timestamp": timestamp},
    }), encoding="utf-8")
    return sidecar


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_offset_minutes_out_of_range():
    assert parse_offset("+08:60") is None


@pytest.mark.parametrize("zone,gps,source", [
    (None, None, "NONE"),
    ("Asia/Tokyo", None, "CLI"),
    (None, "2020:01:01 01:00:00Z", "GPS"),
])
def test_invalid_explicit_offset_falls_back(media, zone, gps, source):
    tags = {"EXIF:DateTimeOriginal": CAPTURE}
    if gps:
        tags["Composite:GPSDateTime"] = gps
    control = media.add("no-offset.jpg", tags)
    invalid = media.add("invalid-offset.jpg", {**tags, "EXIF:OffsetTimeOriginal": "+08:60"})
    rows = {Path(row["file"]).name: row for row in run(
        Options(media.root, output=media.output, timezone=zone, apply=True),
    )}
    row = rows[invalid.name]
    assert row["status"] == ("NO_JSON" if source == "NONE" else RESOLVED)
    assert row["review_reason"] == ("TIMEZONE_UNRESOLVED" if source == "NONE" else "")
    assert row["timezone_source"] == source
    for field in ("status", "review_reason", "timezone_source", "planned_mtime", "notes"):
        assert row[field] == rows[control.name][field]
    target = media.output / invalid.relative_to(media.root)
    assert invalid.stat().st_mtime_ns == ORIGINAL_NS
    expected_ns = {"NONE": ORIGINAL_NS, "CLI": EXPECTED_NS, "GPS": EXPECTED_NS + 3600 * 10**9}
    assert target.stat().st_mtime_ns == expected_ns[source]


@pytest.mark.parametrize("capture,offset,zone,ambiguous", [
    ("0001:01:01 00:00:00", "+09:00", None, False),
    ("9999:12:31 23:59:59", "-08:00", None, True),
    ("0001:01:01 00:00:00", None, "Asia/Tokyo", False),
])
def test_unrepresentable_capture_instant_does_not_stop_copy(media, capture, offset, zone, ambiguous):
    tags = {"EXIF:DateTimeOriginal": capture}
    if offset:
        tags["EXIF:OffsetTimeOriginal"] = offset
    boundary = media.add("a-boundary.jpg", tags)
    ordinary = media.add("z-ordinary.jpg", EXPLICIT_TAGS)
    if ambiguous:
        add_sidecar(boundary)
        add_sidecar(boundary, suffix=".supplemental-metadata.json")

    opts = Options(media.root, output=media.output, timezone=zone)
    for apply in (False, True):
        opts.apply = apply
        rows = {Path(row["file"]).name: row for row in run(opts)}
        row = rows[boundary.name]
        assert row["status"] == ("AMBIGUOUS_JSON" if ambiguous else "NO_JSON")
        assert row["result"] == "UNCHANGED"
        assert row["review_reason"] == "NO_CAPTURE_DATETIME"
        assert row["notes"] == "CAPTURE_DATETIME_OUT_OF_RANGE"
        assert row["timezone_source"] == "NONE"
        assert row["capture_datetime_utc"] == row["planned_mtime"] == ""
        assert row["planned_mtime_action"] == "NONE"
        assert rows[ordinary.name]["status"] == RESOLVED
        assert rows[ordinary.name]["result"] == ("CHANGED" if apply else "PLANNED")
        assert boundary.stat().st_mtime_ns == ordinary.stat().st_mtime_ns == ORIGINAL_NS
        assert media.output.exists() == apply
        if apply:
            boundary_copy = media.output / boundary.relative_to(media.root)
            assert sha256(boundary_copy) == sha256(boundary)
            assert boundary_copy.stat().st_mtime_ns == ORIGINAL_NS
            assert (media.output / ordinary.relative_to(media.root)).stat().st_mtime_ns == EXPECTED_NS


@pytest.mark.parametrize("strict", [False, True])
def test_explicit_copy_dry_run_and_apply(media, strict):
    path = media.add("image.jpg", EXPLICIT_TAGS)
    digest = sha256(path)
    opts = Options(media.root, output=media.output, strict_json_match=strict)
    [plan] = run(opts)
    assert not media.output.exists()
    assert path.stat().st_mtime_ns == ORIGINAL_NS
    assert plan["status"] == ("NO_JSON" if strict else RESOLVED)
    assert plan["result"] == ("UNCHANGED" if strict else "PLANNED")
    assert plan["review_reason"] == ("STRICT_JSON_MATCH" if strict else "")
    assert plan["planned_mtime"] == ("" if strict else EXPECTED_UTC)
    assert plan["needs_review"] == "FALSE"

    opts.apply = True
    [row] = run(opts)
    target = media.output / path.relative_to(media.root)
    assert row["status"] == plan["status"]
    assert row["json_match_state"] == "NONE"
    assert row["capture_datetime_basis"] == ("" if strict else "EXIF:DateTimeOriginal+EXPLICIT")
    assert row["capture_datetime_utc"] == ("" if strict else EXPECTED_UTC)
    assert row["mtime_basis"] == ("NONE" if strict else "FILE_EVIDENCE")
    assert row["planned_metadata_action"] == row["metadata_result"] == "NONE"
    assert row["planned_json_action"] == "NONE"
    assert row["result"] == ("UNCHANGED" if strict else "CHANGED")
    assert sha256(target) == sha256(path) == digest
    assert path.stat().st_mtime_ns == ORIGINAL_NS
    assert target.stat().st_mtime_ns == (ORIGINAL_NS if strict else EXPECTED_NS)
    assert not list(media.output.rglob("*_original"))


@pytest.mark.parametrize("tags,zone,source,reason,review,log", [
    ({"EXIF:DateTimeOriginal": CAPTURE, "Composite:GPSDateTime": "2020:01:01 00:00:00Z"},
     None, "GPS", "", "FALSE", "Would restore"),
    ({**EXPLICIT_TAGS, "Composite:GPSDateTime": "2020:01:01 01:00:00Z"},
     "Asia/Tokyo", "NONE", "EVIDENCE_CONFLICT", "TRUE", "disagree"),
    ({"EXIF:DateTimeOriginal": CAPTURE, "EXIF:OffsetTime": "+09:00"},
     None, "NONE", "TIMEZONE_UNRESOLVED", "TRUE", "time zone is unknown"),
    ({"EXIF:DateTimeOriginal": CAPTURE}, "Asia/Tokyo", "CLI", "", "FALSE", "Would restore"),
    (EXPLICIT_TAGS, "UTC", "EXPLICIT", "", "FALSE", "Would restore"),
    ({"EXIF:DateTimeOriginal": "2020:03:08 02:30:00"},
     "America/New_York", "NONE", "DST_NONEXISTENT", "TRUE", "does not exist"),
    ({"EXIF:DateTimeOriginal": "2020:11:01 01:30:00"},
     "America/New_York", "NONE", "DST_AMBIGUOUS", "TRUE", "occurs twice"),
    ({"EXIF:ModifyDate": CAPTURE}, "Asia/Tokyo", "NONE", "LOW_CONFIDENCE_CAPTURE_DATETIME", "FALSE", "low-confidence"),
    ({"XMP:MetadataDate": CAPTURE}, "Asia/Tokyo", "NONE", "NO_CAPTURE_DATETIME", "FALSE", "no usable capture date"),
    ({"QuickTime:CreateDate": CAPTURE, "Composite:SubSecDateTimeOriginal": CAPTURE},
     "Asia/Tokyo", "NONE", "NO_CAPTURE_DATETIME", "FALSE", "no usable capture date"),
])
def test_file_evidence_and_review(media, tags, zone, source, reason, review, log):
    media.add("image.jpg", tags)
    [row] = run(Options(media.root, output=media.output, timezone=zone))
    assert row["status"] == ("NO_JSON" if reason else RESOLVED)
    assert row["timezone_source"] == source
    assert row["review_reason"] == reason
    assert row["needs_review"] == review
    assert row["planned_mtime"] == ("" if reason else EXPECTED_UTC)
    assert row["notes"] == ("TIMEZONE_ARG_DIFFERS" if source == "EXPLICIT" else "")
    assert log in format_progress_line(1, row) and log in row["explanation"]


@pytest.mark.parametrize("unique_count", [0, 3])
def test_missing_json_neither_feeds_nor_uses_siblings(media, unique_count):
    for i in range(3):
        media.add(f"unmatched{i}.jpg", EXPLICIT_TAGS)
    for i in range(unique_count):
        add_sidecar(media.add(f"witness{i}.jpg", EXPLICIT_TAGS))
    unresolved = media.add("unresolved.jpg", {"EXIF:DateTimeOriginal": CAPTURE})
    unique = media.add("unique.jpg", {})
    add_sidecar(unique)

    rows = {Path(row["file"]).name: row for row in run(Options(media.root, output=media.output))}
    assert rows[unresolved.name]["review_reason"] == "TIMEZONE_UNRESOLVED"
    assert rows[unresolved.name]["timezone_source"] == "NONE"
    assert all(rows[f"unmatched{i}.jpg"]["status"] == RESOLVED for i in range(3))
    assert rows[unique.name]["status"] == ("JSON_TIME_USED" if unique_count else "JSON_TIME_MTIME_ONLY")
    assert rows[unique.name]["timezone_source"] == ("INFERRED" if unique_count else "NONE")


@pytest.mark.parametrize("strict", [False, True])
def test_matcher_boundaries(media, strict):
    ambiguous = media.add("ambiguous.jpg", EXPLICIT_TAGS)
    add_sidecar(ambiguous)
    add_sidecar(ambiguous, suffix=".supplemental-metadata.json")
    broken = media.add("broken.jpg", EXPLICIT_TAGS)
    broken.with_suffix(".jpg.json").write_text("{broken", encoding="utf-8")
    weak = media.add("weak.jpg", EXPLICIT_TAGS)
    sidecar = add_sidecar(weak.with_name("WEAK.JPG"), title="unrelated.jpg", timestamp="1609459200")

    rows = {Path(row["file"]).name: row for row in run(Options(media.root, output=media.output,
                                                               strict_json_match=strict))}
    assert rows[ambiguous.name]["status"] == ("AMBIGUOUS_JSON" if strict else "EXIF_TZ_RESOLVED_AMBIGUOUS_JSON")
    assert rows[broken.name]["status"] == "ERROR"
    assert rows[broken.name]["message"] == "SIDECAR_PARSE_ERROR"
    assert "Failed:" in format_progress_line(1, rows[broken.name])
    assert rows[weak.name]["status"] == ("NO_JSON" if strict else RESOLVED)
    assert rows[weak.name]["json_match_state"] == "NONE"
    assert rows[weak.name]["planned_mtime"] == ("" if strict else EXPECTED_UTC)
    assert sidecar.exists()


def test_copy_collision_and_overwrite(media):
    path = media.add("image.jpg", EXPLICIT_TAGS)
    target = media.output / path.relative_to(media.root)
    target.parent.mkdir(parents=True)
    target.write_bytes(b"pre-existing output")
    os.utime(target, ns=(ORIGINAL_NS, ORIGINAL_NS))
    opts = Options(media.root, output=media.output, apply=True)
    [blocked] = run(opts)
    assert blocked["status"] == "OUTPUT_EXISTS"
    assert target.read_bytes() == b"pre-existing output"
    assert target.stat().st_mtime_ns == ORIGINAL_NS

    opts.overwrite_output = True
    [overwritten] = run(opts)
    assert overwritten["status"] == RESOLVED
    assert sha256(target) == sha256(path)
    assert target.stat().st_mtime_ns == EXPECTED_NS
    opts.overwrite_output = False
    [repeat] = run(opts)
    assert repeat["status"] == "NO_CHANGE"
    assert repeat["mtime_result"] == "NOT_NEEDED"


@pytest.mark.parametrize("strict", [False, True])
def test_in_place_only_changes_mtime_after_apply(media, tmp_path, strict):
    path = media.add("image.jpg", EXPLICIT_TAGS)
    digest = sha256(path)
    vault = tmp_path / "vault"
    opts = Options(media.root, in_place=True, move_json=vault, strict_json_match=strict)
    run(opts)
    assert path.stat().st_mtime_ns == ORIGINAL_NS
    opts.apply = True
    [row] = run(opts)
    assert row["status"] == ("NO_JSON" if strict else RESOLVED)
    assert sha256(path) == digest
    assert path.stat().st_mtime_ns == (ORIGINAL_NS if strict else EXPECTED_NS)
    assert not vault.exists()
    assert not list(media.root.rglob("*_original"))
    [repeat] = run(opts)
    assert repeat["status"] == ("NO_JSON" if strict else "NO_CHANGE")


def test_mtime_failure_stays_error(media, monkeypatch):
    path = media.add("image.jpg", EXPLICIT_TAGS)

    def fail(*args):
        raise OSError("unable to set mtime")

    monkeypatch.setattr(pipeline.fsdates, "set_mtime", fail)
    [row] = run(Options(media.root, in_place=True, apply=True))
    assert row["status"] == row["result"] == "ERROR"
    assert row["mtime_result"] == "FAILED"
    assert not row["applied_mtime"]
    assert path.stat().st_mtime_ns == ORIGINAL_NS


@pytest.mark.parametrize("strict", [False, True])
def test_cli_gui_options_and_reports(media, tmp_path, monkeypatch, capsys, strict):
    media.add("image.jpg", {"EXIF:DateTimeOriginal": CAPTURE})
    media.add("no-date.jpg", {})
    settings = support.GuiSettings(input_dir=str(media.root), output_dir=str(media.output),
                                   timezone=" Asia/Tokyo ", strict_json_match=strict)
    gui_rows = run(support.build_options(settings, "exiftool"))
    monkeypatch.setattr(cli.et, "find_exiftool", lambda _: "exiftool")
    args = [str(media.root), "-o", str(media.output), "--timezone", "Asia/Tokyo", "-v"]
    if strict:
        args.append("--strict-json-match")
    paths = [tmp_path / "report.csv", tmp_path / "report.jsonl"]
    for path in paths:
        assert cli.main(args + ["--report", str(path)]) == 0
        log = capsys.readouterr().out
        assert ("no unique JSON match (strict mode)" if strict else "Would restore") in log
        assert ("unchanged: 2" if strict else "planned: 1") in log
        assert "needs review: 0" in log
    with paths[0].open(encoding="utf-8-sig", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))
    jsonl_rows = [json.loads(line) for line in paths[1].read_text(encoding="utf-8").splitlines()]
    assert len(csv_rows) == len(jsonl_rows) == len(gui_rows) == 2
    for csv_row, jsonl_row, gui_row in zip(csv_rows, jsonl_rows, gui_rows):
        assert set(csv_row) == set(jsonl_row) == set(gui_row)
        for key in ("status", "review_reason", "timezone_source", "timezone_arg", "planned_mtime", "explanation"):
            assert csv_row[key] == jsonl_row[key] == gui_row[key]

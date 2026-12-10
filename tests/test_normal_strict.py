"""Normal/strict decisions must keep ambiguous JSON out of all write evidence."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from photo_date_restore import pipeline
from photo_date_restore.decide import decide, decide_ambiguous
from photo_date_restore.models import DateCandidate, SidecarInfo, Status
from photo_date_restore.pipeline import Options, run
from photo_date_restore.sidecar import make_candidate, match_all
from conftest import requires_exiftool, requires_real_samples

UTC = timezone.utc
TAKEN = datetime(2020, 1, 1, tzinfo=UTC)
RESOLVED = Status.EXIF_TZ_RESOLVED_AMBIGUOUS_JSON.value


def decision(local=datetime(2020, 1, 1, 9), tag="EXIF:DateTimeOriginal", **kwargs):
    existing = DateCandidate(local, tag) if local else None
    candidates = [SidecarInfo("candidate.json", "image.jpg", TAKEN, None)]
    return decide_ambiguous(existing, candidates, **kwargs)


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("evidence,source", [
    ({"explicit_offset_seconds": 32400}, "EXPLICIT"),
    ({"gps_utc": TAKEN}, "GPS"),
    ({"timezone_name": "Asia/Tokyo"}, "CLI"),
    ({"sibling_offset_seconds": 32400, "sibling_count": 3}, "INFERRED"),
])
def test_file_evidence_resolves_without_json_ownership(strict, evidence, source):
    d = decision(strict=strict, **evidence)
    assert d.timezone_source.value == source
    assert d.capture_datetime_utc == TAKEN
    assert d.datetime_consistency == "MATCH_WITH_OFFSET"
    assert d.candidate_json_difference_seconds == 0
    assert d.planned_metadata_action == "NONE"
    assert d.status.value == ("AMBIGUOUS_JSON" if strict else RESOLVED)
    assert d.planned_mtime_action == ("NONE" if strict else "SET")
    assert d.review_reason == ("STRICT_JSON_MATCH" if strict else "")


@pytest.mark.parametrize("local,reason,offset", [
    (datetime(2021, 11, 7, 1, 30), "DST_AMBIGUOUS", None),
    (datetime(2021, 3, 14, 2, 30), "DST_NONEXISTENT", None),
    (datetime(2021, 7, 1, 12), "", -14400),
    (datetime(2021, 1, 1, 12), "", -18000),
])
def test_dst_uses_wall_clock_roundtrip(local, reason, offset):
    d = decision(local, timezone_name="America/New_York")
    assert d.review_reason == reason
    assert d.timezone_offset_seconds == offset
    assert d.planned_mtime_action == ("NONE" if reason else "SET")
    if offset is not None:
        assert d.mtime_datetime.timestamp() == local.replace(tzinfo=UTC).timestamp() - offset


@pytest.mark.parametrize("name,local", [
    ("UTC", datetime(2020, 1, 1, 9)),
    ("America/New_York", datetime(2021, 11, 7, 1, 30)),
    ("America/New_York", datetime(2021, 3, 14, 2, 30)),
])
def test_stronger_evidence_survives_timezone_argument_disagreement(name, local):
    d = decision(local, explicit_offset_seconds=32400, timezone_name=name)
    assert d.status.value == RESOLVED
    assert d.timezone_source.value == "EXPLICIT"
    assert "TIMEZONE_ARG_DIFFERS" in d.notes


def test_conflicting_own_evidence_cannot_be_overridden():
    d = decision(explicit_offset_seconds=28800, gps_utc=TAKEN, timezone_name="Asia/Tokyo")
    assert d.review_reason == "EVIDENCE_CONFLICT"
    assert d.planned_mtime_action == "NONE"
    assert d.capture_datetime_utc is None


def test_unshaped_gps_is_note_and_cli_can_resolve():
    d = decision(gps_utc=datetime(2020, 1, 1, 0, 5, tzinfo=UTC), timezone_name="Asia/Tokyo")
    assert d.timezone_source.value == "CLI"
    assert "GPS_NOT_TZ_SHAPED" in d.notes


@pytest.mark.parametrize("tag", ["EXIF:CreateDate", "XMP:DateCreated", "EXIF:ModifyDate"])
def test_offset_time_original_does_not_belong_to_other_tag(tag):
    d = decision(tag=tag, explicit_offset_seconds=32400)
    assert d.review_reason == ("LOW_CONFIDENCE_CAPTURE_DATETIME" if tag == "EXIF:ModifyDate" else "TIMEZONE_UNRESOLVED")
    assert d.capture_datetime_utc is None


@pytest.mark.parametrize("local", [datetime(2020, 1, 1, 9), datetime(2020, 1, 1)])
def test_clock_delta_even_equality_is_never_timezone_evidence(local):
    d = decision(local)
    assert d.datetime_consistency == "OFFSET_POSSIBLE"
    assert d.review_reason == "TIMEZONE_UNRESOLVED"
    assert d.planned_mtime_action == "NONE"


@pytest.mark.parametrize("strict", [False, True])
def test_no_capture_does_not_adopt_ambiguous_json(strict):
    d = decision(None, strict=strict, timezone_name="Asia/Tokyo")
    assert d.review_reason == ("STRICT_JSON_MATCH" if strict else "NO_CAPTURE_DATETIME")
    assert d.status == Status.AMBIGUOUS_JSON
    assert d.planned_mtime_action == "NONE"


def test_candidate_mismatch_is_only_informational():
    d = decision(datetime(2020, 1, 2, 9), explicit_offset_seconds=32400)
    assert d.mtime_datetime == datetime(2020, 1, 2, tzinfo=UTC)
    assert d.candidate_json_difference_seconds == 86400
    assert d.datetime_consistency == "MISMATCH"
    assert "CANDIDATE_JSON_MISMATCH" in d.notes
    assert d.status.value == RESOLVED


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("apply", [False, True])
def test_shared_modify_date_is_never_used_for_capture_or_mtime(shared, strict, apply):
    root, _, tags, _ = shared
    tags.pop("EXIF:DateTimeOriginal")
    tags["EXIF:ModifyDate"] = "2020:01:01 09:00:00"
    tags["EXIF:OffsetTimeOriginal"] = "+09:00"

    rows = run(Options(root, in_place=True, apply=apply, strict_json_match=strict, timezone="Asia/Tokyo"))

    assert all(row["status"] == "AMBIGUOUS_JSON" for row in rows)
    assert all(row["review_reason"] == ("STRICT_JSON_MATCH" if strict else "LOW_CONFIDENCE_CAPTURE_DATETIME") for row in rows)
    assert all(row["capture_datetime_utc"] == "" and row["planned_mtime"] == "" for row in rows)
    assert all(row["planned_mtime_action"] == "NONE" and row["mtime_result"] == "NONE" for row in rows)
    assert all("Only a low-confidence modify date is available" in row["explanation"] for row in rows)


def test_unique_match_modify_date_behavior_is_unchanged():
    sidecar = SidecarInfo("unique.json", "image.jpg", TAKEN, None)
    d = decide(DateCandidate(datetime(2020, 1, 1, 9), "EXIF:ModifyDate"), sidecar,
               explicit_offset_seconds=32400)
    assert d.status == Status.EXIF_JSON_MATCH_TZ_EXPLICIT
    assert d.planned_mtime_action == "SET" and d.mtime_datetime == TAKEN


def test_matching_counts_keep_legacy_semantics():
    candidate = make_candidate("one", "image.jpg.json", "image.jpg")
    matched = match_all(["image.jpg", "image(1).jpg", "image(2).jpg", "absent.jpg"], [candidate])
    for name in ("image.jpg", "image(1).jpg", "image(2).jpg"):
        outcome = matched[name]
        assert outcome.candidate_refs == ["one"]
        assert outcome.candidate_count == 3  # legacy column counts the claimants
        assert outcome.shared_media_count == 3
        assert outcome.sidecar_ref is None
    assert matched["absent.jpg"].candidate_refs == []
    assert matched["absent.jpg"].shared_media_count == 0
    other = make_candidate("two", "image.jpg.supplemental-metadata.json", "image.jpg")
    outcome = match_all(["image.jpg"], [candidate, other])["image.jpg"]
    assert outcome.candidate_refs == ["one", "two"]
    assert outcome.shared_media_count == 0
    outcome = match_all(["image.jpg"], [candidate])["image.jpg"]
    assert outcome.candidate_refs == ["one"] and outcome.shared_media_count == 1


@pytest.fixture
def shared(tmp_path, monkeypatch):
    root = tmp_path / "input"
    root.mkdir()
    for name in ("image.jpg", "image(1).jpg", "image(2).jpg"):
        (root / name).write_bytes(b"original-media")
    sidecar = root / "image.jpg.json"
    sidecar.write_text(json.dumps({"title": "image.jpg", "photoTakenTime": {"timestamp": str(int(TAKEN.timestamp()))}}))
    tags = {"File:FileType": "JPEG", "EXIF:DateTimeOriginal": "2020:01:02 09:00:00", "EXIF:OffsetTimeOriginal": "+09:00"}
    monkeypatch.setattr(pipeline.et, "read_tags_batch", lambda paths, **kw: {str(p): dict(tags) for p in paths})
    writes = []
    def forbidden_write(*args, **kwargs):
        writes.append(args)
        raise AssertionError("ambiguous media must never write metadata")
    monkeypatch.setattr(pipeline, "write_media_datetime", forbidden_write)
    return root, sidecar, tags, writes


def snapshot(root):
    return {str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("apply", [False, True])
@pytest.mark.parametrize("copy", [False, True])
def test_modes_copy_apply_and_idempotency(shared, tmp_path, strict, apply, copy):
    root, sidecar, tags, writes = shared
    before = snapshot(root)
    vault = tmp_path / "vault"
    output = tmp_path / "output" if copy else None
    opts = Options(input=root, output=output, in_place=not copy, apply=apply,
                   strict_json_match=strict, move_json=None if copy else vault)
    rows = run(opts)
    assert len(rows) == 3
    assert len({r["run_id"] for r in rows}) == 1
    assert all(r["run_started_at"].endswith("Z") for r in rows)
    for r in rows:
        assert r["json_match_state"] == "SHARED"
        assert r["json_candidate_count"] == 1 and r["json_shared_media_count"] == 3
        assert r["json_candidates"] == 3
        assert r["json_photo_taken_time"] == r["json_sidecar"] == r["difference_seconds"] == ""
        assert r["metadata_result"] == "NONE"
        assert r["json_match_mode"] == ("STRICT" if strict else "NORMAL")
        assert r["run_mode"] == ("APPLY" if apply else "DRY_RUN")
        assert r["status"] == ("AMBIGUOUS_JSON" if strict else RESOLVED)
        assert r["result"] == ("UNCHANGED" if strict else "CHANGED" if apply else "PLANNED")
        assert r["needs_review"] == ("TRUE" if strict else "FALSE")
        assert r["planned_mtime"] == ("" if strict else "2020-01-02T00:00:00+00:00")
        assert bool(r["applied_mtime"]) == (apply and not strict)
        assert r["planned_json_action"] == ("NONE" if copy else "SKIP_STATUS")
    assert sidecar.exists() and not vault.exists() and not writes
    if copy or not apply or strict:
        assert snapshot(root) == before
    if not apply:
        assert output is None or not output.exists()
    if apply and not strict:
        target = output or root
        assert all(p.stat().st_mtime == datetime(2020, 1, 2, tzinfo=UTC).timestamp() for p in target.glob("*.jpg"))
        rows2 = run(opts)
        assert {r["status"] for r in rows2} == {"NO_CHANGE"}
        assert {r["result"] for r in rows2} == {"NOT_NEEDED"}
        assert all(not r["applied_mtime"] for r in rows2)
        assert sidecar.exists() and not vault.exists() and not writes


@pytest.mark.parametrize("strict", [False, True])
def test_shared_without_capture_never_changes(shared, strict):
    root, _, tags, _ = shared
    tags.pop("EXIF:DateTimeOriginal")
    before = snapshot(root)
    rows = run(Options(root, in_place=True, apply=True, strict_json_match=strict))
    assert {r["status"] for r in rows} == {"AMBIGUOUS_JSON"}
    assert snapshot(root) == before


@pytest.mark.parametrize("strict", [False, True])
def test_shared_cannot_feed_sibling_inference(shared, strict):
    root, _, tags, _ = shared
    tags["EXIF:DateTimeOriginal"] = "2020:01:01 09:00:00"
    fourth = root / "fourth.jpg"
    fourth.write_bytes(b"fourth")
    fourth.with_suffix(".jpg.json").write_text(json.dumps({"title": fourth.name, "photoTakenTime": {"timestamp": "1577836800"}}))
    original = pipeline.et.read_tags_batch
    def read(paths, **kwargs):
        results = original(paths, **kwargs)
        for path in paths:
            if path.name == "fourth.jpg":
                results[str(path)] = {"File:FileType": "JPEG"}
        return results
    # Use monkeypatch through a context so no global state leaks.
    from unittest.mock import patch
    with patch.object(pipeline.et, "read_tags_batch", read):
        rows = run(Options(root, in_place=True, strict_json_match=strict))
    row = next(r for r in rows if Path(r["file"]).name == fourth.name)
    assert row["status"] == "JSON_TIME_MTIME_ONLY"
    assert row["planned_metadata_action"] == "SKIP_TIMEZONE_REQUIRED"


def test_ambiguous_can_consume_three_safe_unique_siblings(shared, monkeypatch):
    root, _, tags, _ = shared
    tags["EXIF:DateTimeOriginal"] = "2020:01:01 09:00:00"
    tags.pop("EXIF:OffsetTimeOriginal")
    for i in range(3):
        path = root / f"safe{i}.jpg"
        path.write_bytes(b"safe")
        path.with_suffix(".jpg.json").write_text(json.dumps({"title": path.name, "photoTakenTime": {"timestamp": "1577836800"}}))
    original = pipeline.et.read_tags_batch
    def read(paths, **kwargs):
        results = original(paths, **kwargs)
        for path in paths:
            if path.name.startswith("safe"):
                results[str(path)]["EXIF:OffsetTimeOriginal"] = "+09:00"
        return results
    monkeypatch.setattr(pipeline.et, "read_tags_batch", read)
    rows = run(Options(root, in_place=True, timezone="UTC"))
    ambiguous = [r for r in rows if r["json_match_state"] == "SHARED"]
    assert len(ambiguous) == 3
    assert {r["timezone_source"] for r in ambiguous} == {"INFERRED"}
    assert {r["status"] for r in ambiguous} == {RESOLVED}
    assert all("TIMEZONE_ARG_DIFFERS" in r["notes"] for r in ambiguous)
    assert all(r["explanation"].startswith("Would update the file date") for r in ambiguous)


def test_multiple_candidates_and_none_reported_separately(shared):
    root, sidecar, _, _ = shared
    sidecar.with_name("image.jpg.supplemental-metadata.json").write_bytes(sidecar.read_bytes())
    (root / "absent.jpg").write_bytes(b"absent")
    rows = run(Options(root, in_place=True))
    assert len(rows) == 4
    for row in rows:
        if Path(row["file"]).name == "absent.jpg":
            assert row["json_match_state"] == "NONE" and row["json_candidate_count"] == 0
        else:
            assert row["json_match_state"] == "MULTIPLE_CANDIDATES"
            assert row["json_candidate_count"] == 2 and row["json_shared_media_count"] == 0
            assert row["datetime_consistency"] == "NOT_COMPARABLE"
            assert row["status"] == RESOLVED


@pytest.mark.parametrize("evidence,reason,source", [
    ({"EXIF:OffsetTimeOriginal": None, "Composite:GPSDateTime": "2020:01:02 00:00:00Z"}, "", "GPS"),
    ({"Composite:GPSDateTime": "2020:01:02 01:00:00Z"}, "EVIDENCE_CONFLICT", "NONE"),
    ({"EXIF:OffsetTimeOriginal": None}, "TIMEZONE_UNRESOLVED", "NONE"),
])
def test_pipeline_own_gps_and_conflict_fields(shared, evidence, reason, source):
    root, _, tags, _ = shared
    tags.update(evidence)
    rows = run(Options(root, in_place=True))
    for row in rows:
        assert row["review_reason"] == reason
        assert row["timezone_source"] == source
        assert row["status"] == ("AMBIGUOUS_JSON" if reason else RESOLVED)
        assert row["mtime_basis"] == ("NONE" if reason else "FILE_EVIDENCE")


@pytest.mark.parametrize("strict", [False, True])
def test_cli_timezone_end_to_end(shared, tmp_path, monkeypatch, capsys, strict):
    from photo_date_restore import cli
    root, _, tags, _ = shared
    tags.pop("EXIF:OffsetTimeOriginal")
    monkeypatch.setattr(cli.et, "find_exiftool", lambda _: "exiftool")
    path = tmp_path / "reports/r.csv"
    args = [str(root), "--in-place", "--timezone", "Asia/Tokyo", "--report", str(path), "-v"]
    if strict:
        args.append("--strict-json-match")
    before = snapshot(root)
    assert cli.main(args) == int(strict)
    assert snapshot(root) == before
    import csv
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert {r["timezone_source"] for r in rows} == {"CLI"}
    assert {r["timezone_arg"] for r in rows} == {"Asia/Tokyo"}
    assert {r["status"] for r in rows} == {"AMBIGUOUS_JSON" if strict else RESOLVED}
    out = capsys.readouterr().out
    assert f"needs review: {3 if strict else 0}" in out


def test_parse_error_keeps_error_result_and_state(shared):
    root, sidecar, _, _ = shared
    sidecar.write_text("{broken json")
    rows = run(Options(root, in_place=True))
    bad = next(r for r in rows if Path(r["file"]).name == "image.jpg")
    assert bad["json_match_state"] == "PARSE_ERROR"
    assert bad["result"] == "ERROR"
    assert bad["json_candidate_count"] == 1
    assert all(r["needs_review"] == "FALSE" for r in rows)
    # v1.3.0 can use file evidence for siblings without a corresponding sidecar.
    assert {r["status"] for r in rows if r is not bad} == {"EXIF_TZ_RESOLVED_NO_JSON"}


@requires_exiftool
@requires_real_samples
@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("copy", [False, True])
def test_real_exiftool_ambiguous_gps_preserves_all_media_bytes(tmp_path, monkeypatch, strict, copy):
    import shutil
    from datetime import timedelta
    from conftest import SOURCES_TAKEOUT
    from photo_date_restore import metaread
    from photo_date_restore.tz import gps_derived_offset

    # Like existing integration tests, operate only on temporary copies.
    sources = [p for p in SOURCES_TAKEOUT.rglob("*") if p.suffix.lower() in {".jpg", ".jpeg"}]
    records = pipeline.et.read_tags_batch(sources)
    source = next(p for p in sources if metaread.extract_existing_candidate(records[str(p)]) and
                  metaread.extract_gps_datetime(records[str(p)]))
    candidate = metaread.extract_existing_candidate(records[str(source)])
    gps = metaread.extract_gps_datetime(records[str(source)])
    offset = gps_derived_offset(candidate.value, gps)
    assert offset is not None
    expected = (candidate.value - timedelta(seconds=offset)).replace(tzinfo=UTC)
    root = tmp_path / "input"
    root.mkdir()
    for name in ("image.jpg", "image(1).jpg"):
        shutil.copyfile(source, root / name)
    sidecar = root / "image.jpg.json"
    sidecar.write_text(json.dumps({"title": "image.jpg", "photoTakenTime": {"timestamp": "1577836800"}}))
    before = snapshot(root)
    def no_write(*args, **kwargs):
        raise AssertionError("no ExifTool write is permitted for ambiguous JSON")
    monkeypatch.setattr(pipeline, "write_media_datetime", no_write)
    monkeypatch.setattr(pipeline.et, "write_tags", no_write)
    output = tmp_path / "output" if copy else None
    opts = Options(root, output=output, in_place=not copy, apply=True, strict_json_match=strict,
                   move_json=None if copy else tmp_path / "vault")
    rows = run(opts)
    assert {r["status"] for r in rows} == {"AMBIGUOUS_JSON" if strict else RESOLVED}
    for path in (output or root).glob("*.jpg"):
        assert path.read_bytes() == source.read_bytes()
        if not strict:
            assert path.stat().st_mtime == expected.timestamp()
    if copy or strict:
        assert snapshot(root) == before
    if not strict:
        assert {r["status"] for r in run(opts)} == {"NO_CHANGE"}
    assert sidecar.exists()
    assert not (tmp_path / "vault").exists()
    assert not list(tmp_path.rglob("*_original"))


def test_mtime_failure_is_reported_without_claiming_success(shared, monkeypatch):
    root, sidecar, _, _ = shared
    before = snapshot(root)
    def fail(*args):
        raise OSError("mtime failed")
    monkeypatch.setattr(pipeline.fsdates, "set_mtime", fail)
    rows = run(Options(root, in_place=True, apply=True))
    assert {r["status"] for r in rows} == {"ERROR"}
    assert {r["result"] for r in rows} == {"ERROR"}
    assert {r["mtime_result"] for r in rows} == {"FAILED"}
    assert all(not r["applied_mtime"] for r in rows)
    assert snapshot(root) == before
    assert sidecar.exists()


@pytest.mark.parametrize("local,offset,gps,status,consistency,basis", [
    ("2020:01:01 00:00:00", None, None, "EXIF_JSON_MATCH", "MATCH", "JSON:photoTakenTime"),
    ("2020:01:01 09:00:00", "+09:00", None, "EXIF_JSON_MATCH_TZ_EXPLICIT", "MATCH_WITH_OFFSET", "EXIF:DateTimeOriginal+EXPLICIT"),
    ("2020:01:01 09:00:00", None, "2020:01:01 00:00:00Z", "EXIF_JSON_MATCH_TZ_GPS", "MATCH_WITH_OFFSET", "EXIF:DateTimeOriginal+GPS"),
    ("2020:01:01 09:00:00", None, None, "EXIF_JSON_POSSIBLE_TZ", "OFFSET_POSSIBLE", ""),
    ("2020:01:01 00:05:00", None, None, "EXIF_JSON_CONFLICT", "MISMATCH", ""),
    (None, None, None, "JSON_TIME_MTIME_ONLY", "NOT_COMPARABLE", "JSON:photoTakenTime"),
])
def test_unique_legacy_behavior_and_new_evidence_fields(shared, local, offset, gps, status, consistency, basis):
    root, _, tags, _ = shared
    (root / "image(1).jpg").unlink()
    (root / "image(2).jpg").unlink()
    tags.update({"EXIF:DateTimeOriginal": local, "EXIF:OffsetTimeOriginal": offset, "Composite:GPSDateTime": gps})
    row, = run(Options(root, in_place=True))
    assert row["status"] == status
    assert row["json_match_state"] == "UNIQUE"
    assert row["json_candidate_count"] == row["json_candidates"] == row["json_shared_media_count"] == 1
    assert row["json_photo_taken_time"] == TAKEN.isoformat()
    assert row["datetime_consistency"] == consistency
    assert row["capture_datetime_basis"] == basis
    assert bool(row["capture_datetime_utc"]) == bool(basis)
    if status != "EXIF_JSON_CONFLICT":
        assert row["new_mtime"] == row["planned_mtime"] == TAKEN.isoformat()
        assert row["mtime_basis"] == "JSON_PHOTO_TAKEN_TIME"
    else:
        assert row["review_reason"] == "JSON_EXIF_CONFLICT"
    assert row["candidate_json_compared"] == ""


def test_candidate_comparison_keeps_subsecond_threshold():
    d = decision(datetime(2020, 1, 1, 9, 1, 0, 500000), explicit_offset_seconds=32400)
    assert d.candidate_json_difference_seconds == 60.5
    assert d.datetime_consistency == "MISMATCH"
    assert d.planned_mtime_action == "SET"


def test_creation_time_is_not_used_for_ambiguous_capture_or_comparison():
    sidecar = SidecarInfo("candidate.json", "image.jpg", None, TAKEN)
    d = decide_ambiguous(None, [sidecar], timezone_name="Asia/Tokyo")
    assert d.review_reason == "NO_CAPTURE_DATETIME" and d.mtime_datetime is None
    d = decide_ambiguous(DateCandidate(datetime(2020, 1, 1, 9), "EXIF:DateTimeOriginal"),
                         [sidecar], explicit_offset_seconds=32400)
    assert d.mtime_datetime == TAKEN
    assert d.datetime_consistency == "NOT_COMPARABLE"
    assert d.candidate_json_photo_taken_time is None

"""Copy mode must preserve mtime when no date change is planned."""
import json
import os

import pytest

from photo_date_restore import fsdates, pipeline
from photo_date_restore.pipeline import Options, run


@pytest.mark.parametrize(
    "scenario,strict,expected_status,restored",
    [
        ("no_json", False, "NO_JSON", False),
        ("no_date", False, "NO_DATE", False),
        ("existing_date", False, "OK_EXIF", False),
        ("conflict", False, "EXIF_JSON_CONFLICT", False),
        ("ambiguous", True, "AMBIGUOUS_JSON", False),
        ("ambiguous", False, "EXIF_TZ_RESOLVED_AMBIGUOUS_JSON", True),
    ],
)
def test_copy_mtime_agrees_with_report(tmp_path, monkeypatch, scenario, strict, expected_status, restored):
    source = tmp_path / "input"
    source.mkdir()
    media = source / "synthetic.jpg"
    media.write_bytes(b"synthetic media")
    original_ns = 1672531200123456789
    os.utime(media, ns=(original_ns, original_ns))
    assert media.stat().st_mtime_ns == original_ns
    tags = {"File:FileType": "JPEG"}
    if scenario in {"existing_date", "conflict", "ambiguous"}:
        tags.update({"EXIF:DateTimeOriginal": "2020:01:01 09:00:00", "EXIF:OffsetTimeOriginal": "+09:00"})
    if scenario != "no_json":
        time_key = "creationTime" if scenario in {"no_date", "existing_date"} else "photoTakenTime"
        taken = "1609459200" if scenario == "conflict" else "1577836800"
        sidecar = {"title": media.name, time_key: {"timestamp": taken}}
        (source / "synthetic.jpg.json").write_text(json.dumps(sidecar), encoding="utf-8")
        if scenario == "ambiguous":
            (source / "synthetic.jpg.supplemental-metadata.json").write_text(json.dumps(sidecar), encoding="utf-8")
    monkeypatch.setattr(pipeline.et, "read_tags_batch", lambda paths, **kwargs: {str(media): tags})

    def unexpected_metadata_write(*args, **kwargs):
        pytest.fail("copy must not write embedded metadata in this scenario")

    monkeypatch.setattr(pipeline, "write_media_datetime", unexpected_metadata_write)
    output = tmp_path / "output"
    opts = Options(input=source, output=output, apply=True, strict_json_match=strict)
    [row] = run(opts)
    copied = output / media.name

    assert row["status"] == expected_status
    assert row["metadata_result"] == "NONE"
    assert row["old_mtime"] == fsdates.get_mtime(media).isoformat()
    assert copied.read_bytes() == media.read_bytes()
    assert media.stat().st_mtime_ns == original_ns
    expected_ns = 1577836800000000000 if restored else original_ns
    assert row["new_mtime"] == ("2020-01-01T00:00:00+00:00" if restored else row["old_mtime"])
    assert copied.stat().st_mtime_ns == expected_ns
    assert row["new_mtime"] == fsdates.get_mtime(copied).isoformat()
    assert row["mtime_result"] == ("DONE" if restored else "NONE")
    assert row["applied_mtime"] == (row["new_mtime"] if restored else "")

    [repeat] = run(opts)
    assert copied.stat().st_mtime_ns == expected_ns
    assert repeat["new_mtime"] == row["new_mtime"]


def test_no_date_copy_reports_existing_mtime_and_preserves_input_on_overwrite(tmp_path, monkeypatch):
    source = tmp_path / "input"
    source.mkdir()
    media = source / "synthetic.jpg"
    media.write_bytes(b"input")
    original_ns = 1672531200123456789
    os.utime(media, ns=(original_ns, original_ns))
    monkeypatch.setattr(pipeline.et, "read_tags_batch", lambda paths, **kwargs: {})
    output = tmp_path / "output"
    output.mkdir()
    target = output / media.name
    target.write_bytes(b"existing output")
    existing_ns = 1704067200123456789
    os.utime(target, ns=(existing_ns, existing_ns))

    [row] = run(Options(input=source, output=output, apply=True))
    assert row["status"] == "NO_JSON"
    assert row["new_mtime"] == fsdates.get_mtime(target).isoformat()
    assert target.stat().st_mtime_ns == existing_ns
    assert target.read_bytes() == b"existing output"

    [row] = run(Options(input=source, output=output, apply=True, overwrite_output=True))
    assert row["status"] == "NO_JSON"
    assert row["new_mtime"] == row["old_mtime"] == fsdates.get_mtime(target).isoformat()
    assert target.stat().st_mtime_ns == media.stat().st_mtime_ns == original_ns
    assert target.read_bytes() == media.read_bytes()

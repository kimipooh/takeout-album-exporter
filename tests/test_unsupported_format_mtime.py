"""Exercise mtime restoration independently of embedded write support."""

import json
import os

import pytest

from photo_date_restore import fsdates, pipeline
from photo_date_restore.mediawrite import WriteOutcome
from photo_date_restore.pipeline import Options, run


TAKEN_TIMESTAMP = 1577836800
TAKEN_ISO = "2020-01-01T00:00:00+00:00"
ORIGINAL_NS = 1672531200123456789


@pytest.fixture
def media_with_sidecar(tmp_path, monkeypatch):
    def create(extension, file_type):
        media = tmp_path / "input" / "album" / f"synthetic.{extension}"
        media.parent.mkdir(parents=True)
        media.write_bytes(b"synthetic media")
        os.utime(media, ns=(ORIGINAL_NS, ORIGINAL_NS))
        sidecar = media.with_name(media.name + ".json")
        sidecar.write_text(
            json.dumps({"title": media.name, "photoTakenTime": {"timestamp": str(TAKEN_TIMESTAMP)}}),
            encoding="utf-8",
        )
        monkeypatch.setattr(
            pipeline.et, "read_tags_batch",
            lambda paths, **kwargs: {str(media): {"File:FileType": file_type}},
        )
        return media, sidecar

    return create


@pytest.fixture
def write_calls(monkeypatch):
    calls = []
    real_writer = pipeline.write_media_datetime

    def record_write(file_type, target, *args, **kwargs):
        calls.append((file_type, target))
        if file_type in {"JPEG", "PNG"}:
            return WriteOutcome(attempted=True, success=True, verified=True)
        return real_writer(file_type, target, *args, **kwargs)

    monkeypatch.setattr(pipeline, "write_media_datetime", record_write)
    return calls


@pytest.mark.parametrize("extension,file_type", [("heic", "HEIC"), ("mp4", "MP4")])
@pytest.mark.parametrize("mode", ["copy", "in-place", "move-json"])
def test_unsupported_format_restores_mtime(
    tmp_path, monkeypatch, media_with_sidecar, write_calls, extension, file_type, mode
):
    media, sidecar = media_with_sidecar(extension, file_type)
    original_media = media.read_bytes()
    original_json = sidecar.read_bytes()
    original_json_mtime = sidecar.stat().st_mtime_ns
    source = tmp_path / "input"
    output = tmp_path / "output"
    vault = tmp_path / "vault"
    target = output / media.relative_to(source) if mode == "copy" else media
    opts = Options(
        input=source, output=output if mode == "copy" else None,
        in_place=mode != "copy", move_json=vault if mode == "move-json" else None,
        timezone="Asia/Tokyo",
    )
    read_calls = []
    monkeypatch.setattr(pipeline.et, "read_tags", lambda path: read_calls.append(path) or {})

    [planned] = run(opts)

    assert planned["status"] == "JSON_TIME_USED"
    assert planned["planned_metadata_action"] == "SKIP_TIMEZONE_REQUIRED"
    assert planned["metadata_result"] == "SKIPPED"
    assert f"UNSUPPORTED_FORMAT_FOR_METADATA({file_type})" in planned["message"]
    assert planned["planned_mtime_action"] == "SET"
    assert planned["mtime_result"] == "PLANNED"
    assert planned["new_mtime"] == planned["planned_mtime"] == TAKEN_ISO
    assert planned["applied_mtime"] == ""
    assert not output.exists() and not vault.exists()
    assert media.read_bytes() == original_media
    assert media.stat().st_mtime_ns == ORIGINAL_NS
    assert sidecar.read_bytes() == original_json
    assert sidecar.stat().st_mtime_ns == original_json_mtime
    assert write_calls == []

    if mode == "move-json":
        assert planned["planned_json_action"] == "MOVE"

    opts.apply = True
    [applied] = run(opts)

    assert applied["status"] == "JSON_TIME_USED"
    assert applied["mtime_result"] == "DONE"
    assert applied["metadata_result"] == "SKIPPED"
    assert target.stat().st_mtime_ns == TAKEN_TIMESTAMP * 10**9
    assert applied["new_mtime"] == applied["applied_mtime"] == fsdates.get_mtime(target).isoformat() == TAKEN_ISO
    assert target.read_bytes() == original_media
    assert write_calls == []
    assert not list(tmp_path.rglob("*_original"))

    if mode == "copy":
        assert media.stat().st_mtime_ns == ORIGINAL_NS
        assert media.read_bytes() == original_media
    if mode == "move-json":
        archived = vault / sidecar.relative_to(source)
        assert applied["planned_json_action"] == "MOVED"
        assert applied["json_move_result"] == "DONE"
        assert not sidecar.exists()
        assert archived.read_bytes() == original_json
        assert (vault / "_sidecar_index.csv").is_file()
        return

    [repeated] = run(opts)

    assert repeated["status"] == "NO_CHANGE"
    assert repeated["mtime_result"] == "NOT_NEEDED"
    assert repeated["new_mtime"] == TAKEN_ISO
    assert target.stat().st_mtime_ns == TAKEN_TIMESTAMP * 10**9
    assert sidecar.read_bytes() == original_json
    assert sidecar.stat().st_mtime_ns == original_json_mtime
    assert read_calls == write_calls == []
    assert not list(tmp_path.rglob("*_original"))


@pytest.mark.parametrize("extension,file_type", [("jpg", "JPEG"), ("png", "PNG")])
def test_supported_format_still_writes_metadata(tmp_path, media_with_sidecar, write_calls, extension, file_type):
    media, _ = media_with_sidecar(extension, file_type)
    source = tmp_path / "input"
    output = tmp_path / "output"

    [row] = run(Options(input=source, output=output, apply=True, timezone="Asia/Tokyo"))

    assert row["status"] == "JSON_TIME_USED"
    assert row["planned_metadata_action"] == "WRITE"
    assert row["metadata_result"] == "DONE"
    assert row["mtime_result"] == "DONE"
    assert write_calls == [(file_type, output / media.relative_to(source))]

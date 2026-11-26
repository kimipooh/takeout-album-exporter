"""Report preflight must finish before media processing; saves never re-run it."""
import csv
import json
import os

import pytest

from photo_date_restore import cli, pipeline, report
from photo_date_restore.pipeline import Options

LEGACY_COLUMNS = [
    "file", "relative_path", "album_name", "media_type", "file_type", "json_sidecar",
    "json_match_tier", "json_candidates", "existing_datetime", "existing_datetime_source",
    "exif_offset", "gps_datetime", "json_photo_taken_time", "json_creation_time", "difference_seconds",
    "implied_offset_seconds", "selected_datetime", "selected_datetime_source", "timezone_source",
    "timezone_offset", "confidence", "planned_metadata_action", "planned_mtime_action",
    "planned_json_action", "planned_json_destination", "status", "old_mtime", "new_mtime", "error", "message",
]
NEW_COLUMNS = [
    "run_id", "run_started_at", "app_version", "run_mode", "json_match_mode", "timezone_arg",
    "result", "needs_review", "review_reason", "notes", "explanation", "json_match_state",
    "json_candidate_count", "json_candidate_files", "json_shared_media_count", "candidate_json_compared",
    "candidate_json_photo_taken_time", "candidate_json_difference_seconds", "datetime_consistency",
    "capture_datetime_utc", "capture_datetime_basis", "mtime_basis", "planned_mtime", "applied_mtime",
    "mtime_result", "metadata_result", "json_move_result",
]


def test_column_compatibility_and_formats(tmp_path):
    assert report.REPORT_COLUMNS == LEGACY_COLUMNS + NEW_COLUMNS
    rows = [{"status": "NO_CHANGE", "planned_mtime": "2020-01-01T00:00:00Z", "applied_mtime": "", "notes": "日本語"}]
    csv_path = tmp_path / "r.csv"
    report.save_report(rows, csv_path)
    assert csv_path.read_bytes().startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in csv_path.read_bytes()
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == report.REPORT_COLUMNS
        assert next(reader)["applied_mtime"] == ""
    path = tmp_path / "r.jsonl"
    report.save_report(rows, path)
    assert json.loads(path.read_text()) == rows[0]
    assert not path.read_bytes().startswith(b"\xef\xbb\xbf")
    report.save_report(rows, csv_path, csv_bom=False, overwrite=True)
    assert not csv_path.read_bytes().startswith(b"\xef\xbb\xbf")


@pytest.mark.parametrize("kind", ["input", "inside_input", "sources", "move", "directory", "fifo", "media", "json", "symlink", "media_symlink"])
def test_path_validation_is_read_only(tmp_path, monkeypatch, kind):
    root = tmp_path / "input"
    root.mkdir()
    protected = tmp_path / "sources"
    protected.mkdir()
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setattr(pipeline, "PROTECTED_SOURCES_ROOT", protected)
    paths = {
        "input": root, "inside_input": root / "r.csv", "sources": protected / "nested/r.csv",
        "move": vault / "r.csv", "directory": tmp_path, "media": tmp_path / "p.JPG", "json": tmp_path / "p.JSON",
        "fifo": tmp_path / "fifo.csv", "symlink": tmp_path / "link", "media_symlink": tmp_path / "media.csv",
    }
    if kind == "fifo":
        os.mkfifo(paths[kind])
    if kind == "symlink":
        paths[kind].symlink_to(root, target_is_directory=True)
        paths[kind] /= "r.csv"
    if kind == "media_symlink":
        paths[kind].symlink_to(tmp_path / "photo.jpg")
    with pytest.raises(ValueError):
        report.validate_report_path(paths[kind], Options(root, in_place=True, move_json=vault))
    assert list(root.iterdir()) == [] and list(protected.iterdir()) == [] and list(vault.iterdir()) == []


def test_report_inside_output_is_allowed_without_creating_it(tmp_path):
    path = tmp_path / "out/reports/r.csv"
    assert report.validate_report_path(path, Options(tmp_path / "input", output=tmp_path / "out")) == path.resolve()
    assert not path.parent.exists()


def test_save_exclusive_and_atomic_failure_preserves_existing(tmp_path, monkeypatch):
    path = tmp_path / "report.csv"
    path.write_bytes(b"original report")
    with pytest.raises(FileExistsError):
        report.save_report([], path)
    assert path.read_bytes() == b"original report"
    def fail(*args, **kwargs):
        raise OSError("write failed")
    monkeypatch.setattr(report, "write_report", fail)
    with pytest.raises(OSError):
        report.save_report([], path, overwrite=True)
    assert path.read_bytes() == b"original report"
    assert list(tmp_path.iterdir()) == [path]


@pytest.fixture
def fake_cli(tmp_path, monkeypatch):
    root = tmp_path / "input"
    root.mkdir()
    media = root / "image.jpg"
    media.write_bytes(b"unchanged-media")
    calls = []
    row = {"status": "EXIF_TZ_RESOLVED_AMBIGUOUS_JSON", "result": "PLANNED", "needs_review": "FALSE",
           "notes": "JSON_MATCH_UNCONFIRMED;CANDIDATE_JSON_MISMATCH", "explanation": "Date from file evidence."}
    def fake_run(opts, file_progress=None):
        calls.append(opts)
        if file_progress:
            file_progress(1, row)
        return [row]
    monkeypatch.setattr(cli, "run", fake_run)
    monkeypatch.setattr(cli.et, "find_exiftool", lambda _: "exiftool")
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    return [str(root), "--in-place"], media, calls, row


def test_cli_existing_non_tty_rejects_before_processing(fake_cli, tmp_path, capsys):
    args, media, calls, _ = fake_cli
    path = tmp_path / "r.csv"
    path.write_bytes(b"existing report")
    before = media.read_bytes(), media.stat().st_mtime_ns
    assert cli.main(args + ["--report", str(path), "--apply", "--yes"]) == 3
    assert not calls
    assert (media.read_bytes(), media.stat().st_mtime_ns) == before
    assert path.read_bytes() == b"existing report"
    assert "--overwrite-report" in capsys.readouterr().err


@pytest.mark.parametrize("approve", [False, True])
def test_cli_tty_overwrite_prompt_precedes_processing(fake_cli, tmp_path, monkeypatch, approve):
    args, _, calls, _ = fake_cli
    path = tmp_path / "r.csv"
    path.write_bytes(b"existing report")
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    def answer(prompt):
        assert "[y/N]" in prompt
        assert not calls
        return "yes" if approve else ""
    monkeypatch.setattr("builtins.input", answer)
    assert cli.main(args + ["--report", str(path)]) == (0 if approve else 3)
    assert len(calls) == int(approve)
    assert (path.read_bytes() == b"existing report") == (not approve)


def test_cli_overwrite_flag_and_verbose_summary(fake_cli, tmp_path, capsys):
    args, media, calls, _ = fake_cli
    path = tmp_path / "r.csv"
    path.write_bytes(b"existing report")
    before = media.read_bytes(), media.stat().st_mtime_ns
    assert cli.main(args + ["--report", str(path), "--overwrite-report", "-v", "--strict-json-match"]) == 0
    assert len(calls) == 1 and calls[0].strict_json_match
    assert path.read_bytes() != b"existing report"
    assert (media.read_bytes(), media.stat().st_mtime_ns) == before
    out = capsys.readouterr().out
    assert "processed 1 files (dry-run)" in out
    assert "planned: 1" in out and "needs review: 0" in out
    assert "JSON_MATCH_UNCONFIRMED: 1" in out
    assert "    Date from file evidence." in out


def test_cli_invalid_report_path_prevents_processing(fake_cli):
    args, media, calls, _ = fake_cli
    assert cli.main(args + ["--report", str(media)]) == 3
    assert not calls


def test_cli_report_failure_has_exit_four_and_keeps_summary(fake_cli, tmp_path, monkeypatch, capsys):
    args, _, calls, _ = fake_cli
    def fail(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(report, "write_report", fail)
    assert cli.main(args + ["--report", str(tmp_path / "r.csv")]) == 4
    assert len(calls) == 1
    captured = capsys.readouterr()
    assert "processed 1 files" in captured.out and "planned: 1" in captured.out
    assert "report was not saved" in captured.err
    assert not (tmp_path / "r.csv").exists()


@pytest.mark.parametrize("status,code", [
    ("EXIF_TZ_RESOLVED_AMBIGUOUS_JSON", 0), ("AMBIGUOUS_JSON", 1),
    ("EXIF_JSON_CONFLICT", 1), ("NO_DATE", 1), ("ERROR", 2), ("VERIFY_FAILED", 2),
])
def test_exit_codes(fake_cli, status, code):
    args, _, _, row = fake_cli
    row["status"] = status
    assert cli.main(args) == code


def test_shared_summary_delegation():
    from photo_date_restore.gui.support import summary_lines
    rows = [{"status": "NO_CHANGE", "result": "NOT_NEEDED", "needs_review": "FALSE", "notes": "JSON_MATCH_UNCONFIRMED"}]
    shared = report.summary_lines(rows, True)
    gui = summary_lines(rows, True)
    # GUI deliberately puts the unchanged shared results/notes before statuses.
    start = shared.index("results:")
    assert gui[:len(shared[start:])] == shared[start:]
    assert gui[-start:] == shared[:start]
    assert "  not needed: 1" in gui
    assert shared[2] == "results:" and shared[-2:] == ["notes:", "  JSON_MATCH_UNCONFIRMED: 1"]


@pytest.mark.parametrize("extra", [["--timezone", "Invalid/Zone"], ["--report-format", "xml"], ["--unknown-option"]])
def test_invalid_cli_arguments_use_exit_three(fake_cli, extra):
    args, _, calls, _ = fake_cli
    with pytest.raises(SystemExit) as exc:
        cli.main(args + extra)
    assert exc.value.code == 3
    assert not calls

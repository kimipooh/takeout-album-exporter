"""Tkinter-free tests for GUI support helpers."""
from pathlib import Path

import pytest

from photo_date_restore import exiftool_client, pipeline
from photo_date_restore.cli import build_parser
from photo_date_restore.gui import support
from photo_date_restore.gui.support import GuiSettings, GuiValidationError
from photo_date_restore.report import format_progress_line


def test_locate_exiftool_prefers_path(monkeypatch):
    monkeypatch.setattr(support.shutil, "which", lambda _name: "/from/path/exiftool")

    assert support.locate_exiftool() == "/from/path/exiftool"


@pytest.mark.parametrize("fallback", support.EXIFTOOL_FALLBACK_PATHS)
def test_locate_exiftool_uses_macos_fallbacks(monkeypatch, fallback):
    monkeypatch.setattr(support.shutil, "which", lambda _name: None)
    monkeypatch.setattr(support.os.path, "isfile", lambda path: path == fallback)
    monkeypatch.setattr(support.os, "access", lambda path, _mode: path == fallback)

    assert support.locate_exiftool() == fallback


def test_locate_exiftool_raises_when_missing(monkeypatch):
    monkeypatch.setattr(support.shutil, "which", lambda _name: None)
    monkeypatch.setattr(support.os.path, "isfile", lambda _path: False)

    with pytest.raises(exiftool_client.ExifToolError, match="ExifTool was not found"):
        support.locate_exiftool()
    assert "brew install exiftool" in support.EXIFTOOL_MISSING_MESSAGE


def _valid_settings(tmp_path: Path) -> GuiSettings:
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    return GuiSettings(input_dir=str(input_dir), output_dir=str(tmp_path / "out"))


@pytest.mark.parametrize(
    ("configure", "message"),
    [
        (lambda settings, _tmp_path: setattr(settings, "input_dir", ""), "Input folder is required."),
        (lambda settings, tmp_path: setattr(settings, "input_dir", str(tmp_path / "missing")), "Input folder does not exist"),
        (lambda settings, _tmp_path: setattr(settings, "output_dir", ""), "Output folder is required."),
    ],
)
def test_validate_settings_required_and_input_failures(tmp_path, configure, message):
    settings = _valid_settings(tmp_path)
    configure(settings, tmp_path)

    with pytest.raises(GuiValidationError, match=message):
        support.validate_settings(settings)


def test_validate_settings_rejects_output_file(tmp_path):
    settings = _valid_settings(tmp_path)
    output_file = tmp_path / "output-file"
    output_file.write_text("not a directory")
    settings.output_dir = str(output_file)

    with pytest.raises(GuiValidationError, match="Output path is not a directory"):
        support.validate_settings(settings)


def test_validate_settings_rejects_equal_and_overlapping_paths(tmp_path):
    settings = _valid_settings(tmp_path)
    input_dir = Path(settings.input_dir)

    settings.output_dir = str(input_dir)
    with pytest.raises(GuiValidationError, match="different from input"):
        support.validate_settings(settings)

    settings.output_dir = str(input_dir / "out")
    with pytest.raises(GuiValidationError, match="must not be inside input"):
        support.validate_settings(settings)

    outer = tmp_path / "outer"
    outer.mkdir()
    settings.input_dir = str(outer / "input")
    Path(settings.input_dir).mkdir()
    settings.output_dir = str(outer)
    with pytest.raises(GuiValidationError, match="Input folder must not be inside output"):
        support.validate_settings(settings)


def test_validate_settings_rejects_sources_output(tmp_path):
    settings = _valid_settings(tmp_path)
    settings.output_dir = str(pipeline.PROTECTED_SOURCES_ROOT / "gui-output")

    with pytest.raises(GuiValidationError, match="must not be inside sources"):
        support.validate_settings(settings)


def test_validate_settings_rejects_uncreatable_output_parent(tmp_path, monkeypatch):
    settings = _valid_settings(tmp_path)
    settings.output_dir = str(tmp_path / "new-parent" / "out")
    monkeypatch.setattr(support.os, "access", lambda _path, _mode: False)

    with pytest.raises(GuiValidationError, match="Output folder cannot be created"):
        support.validate_settings(settings)


def test_validate_settings_timezone_and_report_failures(tmp_path):
    settings = _valid_settings(tmp_path)
    settings.timezone = "Not/AZone"
    with pytest.raises(GuiValidationError, match="invalid IANA timezone"):
        support.validate_settings(settings)

    settings.timezone = ""
    settings.write_report = True
    with pytest.raises(GuiValidationError, match="Report path is required"):
        support.validate_settings(settings)

    blocked_parent = tmp_path / "blocked"
    blocked_parent.write_text("not a directory")
    settings.report_path = str(blocked_parent / "report.csv")
    with pytest.raises(GuiValidationError, match="Report folder cannot be created"):
        support.validate_settings(settings)


def test_validate_settings_valid_unseen_output_creates_nothing(tmp_path):
    settings = _valid_settings(tmp_path)
    output = Path(settings.output_dir)

    support.validate_settings(settings)

    assert not output.exists()


def test_build_options_and_defaults_match_cli(tmp_path):
    settings = _valid_settings(tmp_path)
    settings.timezone = "Asia/Tokyo"
    opts = support.build_options(settings, "/usr/local/bin/exiftool")
    args = build_parser().parse_args([str(tmp_path), "--output", str(tmp_path / "cli-out")])

    assert opts.input == Path(settings.input_dir)
    assert opts.output == Path(settings.output_dir)
    assert opts.in_place is False
    assert opts.apply is False
    assert opts.timezone == "Asia/Tokyo"
    assert opts.exiftool_path == "/usr/local/bin/exiftool"
    assert opts.move_json is None
    assert args.apply == (not GuiSettings().dry_run)
    assert args.overwrite_output == GuiSettings().overwrite_output
    assert args.timezone == (GuiSettings().timezone or None)
    assert opts.conflict_seconds == args.conflict_seconds
    assert opts.tz_tolerance == args.tz_tolerance


def test_build_options_expands_user_paths():
    settings = GuiSettings(input_dir="~/x", output_dir="~/y")

    opts = support.build_options(settings, "/usr/local/bin/exiftool")

    assert opts.input == Path("~/x").expanduser()
    assert opts.output == Path("~/y").expanduser()


def test_summary_lines_show_results_before_statuses():
    rows = [{"status": "AMBIGUOUS_JSON", "result": "UNCHANGED", "needs_review": "TRUE"}]
    lines = support.summary_lines(rows, apply=False)
    assert lines[0] == "results:"
    assert "  unchanged: 1" in lines and "  needs review: 1" in lines
    assert lines.index("  needs review: 1") < lines.index("  AMBIGUOUS_JSON: 1")


def test_gui_defaults_are_safe_and_verbose():
    assert GuiSettings().verbose is True
    assert GuiSettings().dry_run is True


def test_about_lines_match_source_metadata_and_include_project_url(monkeypatch):
    from photo_date_restore import __version__

    class Metadata:
        def get_all(self, name):
            assert name == "Project-URL"
            return ["Repository, https://github.com/kimipooh/takeout-album-exporter"]

    monkeypatch.setattr("importlib.metadata.version", lambda _name: __version__)
    monkeypatch.setattr("importlib.metadata.metadata", lambda _name: Metadata())
    lines = support.about_lines()

    license_lines = (Path(__file__).resolve().parents[1] / "LICENSE").read_text().splitlines()
    copyright_line = next(line for line in license_lines if line.startswith("Copyright (c)"))

    assert support.app_version() == __version__
    assert "Photo Date Restore" in lines
    assert f"Version {__version__}" in lines
    assert "MIT License" in lines
    assert copyright_line in lines
    assert "https://github.com/kimipooh/takeout-album-exporter" in lines


def test_format_progress_line_uses_relative_path_then_file():
    assert format_progress_line(1, {"relative_path": "a/b.jpg", "status": "OK"}) == "[1] a/b.jpg — OK"
    assert format_progress_line(2, {"file": "fallback.jpg", "status": "NO_CHANGE"}) == (
        "[2] fallback.jpg — Already up to date; no change needed"
    )


def test_app_version_falls_back_when_metadata_is_unavailable(monkeypatch):
    from importlib.metadata import PackageNotFoundError
    from photo_date_restore import __version__

    monkeypatch.setattr("importlib.metadata.version", lambda _name: (_ for _ in ()).throw(PackageNotFoundError))

    assert support.app_version() == __version__


def test_cancelled_lines():
    assert support.cancelled_lines([{}, {}]) == ["Processing cancelled.", "Processed: 2 files",
        "The report contains only processed files (finalized results)."]


def test_strict_mapping_and_report_confirmation(tmp_path):
    settings = _valid_settings(tmp_path)
    assert support.build_options(settings, "exiftool").strict_json_match is False
    assert settings.write_report is False and settings.report_format == "csv"
    settings.strict_json_match = True
    assert support.build_options(settings, "exiftool").strict_json_match is True
    settings.write_report = True
    settings.report_path = str(tmp_path / "report.csv")
    assert not support.report_needs_confirmation(settings)
    assert support.approve_report_overwrite(settings, False)
    Path(settings.report_path).write_bytes(b"existing")
    assert support.report_needs_confirmation(settings)
    assert not support.approve_report_overwrite(settings, False)
    assert not settings.overwrite_report
    assert support.approve_report_overwrite(settings, True)
    assert settings.overwrite_report
    assert Path(settings.report_path).read_bytes() == b"existing"


@pytest.mark.parametrize("kind", ["input", "sources", "directory", "media", "json", "symlink"])
def test_gui_report_validation_uses_shared_rules(tmp_path, monkeypatch, kind):
    settings = _valid_settings(tmp_path)
    protected = tmp_path / "sources"
    protected.mkdir()
    monkeypatch.setattr(pipeline, "PROTECTED_SOURCES_ROOT", protected)
    link = tmp_path / "link"
    link.symlink_to(Path(settings.input_dir), target_is_directory=True)
    settings.write_report = True
    settings.report_path = str({
        "input": Path(settings.input_dir) / "r.csv", "sources": protected / "r.csv",
        "directory": tmp_path, "media": tmp_path / "p.jpg", "json": tmp_path / "p.json",
        "symlink": link / "r.csv",
    }[kind])
    with pytest.raises(GuiValidationError):
        support.validate_settings(settings)
    assert not Path(settings.output_dir).exists()


@pytest.mark.parametrize("strict", [False, True])
def test_cli_gui_report_rows_identical(tmp_path, monkeypatch, strict):
    import csv
    import json
    from photo_date_restore import cli, report
    settings = _valid_settings(tmp_path)
    settings.strict_json_match = strict
    root = Path(settings.input_dir)
    for name in ("image.jpg", "image(1).jpg"):
        (root / name).write_bytes(b"media")
    (root / "image.jpg.json").write_text(json.dumps({
        "title": "image.jpg", "photoTakenTime": {"timestamp": "1577836800"}}))
    monkeypatch.setattr(cli.et, "find_exiftool", lambda _: "exiftool")
    monkeypatch.setattr(pipeline.et, "read_tags_batch", lambda paths, **kw: {
        str(p): {"File:FileType": "JPEG", "EXIF:DateTimeOriginal": "2020:01:01 09:00:00",
                 "EXIF:OffsetTimeOriginal": "+09:00"} for p in paths})
    cli_path, gui_path = tmp_path / "cli.csv", tmp_path / "gui.csv"
    args = [str(root), "--output", settings.output_dir, "--report", str(cli_path)]
    assert cli.main(args + (["--strict-json-match"] if strict else [])) == (1 if strict else 0)
    rows = pipeline.run(support.build_options(settings, "exiftool"))
    report.save_report(rows, gui_path)
    def read(path):
        with path.open(encoding="utf-8-sig", newline="") as f:
            return [{k: v for k, v in r.items() if k not in {"run_id", "run_started_at"}}
                    for r in csv.DictReader(f)]
    assert read(cli_path) == read(gui_path)
    assert not Path(settings.output_dir).exists()


def test_dry_run_wording():
    from photo_date_restore.gui.i18n import EN, JA

    assert JA["dry_run"] == "テスト実行（ファイルを変更しない）"
    assert all("ドライラン" not in value for value in JA.values())
    assert EN["dry_run"] == "Dry run (only the requested report is saved)"


def test_translations_cover_all_codes_and_placeholders(monkeypatch):
    from string import Formatter
    from photo_date_restore.gui.i18n import EN, JA, tr
    from photo_date_restore import report

    assert EN.keys() == JA.keys()
    for key in EN:
        def fields(text):
            return {name for _, name, _, _ in Formatter().parse(text) if name}
        assert fields(EN[key]) == fields(JA[key])
        params = {name: "値" for name in fields(EN[key])}
        for lang in ("en", "ja"):
            assert tr(lang, key, **params)
        assert tr("unknown", key, **params) == tr("en", key, **params)
    for status in report.STATUS_DESCRIPTIONS:
        row = {"file": "sample", "status": status}
        assert support.progress_line(1, row, "en") == report.format_progress_line(1, row)
        assert support.progress_line(1, row, "ja") != report.format_progress_line(1, row)
    monkeypatch.delitem(JA, "start")
    assert tr("ja", "start") == "Start"


@pytest.mark.parametrize("bad", [b"!", b"[]", b'{"language":"fr"}', b'{"language":[]}', b"\xff"])
def test_preference_fallback(tmp_path, bad):
    from photo_date_restore.gui import preferences
    path = tmp_path / "prefs.json"
    assert preferences.load_language(path) == "en"
    path.write_bytes(bad)
    assert preferences.load_language(path) == "en"
    assert preferences.load_language(tmp_path) == "en"
    assert not preferences.save_language("ja", path / "invalid")


def test_language_is_atomic_and_is_the_only_preference(tmp_path, monkeypatch):
    import json
    from photo_date_restore.gui import preferences
    path = tmp_path / "config/prefs.json"
    assert preferences.save_language("ja", path)
    assert json.loads(path.read_text()) == {"language": "ja"}
    assert preferences.load_language(path) == "ja"

    def fail(source, dest):
        assert source.parent == dest.parent == path.parent
        assert json.loads(source.read_text()) == {"language": "en"}
        raise PermissionError("denied")

    monkeypatch.setattr(preferences.os, "replace", fail)
    assert not preferences.save_language("en", path)
    assert preferences.load_language(path) == "ja"
    assert list(path.parent.iterdir()) == [path]


def test_preference_locations(tmp_path, monkeypatch):
    from photo_date_restore.gui import preferences
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(preferences.sys, "platform", "darwin")
    assert preferences.preference_path() == tmp_path / "Library/Application Support/Photo Date Restore/preferences.json"
    monkeypatch.setattr(preferences.sys, "platform", "linux")
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    assert preferences.preference_path() == tmp_path / ".config/photo-date-restore/preferences.json"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert preferences.preference_path() == tmp_path / "photo-date-restore/preferences.json"


@pytest.mark.parametrize("mode,overwrite", [("copy", False), ("copy", True), ("in_place", True)])
@pytest.mark.parametrize("dry", [True, False])
@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("zone", ["", "Asia/Tokyo"])
def test_gui_matches_cli_options(tmp_path, mode, overwrite, dry, strict, zone):
    from dataclasses import fields
    settings = _valid_settings(tmp_path)
    settings.save_mode, settings.dry_run = mode, dry
    settings.strict_json_match, settings.timezone = strict, zone
    settings.overwrite_output = overwrite
    args = [settings.input_dir, "--exiftool", "exiftool"]
    if mode == "copy":
        args += ["--output", settings.output_dir]
        if settings.overwrite_output:
            args.append("--overwrite-output")
    else:
        args.append("--in-place")
    if strict:
        args.append("--strict-json-match")
    if zone:
        args += ["--timezone", zone]
    if not dry:
        args.append("--apply")
    parsed = build_parser().parse_args(args)
    expected = pipeline.Options(**{f.name: getattr(parsed, f.name) for f in fields(pipeline.Options)})
    assert support.build_options(settings, "exiftool") == expected


@pytest.mark.parametrize("link", [False, True])
@pytest.mark.parametrize("kind", ["protected_root", "protected_child", "protected_parent", "report_input", "report_sources",
                                   "copy_equal", "copy_nested", "copy_parent", "copy_sources"])
def test_gui_resolved_paths(tmp_path, monkeypatch, link, kind):
    settings = _valid_settings(tmp_path)
    protected = tmp_path / "sources"
    (protected / "album").mkdir(parents=True)
    monkeypatch.setattr(pipeline, "PROTECTED_SOURCES_ROOT", protected)
    source = Path(settings.input_dir)
    target = {
        "protected_root": protected, "protected_child": protected / "album", "protected_parent": tmp_path,
        "report_input": source, "report_sources": protected,
        "copy_equal": source, "copy_nested": source / "child", "copy_parent": tmp_path,
        "copy_sources": protected,
    }[kind]
    if link:
        alias = tmp_path / "alias"
        alias.symlink_to(target, target_is_directory=True)
        target = alias
    settings.language = "ja"
    settings.save_mode = "in_place"
    if kind.startswith("report"):
        settings.write_report = True
        settings.report_path = str(target / "r.csv")
    elif kind.startswith("copy"):
        settings.save_mode = "copy"
        settings.output_dir = str(target)
    else:
        settings.input_dir = str(target)
    with pytest.raises(GuiValidationError) as exc:
        support.validate_settings(settings)
    assert "フォルダ" in str(exc.value) or "sources/" in str(exc.value) or "レポート" in str(exc.value)
    if settings.write_report:
        assert "report path must be outside" in str(exc.value)
        assert not Path(settings.report_path).exists()

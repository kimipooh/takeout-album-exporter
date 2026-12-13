"""In-place acceptance with synthetic media and real ExifTool in temporary folders."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess

import pytest

from conftest import requires_exiftool
from photo_date_restore import exiftool_client as et, mediawrite, pipeline

# One black 16 x 16 frame generated with ffmpeg's color source.
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAgAAAQABAAD//gAPTGF2YzYzLjEuMTAyAP/bAEMACAQEBAQEBQUFBQUFBgYGBgYGBgYGBgYGBgcH"
    "BwgICAcHBwYGBwcICAgICQkJCAgICAkJCgoKDAwLCw4ODhERFP/EAEsAAQEAAAAAAAAAAAAAAAAAAAAIAQEAAAAAAAAA"
    "AAAAAAAAAAAAEAEAAAAAAAAAAAAAAAAAAAAAEQEAAAAAAAAAAAAAAAAAAAAA/8AAEQgAEAAQAwEiAAIRAAMRAP/aAAwDAQACEQMRAD8An8AH/9k="
)
STAMP = 1577836800
LOCAL = "2020:01:01 09:00:00"


def snapshot(folder):
    return {p.relative_to(folder): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in folder.rglob("*") if p.is_file()}


def photo(folder, name="sample.jpg", content=JPEG, sidecar=True):
    path = folder / name
    path.write_bytes(content)
    os.utime(path, (1000000000, 1000000000))
    if sidecar:
        (folder / (name + ".json")).write_text(json.dumps({
            "title": name, "photoTakenTime": {"timestamp": str(STAMP)}
        }), encoding="utf-8")
    return path


@requires_exiftool
@pytest.mark.parametrize("failure", ["write", "verification", "restore", "read", "previous_backup"])
def test_recovery(tmp_path, monkeypatch, failure):
    path = photo(tmp_path)
    backup = path.with_name(path.name + "_original")
    if failure == "previous_backup":
        backup.write_bytes(b"earlier recovery data")
    before = snapshot(tmp_path)
    attempts = []

    if failure == "write":
        write = et.write_tags

        def fail_after_write(*args, **kwargs):
            result = write(*args, **kwargs)
            assert result.success and backup.exists() and path.read_bytes() != JPEG
            result.success = False
            result.stderr = "write failed"
            return result

        monkeypatch.setattr(et, "write_tags", fail_after_write)
    elif failure == "read":
        read = et.read_tags

        def fail_read(*args, **kwargs):
            if backup.exists():
                raise et.ExifToolError("read-back failed")
            return read(*args, **kwargs)

        monkeypatch.setattr(et, "read_tags", fail_read)
    else:
        monkeypatch.setattr(mediawrite, "_verify", lambda *a: False)
    if failure == "restore":
        def fail_restore(target):
            attempts.append(target)
            raise PermissionError("recovery denied")

        monkeypatch.setattr(et, "restore_original", fail_restore)

    row, = pipeline.run(pipeline.Options(tmp_path, in_place=True, apply=True, timezone="Asia/Tokyo"))
    assert row["result"] == "ERROR" and row["metadata_result"] == "FAILED"
    assert row["status"] in {"VERIFY_FAILED", "ERROR"}
    if failure in {"restore", "previous_backup"}:
        assert str(backup) in row["error"]
    if failure == "restore":
        assert attempts == [path]
        assert "recovery denied" in row["error"] and "verification failed" in row["error"]
        assert backup.read_bytes() == JPEG and path.read_bytes() != JPEG
        assert backup.stat().st_mtime_ns == before[path.relative_to(tmp_path)][1]
    else:
        assert snapshot(tmp_path) == before
        if failure != "previous_backup":
            assert row["status"] == "VERIFY_FAILED"
            assert ("write failed" if failure == "write" else "read-back") in row["error"]


@requires_exiftool
def test_restore_failure_without_write_error_continues(tmp_path, monkeypatch):
    paths = [photo(tmp_path, name) for name in ("a.jpg", "b.jpg")]

    def fail_write(file_type, target, *args, **kwargs):
        shutil.copyfile(target, str(target) + "_original")
        return mediawrite.WriteOutcome(attempted=True, error=None if target == paths[0] else "")

    def fail_restore(target):
        raise OSError("recovery denied")

    monkeypatch.setattr(pipeline, "write_media_datetime", fail_write)
    monkeypatch.setattr(et, "restore_original", fail_restore)
    rows = pipeline.run(pipeline.Options(tmp_path, in_place=True, apply=True, timezone="Asia/Tokyo"))
    assert sorted(Path(row["file"]) for row in rows) == paths
    for row in rows:
        path = Path(row["file"])
        backup = path.with_name(path.name + "_original")
        assert row["status"] == "VERIFY_FAILED" and row["result"] == "ERROR"
        assert str(backup) in row["error"] and "recovery denied" in row["error"]
        assert backup.read_bytes() == JPEG


@pytest.fixture
def gui(tmp_path, monkeypatch):
    import tkinter as tk
    from photo_date_restore.gui import app

    if not hasattr(tk, "TkVersion"):
        pytest.skip("Tk is unavailable")
    root = tk.Tk()
    root.withdraw()
    errors, prompts = [], []
    monkeypatch.setattr(app.messagebox, "showerror", lambda *args: errors.append(args))
    monkeypatch.setattr(app.messagebox, "showinfo", lambda *args: prompts.append(args))
    monkeypatch.setattr(app.messagebox, "askyesno", lambda *args: prompts.append(args) or False)
    confirm = app.confirm_in_place
    monkeypatch.setattr(app, "confirm_in_place", lambda *args: prompts.append(args) or False)
    controller = app.PhotoDateRestoreApp(root, tmp_path / "prefs.json")
    folder = tmp_path / "アルバム"
    folder.mkdir()
    controller.input_dir.set(str(folder))
    controller.output_dir.set(str(tmp_path / "out"))
    controller.timezone.set("Asia/Tokyo")
    controller.original_confirm = confirm
    controller.errors = errors
    controller.prompts = prompts
    yield controller
    for timer in root.tk.call("after", "info"):
        root.after_cancel(timer)
    root.destroy()


def finish(gui):
    import time
    deadline = time.monotonic() + 20
    while gui.cancel_event is not None and time.monotonic() < deadline:
        gui.root.update()
        time.sleep(.01)
    assert gui.cancel_event is None
    gui.root.update()
    return gui.log.get("1.0", "end")


@requires_exiftool
@pytest.mark.parametrize("lang", ["en", "ja"])
@pytest.mark.parametrize("mode", ["copy", "in_place"])
@pytest.mark.parametrize("dry", [True, False])
def test_controller_matrix(gui, tmp_path, monkeypatch, lang, mode, dry):
    from photo_date_restore.gui import app, support
    from photo_date_restore.gui.i18n import tr

    folder = Path(gui.input_dir.get())
    path = photo(folder)
    output = Path(gui.output_dir.get())
    gui.language_buttons[lang == "ja"].invoke()
    gui.mode_buttons[mode == "in_place"].invoke()
    gui.dry_run.set(dry)
    if mode == "in_place":
        gui.output_dir.set("" if lang == "en" else str(path))
        gui.overwrite_output.set(True)
    before = snapshot(folder)
    report = tmp_path / "report.jsonl"
    gui.report_path.set(str(report))
    gui.report_format.set("jsonl")
    gui.write_report.set(True)
    captured, confirmations, opened = [], [], []
    run = pipeline.run

    def record(opts, **kwargs):
        captured.append(opts)
        return run(opts, **kwargs)

    def approve(root, settings):
        assert gui.start_button.instate(["disabled"])
        assert str(folder.resolve()) in support.confirmation_text(settings)[1]
        confirmations.append(settings)
        gui._start()
        return True

    monkeypatch.setattr(pipeline, "run", record)
    monkeypatch.setattr(app, "confirm_in_place", approve)
    monkeypatch.setattr(support, "open_in_finder", opened.append)
    gui._start()
    assert all(w.instate(["disabled"]) for w in [gui.start_button, *gui.mode_buttons, *gui.language_buttons])
    gui._start()
    gui.input_dir.set("edited")
    gui.output_dir.set("edited")
    logs = finish(gui)
    assert gui.errors == gui.prompts == []
    assert len(confirmations) == int(mode == "in_place" and not dry)
    assert len(captured) == 1
    assert captured[0] == pipeline.Options(folder.resolve(), in_place=mode == "in_place", apply=not dry,
                                           output=output.resolve() if mode == "copy" else None,
                                           timezone="Asia/Tokyo", exiftool_path=support.locate_exiftool())
    assert gui.status.get() == tr(lang, "complete")
    assert tr(lang, "results") in logs
    assert tr(lang, "status.JSON_TIME_USED") in logs
    assert tr(lang, "report_saved", path=report.resolve()) in logs
    row = json.loads(report.read_text())
    assert row["result"] == ("PLANNED" if dry else "CHANGED")
    after = snapshot(folder)
    assert set(before) == set(after)
    assert before[path.with_suffix(".jpg.json").relative_to(folder)] == after[path.with_suffix(".jpg.json").relative_to(folder)]
    if dry or mode == "copy":
        assert before == after
    if dry or mode == "in_place":
        assert not output.exists()
    if not dry:
        target = path if mode == "in_place" else output / path.name
        assert target.stat().st_mtime == STAMP and target.read_bytes() != JPEG
        assert et.read_tags(target)["EXIF:DateTimeOriginal"] == LOCAL
        assert not list(tmp_path.rglob("*_original"))
    gui.mode_buttons[mode != "in_place"].invoke()
    gui.language_buttons[lang != "ja"].invoke()
    next_lang = "ja" if lang == "en" else "en"
    assert gui.log.get("1.0", "end") == logs
    assert gui.status.get() == tr(next_lang, "complete")
    assert gui.open_output_button.cget("text") == tr(next_lang, "open_" + mode)
    gui.open_output_button.invoke()
    assert opened == [output.resolve() if mode == "copy" else folder.resolve()]


def test_idle_language_and_modes(gui, tmp_path):
    from photo_date_restore.gui import app

    assert gui.language.get() == "en"
    assert [button.cget("text") for button in gui.language_buttons] == ["English", "日本語"]
    gui.write_report.set(True)
    gui._set_report_widgets_state()
    gui.report_path.set(str(tmp_path / "audit.csv"))
    gui.strict_json_match.set(True)
    gui.overwrite_output.set(True)
    gui.dry_run.set(False)
    before = gui._settings()
    log = gui.log.get("1.0", "end")
    gui.language_buttons[1].invoke()
    before.language = "ja"
    assert gui._settings() == before
    assert gui.log.get("1.0", "end") == log
    assert gui.start_button.cget("text") == "開始"
    assert gui.help_menu.entrycget(0, "label") == "Photo Date Restore の使い方"
    gui.mode_buttons[1].invoke()
    controls = [gui.output_entry, gui.output_select, gui.overwrite_check]
    assert gui.dry_run.get() and all(w.instate(["disabled"]) for w in controls)
    assert gui.notice.grid_info() and gui.report_entry.instate(["!disabled"])
    gui.mode_buttons[0].invoke()
    assert all(w.instate(["!disabled"]) for w in controls)
    assert not gui.notice.grid_info()
    before.dry_run = True
    assert gui._settings() == before
    gui.mode_buttons[1].invoke()
    gui.dry_run.set(False)
    assert json.loads(gui.preference_path.read_text()) == {"language": "ja"}
    new = app.PhotoDateRestoreApp(gui.root, gui.preference_path)
    assert new.language.get() == "ja" and new.start_button.cget("text") == "開始"
    assert new.save_mode.get() == "copy" and new.dry_run.get()


@pytest.mark.parametrize("action", ["cancel", "escape", "close", "return"])
def test_decline_dialog(gui, tmp_path, monkeypatch, action):
    from photo_date_restore.gui import app

    folder = Path(gui.input_dir.get()) / ("長い日本語" * 14)
    folder.mkdir()
    photo(folder)
    alias = tmp_path / "link"
    alias.symlink_to(folder, target_is_directory=True)
    gui.input_dir.set(str(alias))
    gui.mode_buttons[1].invoke()
    gui.language_buttons[1].invoke()
    gui.dry_run.set(False)
    gui.write_report.set(True)
    gui.report_path.set(str(tmp_path / "new/report.csv"))
    before = snapshot(tmp_path)
    calls = []
    focus = []

    # Exercise the actual commands and bindings without mapping or waiting on a modal window.
    monkeypatch.setattr(app.tk.Toplevel, "wait_visibility", lambda dialog: dialog.withdraw())
    monkeypatch.setattr(app.tk.Toplevel, "grab_set", lambda dialog: None)
    monkeypatch.setattr(app.ttk.Button, "focus_set", lambda button: focus.append(button))

    bindings = {}
    bind = app.tk.Misc.bind

    def capture(widget, event=None, callback=None, add=None):
        if callback and event in ("<Escape>", "<Return>"):
            bindings[widget, event] = callback
        return bind(widget, event, callback, add)

    monkeypatch.setattr(app.tk.Misc, "bind", capture)

    def dismiss(dialog):
        calls.append(dialog.title())
        assert gui.start_button.instate(["disabled"])
        gui._start()
        cancel = focus[-1]
        assert cancel.cget("text") == "キャンセル"
        assert str(cancel.cget("default")) == "active"
        widgets = cancel.master.winfo_children()
        assert widgets[-1].cget("text") == "変換元を更新"
        path = widgets[1].winfo_children()[-1]
        assert str(folder.resolve()) in path.get("1.0", "end") and path.cget("wrap") == "char"
        if action == "cancel":
            cancel.invoke()
        elif action == "close":
            dialog.tk.call(dialog.protocol("WM_DELETE_WINDOW"))
        else:
            widget, event = (cancel, "<Return>") if action == "return" else (dialog, "<Escape>")
            assert widget.bind(event)
            bindings[widget, event](None)
        assert not dialog.winfo_exists()

    monkeypatch.setattr(gui.root, "wait_window", dismiss)
    monkeypatch.setattr(app, "confirm_in_place", gui.original_confirm)
    monkeypatch.setattr(app.support, "locate_exiftool", lambda: pytest.fail("started before consent"))
    for _ in range(2):
        gui._start()
        assert gui.start_button.instate(["!disabled"])
        assert gui.cancel_event is None
    assert calls == ["変換元のファイルを直接更新しますか？"] * 2
    assert gui.errors == gui.prompts == []
    assert snapshot(tmp_path) == before
    assert not (tmp_path / "new").exists()


@requires_exiftool
def test_report_refusal_and_failure(gui, tmp_path, monkeypatch):
    from photo_date_restore.gui import app

    folder = Path(gui.input_dir.get())
    path = photo(folder)
    existing = tmp_path / "existing.csv"
    existing.write_bytes(b"original")
    gui.write_report.set(True)
    gui.report_path.set(str(existing))
    gui.mode_buttons[1].invoke()
    gui.dry_run.set(False)
    calls = []
    monkeypatch.setattr(app, "confirm_in_place", lambda *a: calls.append("update") or True)
    before = snapshot(tmp_path)
    gui._start()
    assert calls == ["update"] and gui.prompts == [("Replace existing report?", str(existing.resolve()))]
    assert snapshot(tmp_path) == before and gui.cancel_event is None
    monkeypatch.setattr(app.messagebox, "askyesno", lambda *a: calls.append("replace") or True)
    run = pipeline.run

    def record(*args, **kwargs):
        calls.append("run")
        return run(*args, **kwargs)

    def fail(*args, **kwargs):
        assert kwargs["overwrite"]
        calls.append("save")
        raise OSError("disk full")

    monkeypatch.setattr(pipeline, "run", record)
    monkeypatch.setattr(app.report, "save_report", fail)
    gui._start()
    logs = finish(gui)
    assert calls == ["update", "update", "replace", "run", "save"]
    assert existing.read_bytes() == b"original"
    assert path.stat().st_mtime == STAMP
    assert "changed: 1" in logs and "disk full" in logs and "disk full" in gui.errors[0][1]


@requires_exiftool
@pytest.mark.parametrize("lang", ["en", "ja"])
def test_cancel_after_first_file(gui, tmp_path, monkeypatch, lang):
    import threading
    from photo_date_restore.gui import app
    from photo_date_restore.gui.i18n import tr

    folder = Path(gui.input_dir.get())
    photos = [photo(folder, name) for name in ("a.jpg", "b.jpg")]
    gui.language_buttons[lang == "ja"].invoke()
    gui.mode_buttons[1].invoke()
    gui.dry_run.set(False)
    gui.write_report.set(True)
    output = tmp_path / "partial.jsonl"
    gui.report_format.set("jsonl")
    gui.report_path.set(str(output))
    monkeypatch.setattr(app, "confirm_in_place", lambda *a: True)
    first = threading.Event()
    run = pipeline.run

    def pause_after_first(opts, **kwargs):
        def pause(index, row):
            first.set()
            kwargs["cancel_event"].wait(10)
        kwargs["file_progress"] = pause
        return run(opts, **kwargs)

    monkeypatch.setattr(pipeline, "run", pause_after_first)
    gui._start()
    assert first.wait(10)
    gui.cancel_button.invoke()
    logs = finish(gui)
    assert tr(lang, "remain") in logs and tr(lang, "finalized") in logs
    row = json.loads(output.read_text())
    assert row["result"] == "CHANGED" and not gui.errors
    for path in photos:
        if str(path) == row["file"]:
            assert path.stat().st_mtime == STAMP and path.read_bytes() != JPEG
        else:
            assert path.stat().st_mtime == 1000000000 and path.read_bytes() == JPEG
    assert not list(folder.glob("*_original"))


def tiff():
    # A single uncompressed 8-bit pixel, little-endian TIFF.
    entries = [(256, 1), (257, 1), (258, 8), (259, 1), (262, 1),
               (273, 8 + 2 + 9 * 12 + 4), (277, 1), (278, 1), (279, 1)]
    return (struct.pack("<2sHIH", b"II", 42, 8, len(entries)) +
            b"".join(struct.pack("<HHII", tag, 3, 1, value) for tag, value in entries) +
            bytes(5))


@requires_exiftool
def test_real_writes_and_idempotency(tmp_path, monkeypatch):
    files = [photo(tmp_path), photo(tmp_path, "one.tiff", tiff())]
    before = snapshot(tmp_path)
    def dimensions(path):
        # TIFF dimensions are in IFD0, JPEG dimensions in File.
        output = subprocess.check_output(["exiftool", "-j", "-ImageWidth", "-ImageHeight", str(path)])
        tags = json.loads(output)[0]
        return tags["ImageWidth"], tags["ImageHeight"]

    original_dims = {p: dimensions(p) for p in files}
    assert list(original_dims.values()) == [(16, 16), (1, 1)]
    writes = []
    write = et.write_tags

    def count(target, *args, **kwargs):
        writes.append(target)
        return write(target, *args, **kwargs)

    monkeypatch.setattr(et, "write_tags", count)
    opts = pipeline.Options(tmp_path, in_place=True, apply=True, timezone="Asia/Tokyo")
    rows = pipeline.run(opts)
    assert len(rows) == 2 and all(r["metadata_result"] == "DONE" for r in rows)
    assert sorted(writes) == sorted(files)
    after = snapshot(tmp_path)
    assert before.keys() == after.keys()
    for path in before:
        if path.suffix == ".json":
            assert before[path] == after[path]
        else:
            assert before[path][0] != after[path][0] and after[path][1] == STAMP * 10**9
    for path in files:
        tags = et.read_tags(path)
        assert tags["EXIF:DateTimeOriginal"] == tags["EXIF:CreateDate"] == LOCAL
        assert tags["EXIF:OffsetTimeOriginal"] == "+09:00"
        assert tags["File:FileType"] == ("JPEG" if path.suffix == ".jpg" else "TIFF")
        assert path.stat().st_size > 0 and dimensions(path) == original_dims[path]
    writes.clear()
    assert [row["status"] for row in pipeline.run(opts)] == ["NO_CHANGE", "NO_CHANGE"]
    assert not writes and snapshot(tmp_path) == after


@requires_exiftool
@pytest.mark.parametrize("scenario", ["album", "unique", "ambiguous", "strict", "unknown_zone", "video"])
def test_real_mtime_only(tmp_path, monkeypatch, scenario):
    if scenario == "video":
        if not shutil.which("ffmpeg"):
            pytest.skip("ffmpeg is needed to generate a video")
        path = photo(tmp_path, "test.mp4", b"")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=black:s=16x16",
                        "-frames:v", "1", "-c:v", "mpeg4", str(path)], check=True)
        assert et.read_tags(path)["File:FileType"] == "MP4"
    elif scenario == "unknown_zone":
        path = photo(tmp_path)
    else:
        path = photo(tmp_path, sidecar=scenario != "album")
        if scenario == "album":
            photo(tmp_path, "held.jpg", sidecar=False)
        elif scenario in ("ambiguous", "strict"):
            photo(tmp_path, "sample(1).jpg", sidecar=False)
        for p in tmp_path.glob("*.jpg"):
            args = [f"-EXIF:DateTimeOriginal={LOCAL}"]
            if p.name != "held.jpg":
                args.append("-EXIF:OffsetTimeOriginal=+09:00")
            assert et.write_tags(p, args).success
            et.discard_original_backup(p)

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected metadata write")

    monkeypatch.setattr(et, "write_tags", forbidden)
    before = snapshot(tmp_path)
    opts = pipeline.Options(tmp_path, in_place=True, apply=True, strict_json_match=scenario == "strict",
                            timezone="Asia/Tokyo" if scenario == "video" else None)
    rows = pipeline.run(opts)
    after = snapshot(tmp_path)
    assert before.keys() == after.keys()
    assert len(rows) == sum(name.suffix != ".json" for name in before)
    for name in before:
        assert before[name][0] == after[name][0]
        if name.suffix == ".json" or name.name == "held.jpg" or scenario == "strict":
            assert before[name] == after[name]
        else:
            assert after[name][1] == STAMP * 10**9 != before[name][1]
    for row in rows:
        if scenario in ("ambiguous", "strict"):
            assert row["json_match_state"] == "SHARED"
            assert row["status"] == ("AMBIGUOUS_JSON" if scenario == "strict"
                                     else "EXIF_TZ_RESOLVED_AMBIGUOUS_JSON")
        elif scenario == "album":
            if Path(row["file"]).name == "held.jpg":
                assert row["review_reason"] == "TIMEZONE_UNRESOLVED"
            else:
                assert row["status"] == "EXIF_TZ_RESOLVED_NO_JSON"
        elif scenario == "unknown_zone":
            assert row["status"] == "JSON_TIME_MTIME_ONLY"
        elif scenario == "unique":
            assert et.read_tags(path)["EXIF:DateTimeOriginal"] == LOCAL
        else:
            assert row["media_type"] == "video" and row["mtime_result"] == "DONE"


@requires_exiftool
def test_finder_path_and_restore_error_in_log(gui, tmp_path, monkeypatch):
    from photo_date_restore.gui import app, support

    binary = shutil.which("exiftool")
    monkeypatch.setattr(support, "EXIFTOOL_FALLBACK_PATHS", (binary,))
    monkeypatch.setenv("PATH", os.defpath)
    folder = Path(gui.input_dir.get())
    path = photo(folder)
    gui.language_buttons[1].invoke()
    gui.mode_buttons[1].invoke()
    gui.verbose.set(False)
    gui.dry_run.set(False)
    monkeypatch.setattr(app, "confirm_in_place", lambda *a: True)
    monkeypatch.setattr(mediawrite, "_verify", lambda *a: False)

    def fail_restore(target):
        raise PermissionError("recovery denied")

    monkeypatch.setattr(et, "restore_original", fail_restore)
    gui._start()
    logs = finish(gui)
    assert "エラー" in gui.status.get()
    assert "recovery denied" in logs and str(path) + "_original" in logs
    assert "エラー　1" in logs and "変更済み　0" in logs
    assert path.with_name(path.name + "_original").read_bytes() == JPEG


def test_preflight_and_translation_failures(gui, monkeypatch):
    from photo_date_restore.gui import app, support

    monkeypatch.setattr(app.preferences, "save_language", lambda *a: False)
    gui.language_buttons[1].invoke()
    assert "言語の設定を保存できません" in gui.log.get("1.0", "end")
    gui.mode_buttons[1].invoke()
    gui.dry_run.set(False)
    gui.timezone.set("Not/AZone")
    gui._start()
    assert "タイムゾーン" in gui.errors[-1][1] and "invalid IANA timezone" in gui.errors[-1][1]
    gui.timezone.set("")
    gui.write_report.set(True)
    gui.report_path.set(str(Path(gui.input_dir.get()) / "audit.csv"))
    gui._start()
    assert "レポート" in gui.errors[-1][1] and "outside INPUT" in gui.errors[-1][1]
    assert not gui.prompts

    def missing():
        raise et.ExifToolError("test failure")

    monkeypatch.setattr(support, "locate_exiftool", missing)
    gui.dry_run.set(True)
    gui.write_report.set(False)
    gui._start()
    assert "見つかりません" in gui.errors[-1][1] and "brew install exiftool" in gui.errors[-1][1]
    assert "test failure" in gui.errors[-1][1]
    assert gui.start_button.instate(["!disabled"])


def test_declined_overwrite_stops_even_if_report_disappears(gui, tmp_path, monkeypatch):
    from photo_date_restore.gui import app

    gui.mode_buttons[1].invoke()
    gui.dry_run.set(False)
    gui.write_report.set(True)
    existing = tmp_path / "existing.csv"
    existing.write_bytes(b"previous")
    gui.report_path.set(str(existing))
    monkeypatch.setattr(app, "confirm_in_place", lambda *a: True)

    def decline(*args):
        existing.rename(tmp_path / "moved.csv")
        return False

    monkeypatch.setattr(app.messagebox, "askyesno", decline)
    monkeypatch.setattr(app.support, "locate_exiftool", lambda: pytest.fail("started after No"))
    gui._start()
    assert not existing.exists() and not gui.errors
    assert gui.cancel_event is None and gui.start_button.instate(["!disabled"])

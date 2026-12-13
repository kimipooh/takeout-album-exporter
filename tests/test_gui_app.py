"""GUI event handling tests without constructing a Tk window."""
import pytest

import queue
import sys
import threading
import types
from types import SimpleNamespace

try:
    import tkinter  # noqa: F401
except ModuleNotFoundError:
    # The test exercises queue/event methods only.  Supply import-time names
    # when the project Python was built without Tk support.
    tkinter = types.ModuleType("tkinter")
    tkinter.Tk = object
    tkinter.TclError = Exception
    tkinter.Menu = object
    tkinter.StringVar = object
    tkinter.BooleanVar = object
    for name in ("filedialog", "messagebox", "scrolledtext", "ttk"):
        module = types.ModuleType(f"tkinter.{name}")
        setattr(tkinter, name, module)
        sys.modules[f"tkinter.{name}"] = module
    sys.modules["tkinter"] = tkinter

from photo_date_restore.gui import app as gui_app
from photo_date_restore.gui.app import PhotoDateRestoreApp


class _Value:
    def __init__(self):
        self.value = None

    def set(self, value):
        self.value = value


class _Widget:
    def __init__(self):
        self.calls = []

    def configure(self, **kwargs):
        self.calls.append(kwargs)

    def stop(self):
        self.calls.append({"stop": True})


class _Root:
    def __init__(self):
        self.after_calls = []
        self.destroyed = False

    def after(self, *args):
        self.after_calls.append(args)

    def destroy(self):
        self.destroyed = True


def _bare_app():
    app = object.__new__(PhotoDateRestoreApp)
    app.root = _Root()
    app._starting = False
    app.language = SimpleNamespace(get=lambda: "en")
    app.mode_buttons = []
    app.language_buttons = []
    app.events = queue.Queue()
    app.status = _Value()
    app.progress = _Widget()
    app.cancel_button = _Widget()
    app.start_button = _Widget()
    app.open_output_button = _Widget()
    app.quit_when_idle = False
    app.logs = []
    app._append_log = app.logs.append
    return app


def test_strict_match_checkbox_label_and_default(monkeypatch, tmp_path):
    checkboxes = []

    class Widget:
        def __init__(self, *args, **kwargs):
            pass

        def grid(self, **kwargs):
            pass

        rowconfigure = columnconfigure = lambda self, *args, **kwargs: None
        configure = grid_remove = rowconfigure
        title = minsize = protocol = after = rowconfigure

    def checkbutton(*args, **kwargs):
        checkboxes.append(kwargs)
        return Widget()

    def variable(value=None):
        return SimpleNamespace(get=lambda: value)

    widget_names = ("Radiobutton", "Frame", "Label", "Entry", "Button", "LabelFrame", "Combobox", "Progressbar")
    ttk = SimpleNamespace(**{name: Widget for name in widget_names}, Checkbutton=checkbutton)
    monkeypatch.setattr(gui_app, "ttk", ttk)
    monkeypatch.setattr(gui_app, "scrolledtext", SimpleNamespace(ScrolledText=Widget))
    monkeypatch.setattr(gui_app.tk, "StringVar", variable)
    monkeypatch.setattr(gui_app.tk, "BooleanVar", variable)
    for name in ("_install_about_menu", "_set_report_widgets_state", "_check_exiftool_at_startup"):
        monkeypatch.setattr(PhotoDateRestoreApp, name, lambda self: None)
    app = PhotoDateRestoreApp(Widget(), tmp_path / "preferences.json")

    assert app.strict_json_match.get() is False
    assert [item["text"] for item in checkboxes if item["variable"] is app.strict_json_match] == [
        "Require a unique JSON match to change dates"
    ]


def test_metadata_progress_updates_reading_status_through_the_final_total():
    app = _bare_app()
    directory = __import__("pathlib").Path("/input/album")
    app.events.put(("metaprogress", directory, 0, 250))

    app._drain_queue()

    assert app.status.value == "Reading metadata: album — 0 / 250"

    app.events.put(("metaprogress", directory, 100, 250))
    app.events.put(("metaprogress", directory, 250, 250))

    app._drain_queue()

    assert "[100/250] Reading metadata..." in app.logs
    assert app.status.value == "Reading metadata: album — 250 / 250"
    assert app.progress.calls[-1] == {"value": 250}


def test_metadata_progress_bar_is_monotonic_and_other_progress_events_do_not_reconfigure_it():
    app = _bare_app()
    directory = __import__("pathlib").Path("/input/album")
    app.events.put(("metaprogress", directory, 0, 120))
    app.events.put(("metaprogress", directory, 50, 120))
    app.events.put(("metaprogress", directory, 40, 120))
    app.events.put(("metaprogress", directory, 120, 120))
    app.events.put(("progress", 1, 3, directory))
    app.events.put(("dirstart", 2, 3, directory))

    app._drain_queue()

    values = [call["value"] for call in app.progress.calls if "value" in call]
    assert values == [0, 50, 50, 120]
    assert app.status.value == "Reading 2/3: album"
    assert {"mode": "determinate", "maximum": 3, "value": 1} not in app.progress.calls


def test_analysis_progress_updates_stage_and_then_prepares_results():
    app = _bare_app()
    directory = __import__("pathlib").Path("/input/album")
    app.events.put(("metaprogress", directory, 120, 120))
    app.events.put(("analysisprogress", directory, 0, 120))
    app.events.put(("analysisprogress", directory, 50, 120))
    app.events.put(("analysisprogress", directory, 40, 120))
    app.events.put(("analysisprogress", directory, 120, 120))

    app._drain_queue()

    assert "[50/120] Analyzing metadata..." in app.logs
    assert app.status.value == "Preparing results: album"
    assert app.progress.calls[-1] == {"value": 120}
    assert {"mode": "determinate", "maximum": 120, "value": 0} in app.progress.calls
    assert [call["value"] for call in app.progress.calls if "value" in call] == [120, 0, 50, 50, 120]


def test_reset_stage_progress_starts_a_new_run_at_zero_for_the_same_directory():
    app = _bare_app()
    directory = __import__("pathlib").Path("/input/album")
    app._update_stage_progress("reading", directory, 50, 200)

    app._reset_stage_progress()
    app._update_stage_progress("reading", directory, 0, 300)

    assert app.progress.calls[-1] == {"mode": "determinate", "maximum": 300, "value": 0}


def test_drain_queue_limits_each_tick_and_preserves_all_file_events_in_order():
    app = _bare_app()
    total = gui_app.MAX_EVENTS_PER_DRAIN + 50
    for index in range(total):
        app.events.put(("file", f"file-{index}"))

    app._drain_queue()

    assert app.logs == [f"file-{index}" for index in range(gui_app.MAX_EVENTS_PER_DRAIN)]
    assert app.events.qsize() == 50
    assert app.root.after_calls

    app._drain_queue()

    assert app.logs == [f"file-{index}" for index in range(total)]
    assert app.events.empty()


def test_finish_success_has_no_completion_popup_for_normal_or_cancel(monkeypatch):
    popups = []
    monkeypatch.setattr(gui_app.messagebox, "showinfo", lambda *args: popups.append(args), raising=False)
    for cancelled in (False, True):
        app = _bare_app()
        app.running_settings = gui_app.support.GuiSettings(dry_run=True, write_report=False)
        app.cancel_event = threading.Event()
        if cancelled:
            app.cancel_event.set()
        app._finish_success([{"status": "NO_CHANGE"}])
        assert app.status.value == ("Processing cancelled." if cancelled else "Processing completed.")
    assert popups == []


def test_finish_error_still_shows_error_popup(monkeypatch):
    app = _bare_app()
    popups = []
    monkeypatch.setattr(gui_app.messagebox, "showerror", lambda *args: popups.append(args), raising=False)

    app._finish_error("Traceback\nRuntimeError: boom")

    assert app.status.value == "Failed."
    assert popups == [("Error", "RuntimeError: boom\n\nSee the log for details.")]


def test_close_while_cancelling_keeps_worker_alive_until_idle():
    app = _bare_app()
    app.cancel_event = threading.Event()
    app.cancel_event.set()

    app._on_close()

    assert app.quit_when_idle is True
    assert app.root.destroyed is False
    assert app.status.value == "Cancelling... will quit after the current file finishes."


def test_worker_report_failure_keeps_processing_summary(monkeypatch, tmp_path):
    from photo_date_restore.gui.support import GuiSettings
    app = _bare_app()
    settings = GuiSettings(input_dir=str(tmp_path / "input"), output_dir=str(tmp_path / "out"),
                           write_report=True, report_path=str(tmp_path / "r.csv"))
    app.running_settings = settings
    app.cancel_event = threading.Event()
    rows = [{"status": "NO_CHANGE", "result": "NOT_NEEDED", "needs_review": "FALSE"}]
    calls = []
    monkeypatch.setattr(gui_app.pipeline, "run", lambda *a, **kw: calls.append(kw) or rows)
    def fail(*a, **kw):
        raise OSError("disk full")
    monkeypatch.setattr(gui_app.report, "save_report", fail)
    popups = []
    monkeypatch.setattr(gui_app.messagebox, "showerror", lambda *a: popups.append(a), raising=False)
    app._worker(settings, "exiftool", app.cancel_event)
    app._drain_queue()
    assert len(calls) == 1
    assert app.status.value == "Processing completed."
    assert "  not needed: 1" in app.logs
    assert any("Media processing results above are unaffected." in line for line in app.logs)
    assert not any("Report written:" in line for line in app.logs)
    assert popups[0][0] == "Report was not saved"


def test_cancelled_worker_saves_only_finalized_rows(monkeypatch, tmp_path):
    from photo_date_restore.gui.support import GuiSettings
    app = _bare_app()
    settings = GuiSettings(input_dir=str(tmp_path / "input"), output_dir=str(tmp_path / "out"),
                           write_report=True, report_path=str(tmp_path / "r.jsonl"), report_format="jsonl")
    app.running_settings = settings
    app.cancel_event = threading.Event()
    app.cancel_event.set()
    rows = [{"status": "NO_CHANGE"}]
    monkeypatch.setattr(gui_app.pipeline, "run", lambda *a, **kw: rows)
    app._worker(settings, "exiftool", app.cancel_event)
    app._drain_queue()
    import json
    assert [json.loads(line) for line in (tmp_path / "r.jsonl").read_text().splitlines()] == rows
    assert "The report contains only processed files (finalized results)." in app.logs
    assert f"Report written: {settings.report_path}" in app.logs


@pytest.mark.parametrize("choice", ["no", "yes", "invalid"])
def test_start_report_preflight_before_worker(monkeypatch, tmp_path, choice):
    from photo_date_restore.gui.support import GuiSettings
    app = _bare_app()
    root = tmp_path / "input"
    root.mkdir()
    path = root / "r.csv" if choice == "invalid" else tmp_path / "r.csv"
    path.write_bytes(b"original")
    settings = GuiSettings(input_dir=str(root), output_dir=str(tmp_path / "out"),
                           write_report=True, report_path=str(path), strict_json_match=True)
    app._settings = lambda: settings
    app._clear_log = app.logs.clear
    app.progress.start = lambda: None
    app.cancel_event = None
    prompts, errors, starts = [], [], []
    def ask(*args):
        assert not starts
        prompts.append(args)
        return choice == "yes"
    monkeypatch.setattr(gui_app.messagebox, "askyesno", ask, raising=False)
    monkeypatch.setattr(gui_app.messagebox, "showerror", lambda *a: errors.append(a), raising=False)
    monkeypatch.setattr(gui_app.support, "locate_exiftool", lambda: "exiftool")
    monkeypatch.setattr(gui_app.threading, "Thread", lambda **kw: SimpleNamespace(start=lambda: starts.append(kw)))
    app._start()
    assert len(starts) == int(choice == "yes")
    assert bool(errors) == (choice == "invalid")
    assert len(prompts) == int(choice != "invalid")
    if errors:
        assert errors[0][0] == "Invalid settings"
    if starts:
        assert settings.overwrite_report
        assert "JSON match mode: strict" in app.logs
    assert path.read_bytes() == b"original"
    assert not (tmp_path / "out").exists()

"""Tkinter application for photo-date-restore."""
from __future__ import annotations

import queue
import threading
import traceback
from pathlib import Path
from typing import Optional

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

from .. import pipeline, report
from ..exiftool_client import ExifToolError
from . import preferences, support
from .i18n import tr


MAX_EVENTS_PER_DRAIN = 100


def confirm_in_place(root, settings: support.GuiSettings) -> bool:
    title, folder, warning, cancel_label, update_label = support.confirmation_text(settings)
    dialog = tk.Toplevel(root)
    dialog.title(title)
    dialog.transient(root)
    dialog.resizable(False, False)
    body = ttk.Frame(dialog, padding=16)
    body.grid()
    ttk.Label(body, text=title, font="TkHeadingFont").grid(row=0, columnspan=2, sticky="w")
    # Character wrapping and scrolling keep even a long, unbroken path accessible.
    path = scrolledtext.ScrolledText(body, width=54, height=4, wrap="char", font="TkDefaultFont")
    path.grid(row=1, columnspan=2, sticky="ew", pady=10)
    path.insert("1.0", folder)
    path.configure(state="disabled", takefocus=False)
    ttk.Label(body, text=warning, wraplength=440, justify="left").grid(
        row=2, columnspan=2, sticky="w", pady=(0, 14))
    approved = False

    def accept():
        nonlocal approved
        approved = True
        dialog.destroy()

    cancel = ttk.Button(body, text=cancel_label, command=dialog.destroy, default="active")
    cancel.grid(row=3, column=0, sticky="w")
    ttk.Button(body, text=update_label, command=accept).grid(row=3, column=1, sticky="e")
    dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)

    def dismiss(event):
        dialog.destroy()
        return "break"

    dialog.bind("<Escape>", dismiss)
    cancel.bind("<Return>", dismiss)
    dialog.wait_visibility()
    dialog.grab_set()
    cancel.focus_set()
    root.wait_window(dialog)
    return approved


class PhotoDateRestoreApp:
    """A small GUI wrapper around the existing pipeline."""

    def __init__(self, root: tk.Tk, preference_path: Optional[Path] = None) -> None:
        self.root = root
        self.root.title(support.APP_DISPLAY_NAME)
        self.root.minsize(720, 600)
        self.events: queue.Queue = queue.Queue()
        self.running_settings: Optional[support.GuiSettings] = None
        self.cancel_event: Optional[threading.Event] = None
        self.quit_when_idle = False
        self._starting = False
        self.preference_path = preference_path
        self.language = tk.StringVar(value=preferences.load_language(preference_path))
        self.save_mode = tk.StringVar(value="copy")
        self._labels = []
        self.input_dir = tk.StringVar()
        self.output_dir = tk.StringVar()
        self.dry_run = tk.BooleanVar(value=True)
        self.verbose = tk.BooleanVar(value=True)
        self.timezone = tk.StringVar()
        self.overwrite_output = tk.BooleanVar(value=False)
        self.strict_json_match = tk.BooleanVar(value=False)
        self.write_report = tk.BooleanVar(value=False)
        self.report_path = tk.StringVar()
        self.report_format = tk.StringVar(value="csv")
        self._idle_status = "ready"
        self.status = tk.StringVar(value=self._tr("ready"))

        self._build_widgets()
        self._install_about_menu()
        self._set_report_widgets_state()
        self._mode_changed()
        self._check_exiftool_at_startup()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._drain_queue)

    def _tr(self, key, **params):
        return tr(self.language.get(), key, **params)

    def _labelled(self, kind, parent, key, **kwargs):
        widget = kind(parent, text=self._tr(key), **kwargs)
        self._labels.append((widget, key))
        return widget

    def _build_widgets(self) -> None:
        container = ttk.Frame(self.root, padding=12)
        container.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        container.columnconfigure(1, weight=1)
        container.rowconfigure(8, weight=1)

        languages = ttk.Frame(container)
        languages.grid(row=0, columnspan=3, sticky="e", pady=(0, 4))
        ttk.Label(languages, text="Language / 言語").grid(row=0, column=0)
        self.language_buttons = []
        for column, (value, label) in enumerate((("en", "English"), ("ja", "日本語")), 1):
            button = ttk.Radiobutton(languages, variable=self.language, value=value, text=label,
                                     command=self._change_language)
            button.grid(row=0, column=column, padx=(10, 0))
            self.language_buttons.append(button)

        for row, key, variable, command in (
            (1, "input", self.input_dir, self._select_input),
            (3, "output", self.output_dir, self._select_output),
        ):
            self._labelled(ttk.Label, container, key).grid(row=row, column=0, sticky="w", padx=(0, 8))
            entry = ttk.Entry(container, textvariable=variable)
            entry.grid(row=row, column=1, sticky="ew", pady=4)
            select = self._labelled(ttk.Button, container, "select", command=command)
            select.grid(row=row, column=2, padx=(8, 0), pady=4)
            if key == "output":
                self.output_entry, self.output_select = entry, select

        self._labelled(ttk.Label, container, "save_mode").grid(row=2, column=0, sticky="w")
        modes = ttk.Frame(container)
        modes.grid(row=2, column=1, columnspan=2, sticky="w")
        self.mode_buttons = []
        for row, value in enumerate(("copy", "in_place")):
            button = self._labelled(ttk.Radiobutton, modes, value, variable=self.save_mode,
                                    value=value, command=self._mode_changed)
            button.grid(row=row, column=0, sticky="w", pady=1)
            self.mode_buttons.append(button)
        self.notice = self._labelled(ttk.Label, container, "notice", wraplength=660)
        self.notice.grid(row=4, columnspan=3, sticky="w")

        options = self._labelled(ttk.LabelFrame, container, "options", padding=10)
        options.grid(row=5, column=0, columnspan=3, sticky="ew", pady=8)
        options.columnconfigure(1, weight=1)
        for row, key, variable in ((0, "dry_run", self.dry_run), (1, "verbose", self.verbose),
                                   (3, "overwrite", self.overwrite_output), (5, "strict", self.strict_json_match)):
            checkbox = self._labelled(ttk.Checkbutton, options, key, variable=variable)
            checkbox.grid(row=row, column=0, columnspan=4, sticky="w", pady=2)
            if key == "overwrite":
                self.overwrite_check = checkbox
        self._labelled(ttk.Label, options, "timezone").grid(row=2, column=0, sticky="w", pady=2)
        ttk.Entry(options, textvariable=self.timezone).grid(row=2, column=1, columnspan=3, sticky="ew")
        self._labelled(ttk.Checkbutton, options, "report", variable=self.write_report,
                       command=self._set_report_widgets_state).grid(row=4, column=0, sticky="w", pady=2)
        self.report_entry = ttk.Entry(options, textvariable=self.report_path)
        self.report_entry.grid(row=4, column=1, sticky="ew", pady=2)
        self.report_select = self._labelled(ttk.Button, options, "select", command=self._select_report)
        self.report_select.grid(row=4, column=2, padx=(8, 0), pady=2)
        self.report_format_box = ttk.Combobox(
            options, textvariable=self.report_format, values=("csv", "jsonl"), state="readonly", width=8,
        )
        self.report_format_box.grid(row=4, column=3, padx=(8, 0), pady=2)

        buttons = ttk.Frame(container)
        buttons.grid(row=6, column=0, columnspan=3, sticky="w", pady=(0, 8))
        self.start_button = self._labelled(ttk.Button, buttons, "start", command=self._start)
        self.start_button.grid(row=0, column=0, padx=(0, 8))
        self.cancel_button = self._labelled(ttk.Button, buttons, "cancel", command=self._cancel, state="disabled")
        self.cancel_button.grid(row=0, column=1, padx=(0, 8))
        self.open_output_button = ttk.Button(
            buttons, text=self._tr("open_copy"), command=self._open_output, state="disabled",
        )
        self.open_output_button.grid(row=0, column=2)

        ttk.Label(container, textvariable=self.status, wraplength=480).grid(
            row=7, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.progress = ttk.Progressbar(container, mode="indeterminate")
        self.progress.grid(row=7, column=2, sticky="ew", pady=(0, 4))
        self.log = scrolledtext.ScrolledText(container, state="disabled", wrap="word", height=12)
        self.log.grid(row=8, column=0, columnspan=3, sticky="nsew")

    def _change_language(self) -> None:
        self._apply_language()
        if not preferences.save_language(self.language.get(), self.preference_path):
            self._append_log(self._tr("not_saved"))

    def _apply_language(self) -> None:
        for widget, key in self._labels:
            widget.configure(text=self._tr(key))
        self.menubar.entryconfigure("end", label=self._tr("help"))
        self.help_menu.entryconfigure(0, label=self._tr("instructions"))
        self.help_menu.entryconfigure(1, label=self._tr("about"))
        self.status.set(self._tr(self._idle_status))
        self._update_folder_label()

    def _update_folder_label(self) -> None:
        mode = self.running_settings.save_mode if self.running_settings else self.save_mode.get()
        self.open_output_button.configure(text=self._tr("open_" + mode))

    def _mode_changed(self) -> None:
        in_place = self.save_mode.get() == "in_place"
        for widget in (self.output_entry, self.output_select, self.overwrite_check):
            widget.configure(state="disabled" if in_place else "normal")
        if in_place:
            self.dry_run.set(True)
            self.notice.grid()
        else:
            self.notice.grid_remove()
        self._update_folder_label()

    def _set_start_enabled(self, enabled: bool) -> None:
        for widget in (self.start_button, *self.language_buttons, *self.mode_buttons):
            widget.configure(state="normal" if enabled else "disabled")

    def _settings(self) -> support.GuiSettings:
        return support.GuiSettings(
            save_mode=self.save_mode.get(),
            language=self.language.get(),
            input_dir=self.input_dir.get(),
            output_dir=self.output_dir.get(),
            dry_run=self.dry_run.get(),
            verbose=self.verbose.get(),
            timezone=self.timezone.get(),
            overwrite_output=self.overwrite_output.get(),
            strict_json_match=self.strict_json_match.get(),
            write_report=self.write_report.get(),
            report_path=self.report_path.get(),
            report_format=self.report_format.get(),
        )

    def _install_about_menu(self) -> None:
        """Wire the macOS application About item and a portable Help fallback."""
        try:
            self.root.createcommand("tkAboutDialog", self._show_about)
        except tk.TclError:
            pass
        self.menubar = tk.Menu(self.root)
        self.help_menu = tk.Menu(self.menubar, tearoff=0)
        self.help_menu.add_command(label=self._tr("instructions"), command=self._show_help)
        self.help_menu.add_command(label=self._tr("about"), command=self._show_about)
        self.menubar.add_cascade(label=self._tr("help"), menu=self.help_menu)
        self.root.configure(menu=self.menubar)

    def _show_help(self) -> None:
        messagebox.showinfo(self._tr("instructions"), self._tr("guide"))

    def _show_about(self) -> None:
        messagebox.showinfo(self._tr("about"), "\n".join(support.about_lines(self.language.get())))

    def _set_report_widgets_state(self) -> None:
        state = "normal" if self.write_report.get() else "disabled"
        self.report_entry.configure(state=state)
        self.report_select.configure(state=state)
        self.report_format_box.configure(state="readonly" if self.write_report.get() else "disabled")

    def _select_input(self) -> None:
        value = filedialog.askdirectory()
        if value:
            self.input_dir.set(value)

    def _select_output(self) -> None:
        value = filedialog.askdirectory()
        if value:
            self.output_dir.set(value)

    def _select_report(self) -> None:
        value = filedialog.asksaveasfilename(
            defaultextension=f".{self.report_format.get()}",
            filetypes=(("CSV", "*.csv"), ("JSON Lines", "*.jsonl")),
        )
        if value:
            self.report_path.set(value)

    def _append_log(self, line: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", line.rstrip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _check_exiftool_at_startup(self) -> None:
        try:
            self._append_log(f"ExifTool: {support.locate_exiftool()}")
        except ExifToolError as exc:
            self._append_log(self._missing_message(exc))
            self._idle_status = "warning"
            self.status.set(self._tr(self._idle_status))

    def _missing_message(self, exc):
        guidance = self._tr("missing")
        return guidance if str(exc) == support.EXIFTOOL_MISSING_MESSAGE else f"{guidance}\n{exc}"

    def _start(self) -> None:
        if self._starting or self.cancel_event is not None:
            return
        self._starting = True
        self._set_start_enabled(False)
        try:
            settings = self._settings()
            support.validate_settings(settings)
            # Bind confirmation, processing and Finder to the same resolved paths.
            settings.input_dir = str(support._resolve_user_path(settings.input_dir).resolve())
            if settings.save_mode == "copy":
                settings.output_dir = str(support._resolve_user_path(settings.output_dir).resolve())
            if settings.write_report:
                settings.report_path = str(support.validated_report_path(settings))
            if settings.save_mode == "in_place" and not settings.dry_run:
                if not confirm_in_place(self.root, settings):
                    return
            if support.report_needs_confirmation(settings):
                approved = messagebox.askyesno(self._tr("replace_report"), settings.report_path)
                if not approved:
                    return
                support.approve_report_overwrite(settings, approved)
            exiftool_path = support.locate_exiftool()
        except support.GuiValidationError as exc:
            messagebox.showerror(self._tr("invalid"), str(exc))
            return
        except (OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror(self._tr("invalid"), self._tr("bad_path", error=exc))
            return
        except ExifToolError as exc:
            messagebox.showerror(self._tr("missing_title"), self._missing_message(exc))
            return
        else:
            self._launch(settings, exiftool_path)
        finally:
            self._starting = False
            if self.cancel_event is None:
                self._set_start_enabled(True)

    def _launch(self, settings, exiftool_path) -> None:
        support.enable_gui_fallback(exiftool_path)
        self.open_output_button.configure(state="disabled")
        self._clear_log()
        self._reset_stage_progress()
        self.running_settings = settings
        self._update_folder_label()
        self.cancel_event = threading.Event()
        self.cancel_button.configure(state="normal")
        self._append_log(self._tr("mode_preview" if settings.dry_run else "mode_apply"))
        self._append_log(self._tr(settings.save_mode))
        self._append_log(self._tr("match_strict" if settings.strict_json_match else "match_normal"))
        self._append_log(self._tr("log_input", path=settings.input_dir))
        if settings.save_mode == "copy":
            self._append_log(self._tr("log_output", path=settings.output_dir))
            self._append_log(self._tr("overwrite_yes" if settings.overwrite_output else "overwrite_no"))
        self._append_log(self._tr("log_zone", zone=settings.timezone.strip() or self._tr("none")))
        if settings.write_report:
            self._append_log(self._tr("log_report", path=settings.report_path, fmt=settings.report_format))
        self.status.set(self._tr("starting"))
        self.progress.configure(mode="indeterminate")
        self.progress.start()
        threading.Thread(
            target=self._worker, args=(settings, exiftool_path, self.cancel_event), daemon=True,
        ).start()

    def _cancel(self) -> None:
        if self.cancel_event is not None:
            self.cancel_event.set()
        self.cancel_button.configure(state="disabled")
        self.status.set(self._tr("cancelling"))
        self._append_log(self._tr("waiting"))

    def _worker(
        self, settings: support.GuiSettings, exiftool_path: str, cancel_event: threading.Event,
    ) -> None:
        try:
            opts = support.build_options(settings, exiftool_path)
            file_progress = None
            if settings.verbose:
                file_progress = lambda index, row: self.events.put(
                    ("file", support.progress_line(index, row, settings.language))
                )
            rows = pipeline.run(
                opts,
                progress=lambda done, total, directory: self.events.put(("progress", done, total, directory)),
                file_progress=file_progress,
                directory_start=lambda index, total, directory: self.events.put(
                    ("dirstart", index, total, directory)
                ),
                metadata_progress=lambda directory, completed, total: self.events.put(
                    ("metaprogress", directory, completed, total)
                ),
                analysis_progress=lambda directory, completed, total: self.events.put(
                    ("analysisprogress", directory, completed, total)
                ),
                cancel_event=cancel_event,
            )
        except BaseException:
            self.events.put(("error", traceback.format_exc()))
            return
        report_error = None
        if settings.write_report:
            try:
                report.save_report(
                    rows, support._resolve_user_path(settings.report_path), fmt=settings.report_format,
                    overwrite=settings.overwrite_report,
                )
            except Exception as exc:
                report_error = str(exc)
        self.events.put(("done", rows))
        if settings.write_report:
            self.events.put(("report_error", report_error) if report_error is not None else
                            ("report_saved", settings.report_path))

    def _drain_queue(self) -> None:
        try:
            for _ in range(MAX_EVENTS_PER_DRAIN):
                event = self.events.get_nowait()
                kind = event[0]
                if kind in ("progress", "dirstart"):
                    _, done, total, directory = event
                    key = "processing" if kind == "progress" else "reading"
                    self.status.set(self._tr(key, done=done, total=total, path=directory.name))
                    self._append_log(self._tr("processing" if kind == "progress" else "read_dir",
                                              done=done, total=total, path=directory))
                elif kind in ("metaprogress", "analysisprogress"):
                    _, directory, done, total = event
                    reading = kind == "metaprogress"
                    self._update_stage_progress("reading" if reading else "analyzing", directory, done, total)
                    if reading or done < total:
                        key = "meta" if reading else "analysis"
                        self.status.set(self._tr(key, done=done, total=total, path=directory.name))
                        self._append_log(self._tr(key + "_log", done=done, total=total))
                    else:
                        self.status.set(self._tr("preparing", path=directory.name))
                elif kind == "file":
                    self._append_log(event[1])
                elif kind == "done":
                    self._finish_success(event[1])
                elif kind == "report_saved":
                    self._append_log(self._tr("report_saved", path=event[1]))
                elif kind == "report_error":
                    message = self._tr("report_failure", error=event[1])
                    self._append_log(message)
                    messagebox.showerror(self._tr("report_error"), message)
                elif kind == "error":
                    self._finish_error(event[1])
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self._drain_queue)

    def _update_stage_progress(self, stage: str, directory, completed: int, total: int) -> None:
        key = (stage, directory)
        previous_key = getattr(self, "_stage_progress_key", None)
        previous_completed = getattr(self, "_stage_progress_completed", 0)
        if key != previous_key:
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=total, value=completed)
        else:
            completed = max(completed, previous_completed)
            self.progress.configure(value=completed)
        self._stage_progress_key = key
        self._stage_progress_completed = completed

    def _reset_stage_progress(self) -> None:
        self._stage_progress_key = None
        self._stage_progress_completed = 0

    def _finish_success(self, rows: list[dict]) -> None:
        settings = self.running_settings
        assert settings is not None
        self.progress.stop()
        self._append_log("")
        cancelled = self.cancel_event is not None and self.cancel_event.is_set()
        for row in rows:
            if row.get("error"):
                self._append_log(self._tr("file_error", path=row.get("file", ""), error=row["error"]))
        if cancelled:
            lines = support.cancelled_lines(rows, settings.language,
                                            settings.save_mode == "in_place" and not settings.dry_run)
        else:
            lines = support.summary_lines(rows, apply=not settings.dry_run, language=settings.language)
        for line in lines:
            self._append_log(line)
        self._idle_status = "cancelled" if cancelled else "complete"
        if not cancelled and any(row.get("result") == "ERROR" for row in rows):
            self._idle_status = "complete_errors"
        self.status.set(self._tr(self._idle_status))
        self._reset_controls()
        self.open_output_button.configure(state="normal")
        if self.quit_when_idle:
            self.root.destroy()

    def _finish_error(self, details: str) -> None:
        self.progress.stop()
        self._idle_status = "failed"
        self.status.set(self._tr(self._idle_status))
        self._append_log(self._tr("failed"))
        self._append_log(details)
        self._reset_controls()
        if self.quit_when_idle:
            self.root.destroy()
            return
        last_line = next(line for line in reversed(details.splitlines()) if line.strip())
        messagebox.showerror(self._tr("error"), self._tr("details", error=last_line))

    def _reset_controls(self) -> None:
        self.progress.stop()
        self._set_start_enabled(True)
        self.cancel_button.configure(state="disabled")
        self.cancel_event = None

    def _on_close(self) -> None:
        if self._starting:
            return
        if self.cancel_event is None:
            self.root.destroy()
            return
        if self.cancel_event.is_set():
            self.quit_when_idle = True
            self.status.set(self._tr("closing"))
            self._append_log(self._tr("will_quit"))
            return
        if not messagebox.askyesno(self._tr("quit"), self._tr("ask_quit")):
            return
        self.quit_when_idle = True
        self._cancel()

    def _open_output(self) -> None:
        settings = self.running_settings
        if settings is not None:
            path = settings.input_dir if settings.save_mode == "in_place" else settings.output_dir
            support.open_in_finder(support._resolve_user_path(path))


def run_app() -> int:
    root = tk.Tk()
    PhotoDateRestoreApp(root)
    root.mainloop()
    return 0

"""Tkinter-free helpers for the photo-date-restore GUI."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence

from .. import exiftool_client
from .. import pipeline
from .. import report
from ..pipeline import Options
from ..tz import validate_timezone_name
from .i18n import EN, tr

EXIFTOOL_FALLBACK_PATHS = ("/opt/homebrew/bin/exiftool", "/usr/local/bin/exiftool")

APP_DISPLAY_NAME = "Photo Date Restore"
APP_AUTHOR = "Kimiya Kitani"
APP_COPYRIGHT_YEAR = "2026"
APP_LICENSE = tr("en", "license")
EXIFTOOL_MISSING_MESSAGE = tr("en", "missing")


def locate_exiftool(explicit: Optional[str] = None) -> str:
    """Return an executable ExifTool path for a GUI-launched application."""
    if explicit and os.path.isfile(explicit) and os.access(explicit, os.X_OK):
        return explicit
    found = shutil.which("exiftool")
    if found:
        return found
    for path in EXIFTOOL_FALLBACK_PATHS:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    raise exiftool_client.ExifToolError(EXIFTOOL_MISSING_MESSAGE)


def enable_gui_fallback(exiftool_path: str) -> None:
    """Finder may omit Homebrew from PATH. Some pipeline reads use the bare command."""
    if exiftool_path in EXIFTOOL_FALLBACK_PATHS and not shutil.which("exiftool"):
        current = os.environ.get("PATH", os.defpath)
        os.environ["PATH"] = os.pathsep.join(filter(None, (current, str(Path(exiftool_path).parent))))


@dataclass
class GuiSettings:
    input_dir: str = ""
    output_dir: str = ""
    dry_run: bool = True
    timezone: str = ""
    overwrite_output: bool = False
    write_report: bool = False
    report_path: str = ""
    report_format: str = "csv"
    verbose: bool = True
    strict_json_match: bool = False
    overwrite_report: bool = False
    save_mode: str = "copy"
    language: str = "en"


def app_version() -> str:
    """Return the installed package version, falling back to the source value."""
    try:
        from importlib.metadata import version

        return version("photo-date-restore")
    except Exception:
        from .. import __version__

        return __version__


def project_url() -> str:
    """Repository URL from package metadata. Empty when unavailable."""
    try:
        from importlib.metadata import metadata

        entries = metadata("photo-date-restore").get_all("Project-URL") or []
        by_label = {}
        for entry in entries:
            label, _, url = entry.partition(",")
            by_label[label.strip().lower()] = url.strip()
        return by_label.get("repository") or by_label.get("homepage") or ""
    except Exception:
        return ""


def about_lines(language: str = "en") -> List[str]:
    """Tkinter-free About text used by the GUI dialog."""
    lines = [
        APP_DISPLAY_NAME,
        tr(language, "version", version=app_version()),
        "",
        f"Copyright (c) {APP_COPYRIGHT_YEAR} {APP_AUTHOR}",
        tr(language, "license"),
    ]
    url = project_url()
    if url:
        lines.extend(["", tr(language, "project"), url])
    return lines


class GuiValidationError(Exception):
    """User-correctable problem with the GUI form."""


def _resolve_user_path(value: str) -> Path:
    return Path(value).expanduser()


def _nearest_existing_ancestor(path: Path) -> Path:
    candidate = path
    while not candidate.exists() and candidate != candidate.parent:
        candidate = candidate.parent
    return candidate


def _require_creatable_parent(path: Path, language: str, key: str) -> None:
    ancestor = _nearest_existing_ancestor(path)
    if not ancestor.is_dir() or not os.access(ancestor, os.W_OK):
        raise GuiValidationError(tr(language, key, path=path))


def validate_settings(settings: GuiSettings) -> None:
    """Validate GUI inputs without creating directories or files."""
    try:
        _validate_paths(settings)
    except (OSError, ValueError, RuntimeError) as exc:
        raise GuiValidationError(tr(settings.language, "bad_path", error=exc)) from exc


def _validate_paths(settings: GuiSettings) -> None:
    lang = settings.language
    if not settings.input_dir.strip():
        raise GuiValidationError(tr(lang, "need_input"))
    input_path = _resolve_user_path(settings.input_dir)
    if not input_path.is_dir():
        raise GuiValidationError(tr(lang, "bad_input", path=input_path))

    source = input_path.resolve()
    protected = pipeline.PROTECTED_SOURCES_ROOT.resolve()
    if settings.save_mode == "in_place":
        if source == protected or protected in source.parents or (source in protected.parents and protected.is_dir()):
            raise GuiValidationError(tr(lang, "protected_input"))
    elif settings.save_mode == "copy":
        if not settings.output_dir.strip():
            raise GuiValidationError(tr(lang, "need_output"))
        output_path = _resolve_user_path(settings.output_dir)
        if output_path.exists() and not output_path.is_dir():
            raise GuiValidationError(tr(lang, "bad_output", path=output_path))
        output = output_path.resolve()
        if output == source:
            raise GuiValidationError(tr(lang, "same"))
        if source in output.parents:
            raise GuiValidationError(tr(lang, "inside_input"))
        if output in source.parents:
            raise GuiValidationError(tr(lang, "inside_output"))
        if output == protected or protected in output.parents:
            raise GuiValidationError(tr(lang, "protected_output"))
        if not output_path.exists():
            _require_creatable_parent(output_path, lang, "create_output")
    else:
        raise GuiValidationError(tr(lang, "bad_mode"))

    timezone = settings.timezone.strip()
    if timezone:
        try:
            validate_timezone_name(timezone)
        except ValueError as exc:
            raise GuiValidationError(tr(lang, "bad_zone", error=exc)) from exc

    if settings.write_report:
        if not settings.report_path.strip():
            raise GuiValidationError(tr(lang, "need_report"))
        _require_creatable_parent(_resolve_user_path(settings.report_path).parent, lang, "create_report")
        validated_report_path(settings)


def validated_report_path(settings: GuiSettings) -> Path:
    try:
        return report.validate_report_path(_resolve_user_path(settings.report_path),
                                           build_options(settings, "exiftool"))
    except (ValueError, OSError, RuntimeError) as exc:
        raise GuiValidationError(tr(settings.language, "bad_report", error=exc)) from exc


def confirmation_text(settings: GuiSettings) -> List[str]:
    lang = settings.language
    path = _resolve_user_path(settings.input_dir).resolve()
    return [tr(lang, "confirm"), tr(lang, "folder", input_path=path), tr(lang, "warning_body"),
            tr(lang, "cancel"), tr(lang, "update")]


def build_options(settings: GuiSettings, exiftool_path: str) -> Options:
    """Build the same options as the corresponding CLI invocation."""
    in_place = settings.save_mode == "in_place"
    return Options(
        input=_resolve_user_path(settings.input_dir),
        output=None if in_place else _resolve_user_path(settings.output_dir),
        in_place=in_place,
        apply=not settings.dry_run,
        timezone=settings.timezone.strip() or None,
        exiftool_path=exiftool_path,
        overwrite_output=not in_place and settings.overwrite_output,
        move_json=None,
        strict_json_match=settings.strict_json_match,
    )


def report_needs_confirmation(settings: GuiSettings) -> bool:
    """Read-only overwrite decision, after shared path validation."""
    return settings.write_report and validated_report_path(settings).exists()


def approve_report_overwrite(settings: GuiSettings, approved: bool) -> bool:
    """Return whether Start may proceed, keeping a declined run untouched."""
    if report_needs_confirmation(settings):
        if not approved:
            return False
        settings.overwrite_report = True
    return True


def progress_line(index: int, row: dict, language: str) -> str:
    status = row.get("status", "")
    reason = row.get("review_reason")
    key = f"status.{status}"
    if status == "NO_JSON" and reason in report.NO_JSON_DESCRIPTIONS:
        key = f"reason.{reason}"
    elif status == "EXIF_TZ_RESOLVED_NO_JSON" and row.get("mtime_result") == "PLANNED":
        key = "planned_no_json"
    name = row.get("relative_path") or row.get("file") or ""
    description = tr(language, key) if key in EN else status
    return f"[{index}] {name} — {description}"


def summary_lines(rows: Sequence[dict], apply: bool, language: str = "en") -> List[str]:
    """Localize shared counts, leaving status and note codes intact."""
    lines = report.summary_lines(rows, apply)
    start = lines.index("results:")
    if language == "ja":
        lines[0] = tr(language, "apply_count" if apply else "preview_count", count=len(rows))
        lines[start] = tr(language, "results")
        labels = ("changed", "planned", "not_needed", "unchanged", "errors", "review")
        for position, key in enumerate(labels, start + 1):
            count = lines[position].rsplit(": ", 1)[1]
            lines[position] = f"  {tr(language, key)}　{count}"
        if "notes:" in lines:
            lines[lines.index("notes:")] = tr(language, "notes")
    return lines[start:] + [tr(language, "explain")] + lines[:start]


def cancelled_lines(rows: Sequence[dict], language: str = "en", in_place_apply: bool = False) -> List[str]:
    """Summary block for a cancelled run."""
    lines = [tr(language, "cancelled"), tr(language, "processed", count=len(rows)),
             tr(language, "finalized")]
    if in_place_apply:
        lines.append(tr(language, "remain"))
    return lines


def open_in_finder(path: Path) -> None:
    """Open a path in Finder when running on macOS."""
    if sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)

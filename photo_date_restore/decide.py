"""The datetime decision engine. Pure function — no file I/O.

Design reference: docs/design.md §6 (decision flow), §6.3 (match tiers),
§7 (case A/B/D), §8 (timezone ladder), 2026-08-27 追補.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from .models import (
    Confidence,
    DateCandidate,
    Decision,
    MSG_TIMEZONE_REQUIRED_FOR_METADATA,
    SidecarInfo,
    Status,
    TzSource,
)
from .metaread import FALLBACK_TAGS
from .tz import DEFAULT_TZ_TOLERANCE, SIBLING_MIN_COUNT, implied_offset_seconds, round_to_quarter_hour

DEFAULT_CONFLICT_SECONDS = 60


def decide(
    existing: Optional[DateCandidate],
    sidecar: Optional[SidecarInfo],
    *,
    gps_utc: Optional[datetime] = None,
    explicit_offset_seconds: Optional[int] = None,
    sibling_offset_seconds: Optional[int] = None,
    sibling_count: int = 0,
    cli_offset_seconds: Optional[int] = None,
    conflict_seconds: int = DEFAULT_CONFLICT_SECONDS,
    tz_tolerance: int = DEFAULT_TZ_TOLERANCE,
) -> Decision:
    json_utc = sidecar.photo_taken_time if sidecar is not None else None

    if existing is None and json_utc is None:
        return Decision(status=Status.NO_DATE, planned_metadata_action="NONE", planned_mtime_action="NONE")

    if existing is not None:
        return _decide_case_a(
            existing,
            json_utc,
            gps_utc=gps_utc,
            explicit_offset_seconds=explicit_offset_seconds,
            sibling_offset_seconds=sibling_offset_seconds,
            sibling_count=sibling_count,
            cli_offset_seconds=cli_offset_seconds,
            conflict_seconds=conflict_seconds,
            tz_tolerance=tz_tolerance,
        )

    return _decide_case_b(
        json_utc,
        sibling_offset_seconds=sibling_offset_seconds,
        sibling_count=sibling_count,
        cli_offset_seconds=cli_offset_seconds,
    )


def _decide_case_a(
    existing: DateCandidate,
    json_utc: Optional[datetime],
    *,
    gps_utc: Optional[datetime],
    explicit_offset_seconds: Optional[int],
    sibling_offset_seconds: Optional[int],
    sibling_count: int,
    cli_offset_seconds: Optional[int],
    conflict_seconds: int,
    tz_tolerance: int,
) -> Decision:
    if json_utc is None:
        # No sidecar to verify against — trust the existing metadata as-is.
        return Decision(
            status=Status.OK_EXIF,
            selected_datetime=existing.value,
            selected_datetime_source=existing.source_tag,
            planned_metadata_action="NONE",
            planned_mtime_action="NONE",
        )

    delta = implied_offset_seconds(existing.value, json_utc)

    if abs(delta) <= conflict_seconds:
        return Decision(
            status=Status.EXIF_JSON_MATCH,
            selected_datetime=existing.value,
            selected_datetime_source=existing.source_tag,
            timezone_source=TzSource.NONE,
            difference_seconds=delta,
            confidence=Confidence.HIGH,
            planned_metadata_action="NONE",
            planned_mtime_action="SET",
            mtime_datetime=json_utc,
        )

    quarter = round_to_quarter_hour(delta, tz_tolerance)
    if quarter is None:
        return Decision(
            status=Status.EXIF_JSON_CONFLICT,
            selected_datetime=None,
            difference_seconds=delta,
            planned_metadata_action="NONE",
            planned_mtime_action="NONE",
            message="EXIF と JSON の差分が timezone として説明できない",
        )

    # Evidence-tier check, strongest first (design §8.2 追補の優先順:
    # EXPLICIT > GPS > INFERRED(siblings) > CLI > none).
    if explicit_offset_seconds is not None and round_to_quarter_hour(explicit_offset_seconds, tz_tolerance) == quarter:
        status, tz_source, confidence = Status.EXIF_JSON_MATCH_TZ_EXPLICIT, TzSource.EXPLICIT, Confidence.HIGH
    elif gps_utc is not None and round_to_quarter_hour(implied_offset_seconds(existing.value, gps_utc), tz_tolerance) == quarter:
        status, tz_source, confidence = Status.EXIF_JSON_MATCH_TZ_GPS, TzSource.GPS, Confidence.HIGH
    elif (
        sibling_offset_seconds is not None
        and sibling_count >= SIBLING_MIN_COUNT
        and round_to_quarter_hour(sibling_offset_seconds, tz_tolerance) == quarter
    ):
        status, tz_source, confidence = Status.EXIF_JSON_MATCH_TZ_INFERRED, TzSource.INFERRED, Confidence.MEDIUM
    elif cli_offset_seconds is not None and round_to_quarter_hour(cli_offset_seconds, tz_tolerance) == quarter:
        status, tz_source, confidence = Status.EXIF_JSON_MATCH_TZ_EXPLICIT, TzSource.CLI, Confidence.HIGH
    else:
        status, tz_source, confidence = Status.EXIF_JSON_POSSIBLE_TZ, TzSource.NONE, Confidence.LOW

    return Decision(
        status=status,
        selected_datetime=existing.value,
        selected_datetime_source=existing.source_tag,
        timezone_source=tz_source,
        timezone_offset_seconds=quarter if tz_source != TzSource.NONE else None,
        difference_seconds=delta,
        implied_offset_seconds=quarter,
        confidence=confidence,
        planned_metadata_action="NONE",  # case A never overwrites existing EXIF
        planned_mtime_action="SET",
        mtime_datetime=json_utc,
    )


def _decide_case_b(
    json_utc: Optional[datetime],
    *,
    sibling_offset_seconds: Optional[int],
    sibling_count: int,
    cli_offset_seconds: Optional[int],
) -> Decision:
    if json_utc is None:
        return Decision(status=Status.NO_DATE, planned_metadata_action="NONE", planned_mtime_action="NONE")

    offset: Optional[int] = None
    tz_source = TzSource.NONE
    if sibling_offset_seconds is not None and sibling_count >= SIBLING_MIN_COUNT:
        offset, tz_source = sibling_offset_seconds, TzSource.INFERRED
    elif cli_offset_seconds is not None:
        offset, tz_source = cli_offset_seconds, TzSource.CLI

    if offset is None:
        return Decision(
            status=Status.JSON_TIME_MTIME_ONLY,
            timezone_source=TzSource.NONE,
            planned_metadata_action="SKIP_TIMEZONE_REQUIRED",
            planned_mtime_action="SET",
            mtime_datetime=json_utc,
            message=MSG_TIMEZONE_REQUIRED_FOR_METADATA,
        )

    # Represent as a naive local wall-clock value plus its offset for writing.
    local_naive = (json_utc + timedelta(seconds=offset)).replace(tzinfo=None)
    return Decision(
        status=Status.JSON_TIME_USED,
        selected_datetime=local_naive,
        selected_datetime_source="PHOTO_TAKEN_TIME",
        timezone_source=tz_source,
        timezone_offset_seconds=offset,
        confidence=Confidence.HIGH if tz_source == TzSource.INFERRED else Confidence.MEDIUM,
        planned_metadata_action="WRITE",
        planned_mtime_action="SET",
        mtime_datetime=json_utc,
    )


def decide_ambiguous(
    existing: Optional[DateCandidate],
    candidate_sidecars: list[SidecarInfo],
    *,
    gps_utc: Optional[datetime] = None,
    explicit_offset_seconds: Optional[int] = None,
    sibling_offset_seconds: Optional[int] = None,
    sibling_count: int = 0,
    timezone_name: Optional[str] = None,
    conflict_seconds: int = DEFAULT_CONFLICT_SECONDS,
    tz_tolerance: int = DEFAULT_TZ_TOLERANCE,
    strict: bool = False,
) -> Decision:
    """Use independent file evidence only; candidates are informational only."""
    from .tz import gps_derived_offset, local_timezone_offset, MAX_TZ_OFFSET

    d = Decision(status=Status.AMBIGUOUS_JSON)
    notes = []
    reason = "NO_CAPTURE_DATETIME" if existing is None else "TIMEZONE_UNRESOLVED"
    if existing is not None:
        low_confidence = existing.source_tag in FALLBACK_TAGS
        if low_confidence:
            reason = "LOW_CONFIDENCE_CAPTURE_DATETIME"
        explicit = explicit_offset_seconds if existing.source_tag == "EXIF:DateTimeOriginal" else None
        # Reject malformed offsets rather than letting bad metadata become evidence.
        if explicit is not None and (abs(explicit) > MAX_TZ_OFFSET or explicit % 60):
            explicit = None
        gps = gps_derived_offset(existing.value, gps_utc, tz_tolerance) if gps_utc else None
        if gps_utc is not None and gps is None:
            notes.append("GPS_NOT_TZ_SHAPED")
        try:
            cli, cli_reason = local_timezone_offset(existing.value, timezone_name) if timezone_name else (None, "")
        except OverflowError:
            cli, cli_reason = None, "CAPTURE_DATETIME_OUT_OF_RANGE"
        offset, source = None, TzSource.NONE
        if low_confidence:
            pass
        elif explicit is not None and gps is not None and explicit != gps:
            reason = "EVIDENCE_CONFLICT"
        else:
            if explicit is not None:
                offset, source = explicit, TzSource.EXPLICIT
            elif gps is not None:
                offset, source = gps, TzSource.GPS
            elif sibling_offset_seconds is not None and sibling_count >= SIBLING_MIN_COUNT:
                offset, source = sibling_offset_seconds, TzSource.INFERRED
            elif cli is not None:
                offset, source = cli, TzSource.CLI
            elif cli_reason == "CAPTURE_DATETIME_OUT_OF_RANGE":
                reason = "NO_CAPTURE_DATETIME"
                notes.append(cli_reason)
            elif cli_reason:
                reason = cli_reason
            if offset is not None:
                try:
                    instant = (existing.value - timedelta(seconds=offset)).replace(tzinfo=timezone.utc)
                except OverflowError:
                    d.review_reason = "STRICT_JSON_MATCH" if strict else "NO_CAPTURE_DATETIME"
                    d.notes = ";".join([*notes, "CAPTURE_DATETIME_OUT_OF_RANGE"])
                    return d
                if timezone_name and source != TzSource.CLI and (cli_reason or cli != offset):
                    notes.append("TIMEZONE_ARG_DIFFERS")
                d.capture_datetime_utc = instant
                d.capture_datetime_basis = f"{existing.source_tag}+{source.value}"
                d.selected_datetime = existing.value
                d.selected_datetime_source = existing.source_tag
                d.timezone_offset_seconds = offset
                d.timezone_source = source
                if not strict:
                    d.status = Status.EXIF_TZ_RESOLVED_AMBIGUOUS_JSON
                    d.planned_mtime_action = "SET"
                    d.mtime_datetime = instant
                    notes.append("JSON_MATCH_UNCONFIRMED")
                reason = ""
        if len(candidate_sidecars) == 1 and candidate_sidecars[0].photo_taken_time is not None:
            candidate = candidate_sidecars[0]
            d.candidate_json_compared = candidate.path
            d.candidate_json_photo_taken_time = candidate.photo_taken_time
            if d.capture_datetime_utc is not None:
                diff = (d.capture_datetime_utc - candidate.photo_taken_time).total_seconds()
                d.candidate_json_difference_seconds = diff
                d.datetime_consistency = "MATCH_WITH_OFFSET" if abs(diff) <= conflict_seconds else "MISMATCH"
                if d.datetime_consistency == "MISMATCH":
                    notes.append("CANDIDATE_JSON_MISMATCH")
            elif round_to_quarter_hour(implied_offset_seconds(existing.value, candidate.photo_taken_time), tz_tolerance) is not None:
                d.datetime_consistency = "OFFSET_POSSIBLE"
    d.review_reason = "STRICT_JSON_MATCH" if strict else reason
    d.notes = ";".join(notes)
    return d


def decide_no_json(
    existing: Optional[DateCandidate],
    *,
    gps_utc: Optional[datetime] = None,
    explicit_offset_seconds: Optional[int] = None,
    timezone_name: Optional[str] = None,
    tz_tolerance: int = DEFAULT_TZ_TOLERANCE,
    strict: bool = False,
) -> Decision:
    """Resolve mtime from the file and requested timezone without sibling evidence."""
    if strict:
        return Decision(status=Status.NO_JSON, review_reason="STRICT_JSON_MATCH")
    decision = decide_ambiguous(
        existing, [], gps_utc=gps_utc, explicit_offset_seconds=explicit_offset_seconds,
        timezone_name=timezone_name, tz_tolerance=tz_tolerance,
    )
    if decision.status == Status.EXIF_TZ_RESOLVED_AMBIGUOUS_JSON:
        decision.status = Status.EXIF_TZ_RESOLVED_NO_JSON
        decision.notes = ";".join(note for note in decision.notes.split(";") if note != "JSON_MATCH_UNCONFIRMED")
    else:
        decision.status = Status.NO_JSON
    return decision

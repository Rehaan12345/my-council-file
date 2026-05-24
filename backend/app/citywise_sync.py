from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from psycopg.types.json import Json

from app.cfms import fetch_council_file_detail, fetch_search_results
from app.db import get_trial_connection, has_trial_db
from app.models import (
    CityWiseAttachedFile,
    CityWiseAttachment,
    CityWiseFileActivity,
    CityWiseProjectMover,
    CityWiseProjectPayload,
    CityWiseSyncChange,
    CityWiseSyncDeltaRequest,
    CityWiseSyncDeltaResponse,
    CityWiseTrialDayReport,
    CityWiseTrialReportResponse,
    CityWiseVoteMember,
    ParsedCouncilFileDetail,
)

TRIAL_SCHEMA_SQL = """
create extension if not exists "pgcrypto";

create table if not exists cfms_trial_runs (
  id uuid primary key default gen_random_uuid(),
  window_start date not null,
  window_end date not null,
  files_seen integer not null default 0,
  created_at timestamptz not null default now(),
  error_message text
);

create table if not exists cfms_trial_file_snapshots (
  file_number text primary key,
  last_changed_date date,
  payload_hash text not null,
  normalized_payload jsonb not null,
  first_detected_at timestamptz not null,
  last_detected_at timestamptz not null,
  last_change_type text not null
);

create table if not exists cfms_trial_change_events (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references cfms_trial_runs(id) on delete cascade,
  file_number text not null,
  change_type text not null,
  detected_at timestamptz not null,
  last_changed_date date,
  payload_hash text not null,
  previous_payload_hash text,
  change_reasons jsonb not null default '{}'::jsonb,
  project_payload jsonb not null
);

create table if not exists cfms_trial_failures (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references cfms_trial_runs(id) on delete cascade,
  file_number text,
  stage text not null,
  message text not null,
  created_at timestamptz not null default now()
);

create index if not exists cfms_trial_runs_window_idx
  on cfms_trial_runs (window_start asc, created_at asc);
create index if not exists cfms_trial_change_events_run_idx
  on cfms_trial_change_events (run_id, file_number);
"""


def ensure_trial_schema() -> None:
    with get_trial_connection() as connection, connection.cursor() as cursor:
        cursor.execute(TRIAL_SCHEMA_SQL)


def parse_iso_date(value: str) -> date:
    return date.fromisoformat(value)


def _window_datetimes(start_date: date, end_date: date) -> tuple[datetime, datetime]:
    window_start = datetime.combine(start_date, time.min, tzinfo=UTC)
    window_end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC) - timedelta(seconds=1)
    return window_start, window_end


def _split_name(full_name: str) -> tuple[str, str]:
    parts = full_name.split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def build_citywise_payload(detail: ParsedCouncilFileDetail, *, cfms_url: str) -> CityWiseProjectPayload:
    activities = [
        CityWiseFileActivity(
            date=activity.activity_date,
            activity=activity.description,
            attached_files=[
                CityWiseAttachedFile(
                    doc_title=document.title,
                    doc_url=document.url,
                    doc_date=document.doc_date,
                )
                for document in activity.documents
            ],
        )
        for activity in detail.activities
    ]
    attachments = [
        CityWiseAttachment(text=document.title, url=document.url, date=document.doc_date)
        for document in detail.online_docs
    ]
    vote_members = [
        CityWiseVoteMember(
            member_name=str(member.get("member_name") or ""),
            first_name=str(member.get("first_name") or ""),
            last_name=str(member.get("last_name") or ""),
            cd=str(member.get("cd")) if member.get("cd") is not None else None,
            vote=str(member.get("vote")) if member.get("vote") is not None else None,
        )
        for member in detail.vote_members
    ]
    project_movers = [
        CityWiseProjectMover(
            name=str(mover.get("name") or ""),
            first_name=str(mover.get("first_name") or ""),
            last_name=str(mover.get("last_name") or ""),
            district=str(mover.get("district")) if mover.get("district") is not None else None,
            role=str(mover.get("role") or "other"),
        )
        for mover in detail.project_movers
    ]
    primary_district = detail.districts[0] if detail.districts else None
    return CityWiseProjectPayload(
        title=detail.title,
        start_date=detail.received_at,
        last_changed_date=detail.last_changed_at,
        end_date=detail.expiration_date,
        council_district=primary_district,
        reference_numbers=detail.reference_numbers,
        mover_seconder_comment=detail.mover_seconder_comment,
        url=cfms_url,
        file_activities=activities,
        attachments=attachments,
        vote_info=detail.vote_info,
        vote_members=vote_members,
        project_movers=project_movers,
    )


def canonical_payload(payload: CityWiseProjectPayload) -> dict[str, Any]:
    return payload.model_dump(mode="json")


def compute_payload_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _document_urls(payload: dict[str, Any]) -> set[str]:
    urls = {
        str(item.get("url"))
        for item in payload.get("attachments", [])
        if isinstance(item, dict) and item.get("url")
    }
    for activity in payload.get("file_activities", []):
        if not isinstance(activity, dict):
            continue
        for document in activity.get("attached_files", []):
            if isinstance(document, dict) and document.get("doc_url"):
                urls.add(str(document["doc_url"]))
    return urls


def _activity_keys(payload: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    for activity in payload.get("file_activities", []):
        if not isinstance(activity, dict):
            continue
        activity_date = str(activity.get("date") or "")
        activity_text = str(activity.get("activity") or "")
        keys.add(f"{activity_date}|{activity_text}")
    return keys


def compute_change_reasons(
    previous_payload: dict[str, Any] | None,
    previous_last_changed_date: str | None,
    current_payload: dict[str, Any],
    current_last_changed_date: str | None,
) -> dict[str, Any]:
    previous_docs = _document_urls(previous_payload or {})
    current_docs = _document_urls(current_payload)
    previous_activities = _activity_keys(previous_payload or {})
    current_activities = _activity_keys(current_payload)
    return {
        "last_changed_date_changed": previous_last_changed_date != current_last_changed_date,
        "payload_hash_changed": previous_payload != current_payload,
        "added_document_urls": sorted(current_docs - previous_docs),
        "removed_document_urls": sorted(previous_docs - current_docs),
        "added_activities": sorted(current_activities - previous_activities),
        "removed_activities": sorted(previous_activities - current_activities),
    }


def _insert_run(start_date: date, end_date: date) -> str:
    with get_trial_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            insert into cfms_trial_runs (window_start, window_end)
            values (%s, %s)
            returning id
            """,
            (start_date.isoformat(), end_date.isoformat()),
        )
        return str(cursor.fetchone()["id"])


def _finalize_run(run_id: str, *, files_seen: int, error_message: str | None = None) -> None:
    with get_trial_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            update cfms_trial_runs
            set files_seen = %s,
                error_message = %s
            where id = %s
            """,
            (files_seen, error_message, run_id),
        )


def _record_failure(run_id: str, *, stage: str, message: str, file_number: str | None = None) -> None:
    with get_trial_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            insert into cfms_trial_failures (run_id, file_number, stage, message)
            values (%s, %s, %s, %s)
            """,
            (run_id, file_number, stage, message),
        )


def _load_snapshot(file_number: str) -> dict[str, Any] | None:
    with get_trial_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            select file_number, last_changed_date, payload_hash, normalized_payload
            from cfms_trial_file_snapshots
            where file_number = %s
            limit 1
            """,
            (file_number,),
        )
        return cursor.fetchone()


def _upsert_snapshot(
    *,
    file_number: str,
    last_changed_date: str | None,
    payload_hash: str,
    normalized_payload: dict[str, Any],
    detected_at: str,
    change_type: str,
) -> None:
    with get_trial_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            insert into cfms_trial_file_snapshots (
              file_number, last_changed_date, payload_hash, normalized_payload,
              first_detected_at, last_detected_at, last_change_type
            ) values (%s, %s, %s, %s::jsonb, %s, %s, %s)
            on conflict (file_number) do update set
              last_changed_date = excluded.last_changed_date,
              payload_hash = excluded.payload_hash,
              normalized_payload = excluded.normalized_payload,
              last_detected_at = excluded.last_detected_at,
              last_change_type = excluded.last_change_type
            """,
            (
                file_number,
                last_changed_date,
                payload_hash,
                Json(normalized_payload),
                detected_at,
                detected_at,
                change_type,
            ),
        )


def _touch_snapshot(file_number: str, detected_at: str) -> None:
    with get_trial_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            update cfms_trial_file_snapshots
            set last_detected_at = %s
            where file_number = %s
            """,
            (detected_at, file_number),
        )


def _insert_change_event(
    *,
    run_id: str,
    file_number: str,
    change_type: str,
    detected_at: str,
    last_changed_date: str | None,
    payload_hash: str,
    previous_payload_hash: str | None,
    change_reasons: dict[str, Any],
    project_payload: dict[str, Any],
) -> None:
    with get_trial_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            insert into cfms_trial_change_events (
              run_id, file_number, change_type, detected_at, last_changed_date,
              payload_hash, previous_payload_hash, change_reasons, project_payload
            ) values (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
            """,
            (
                run_id,
                file_number,
                change_type,
                detected_at,
                last_changed_date,
                payload_hash,
                previous_payload_hash,
                Json(change_reasons),
                Json(project_payload),
            ),
        )


def run_citywise_sync_delta(request: CityWiseSyncDeltaRequest) -> CityWiseSyncDeltaResponse:
    if not has_trial_db():
        raise RuntimeError("MYCIS_TRIAL_DATABASE_URL is not configured.")
    ensure_trial_schema()
    start_date = parse_iso_date(request.start_date)
    end_date = parse_iso_date(request.end_date)
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    run_id = _insert_run(start_date, end_date)
    window_start, window_end = _window_datetimes(start_date, end_date)
    files_seen = 0
    changes: list[CityWiseSyncChange] = []
    try:
        _, results = fetch_search_results(window_start, window_end)
        if request.limit is not None:
            results = results[: request.limit]
        files_seen = len(results)
        for result in results:
            detected_at = datetime.now(tz=UTC).isoformat()
            try:
                _, detail = fetch_council_file_detail(result.cfms_url)
            except Exception as error:
                _record_failure(run_id, stage="detail_fetch", file_number=result.file_number, message=str(error))
                continue
            payload_model = build_citywise_payload(detail, cfms_url=result.cfms_url)
            payload = canonical_payload(payload_model)
            payload_hash = compute_payload_hash(payload)
            previous = _load_snapshot(result.file_number)
            previous_payload = previous.get("normalized_payload") if previous else None
            previous_last_changed_date = (
                previous["last_changed_date"].isoformat() if previous and previous.get("last_changed_date") else None
            )
            previous_payload_hash = str(previous["payload_hash"]) if previous else None
            is_new = previous is None
            is_updated = (
                not is_new
                and (
                    previous_last_changed_date != detail.last_changed_at
                    or previous_payload_hash != payload_hash
                )
            )
            if not is_new and not is_updated:
                _touch_snapshot(result.file_number, detected_at)
                continue
            change_type = "new" if is_new else "updated"
            change_reasons = compute_change_reasons(
                previous_payload=previous_payload,
                previous_last_changed_date=previous_last_changed_date,
                current_payload=payload,
                current_last_changed_date=detail.last_changed_at,
            )
            _upsert_snapshot(
                file_number=result.file_number,
                last_changed_date=detail.last_changed_at,
                payload_hash=payload_hash,
                normalized_payload=payload,
                detected_at=detected_at,
                change_type=change_type,
            )
            _insert_change_event(
                run_id=run_id,
                file_number=result.file_number,
                change_type=change_type,
                detected_at=detected_at,
                last_changed_date=detail.last_changed_at,
                payload_hash=payload_hash,
                previous_payload_hash=previous_payload_hash,
                change_reasons=change_reasons,
                project_payload=payload,
            )
            changes.append(
                CityWiseSyncChange(
                    file_number=result.file_number,
                    change_type=change_type,
                    detected_at=detected_at,
                    last_changed_date=detail.last_changed_at,
                    payload_hash=payload_hash,
                    project_payload=payload_model if request.include_payload else None,
                )
            )
        _finalize_run(run_id, files_seen=files_seen)
    except Exception as error:
        _finalize_run(run_id, files_seen=files_seen, error_message=str(error))
        raise
    return CityWiseSyncDeltaResponse(
        run_id=run_id,
        window_start=start_date.isoformat(),
        window_end=end_date.isoformat(),
        files_seen=files_seen,
        changes=changes,
    )


def build_trial_report() -> CityWiseTrialReportResponse:
    if not has_trial_db():
        raise RuntimeError("MYCIS_TRIAL_DATABASE_URL is not configured.")
    ensure_trial_schema()
    with get_trial_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            select id, window_start, window_end, files_seen, error_message
            from cfms_trial_runs
            order by window_start asc, created_at asc
            """
        )
        runs = cursor.fetchall()
        cursor.execute(
            """
            select run_id, file_number, change_type, change_reasons
            from cfms_trial_change_events
            order by detected_at asc, file_number asc
            """
        )
        change_rows = cursor.fetchall()
        cursor.execute(
            """
            select run_id, file_number, stage, message
            from cfms_trial_failures
            order by created_at asc
            """
        )
        failure_rows = cursor.fetchall()

    changes_by_run: dict[str, list[dict[str, Any]]] = {}
    for row in change_rows:
        changes_by_run.setdefault(str(row["run_id"]), []).append(row)

    failures_by_run: dict[str, list[dict[str, Any]]] = {}
    for row in failure_rows:
        failures_by_run.setdefault(str(row["run_id"]), []).append(row)

    days: list[CityWiseTrialDayReport] = []
    noise_flags: list[str] = []
    for run in runs:
        run_id = str(run["id"])
        day_changes = changes_by_run.get(run_id, [])
        new_files = [str(row["file_number"]) for row in day_changes if row["change_type"] == "new"]
        updated_files = [str(row["file_number"]) for row in day_changes if row["change_type"] == "updated"]
        document_changes = {
            str(row["file_number"]): list((row["change_reasons"] or {}).get("added_document_urls") or [])
            for row in day_changes
            if (row["change_reasons"] or {}).get("added_document_urls")
        }
        for row in day_changes:
            reasons = row["change_reasons"] or {}
            if (
                row["change_type"] == "updated"
                and reasons.get("payload_hash_changed")
                and not reasons.get("last_changed_date_changed")
                and not reasons.get("added_document_urls")
                and not reasons.get("removed_document_urls")
                and not reasons.get("added_activities")
                and not reasons.get("removed_activities")
            ):
                noise_flags.append(
                    f"{run['window_start'].isoformat()}: {row['file_number']} updated only by payload hash without visible doc/activity delta"
                )
        days.append(
            CityWiseTrialDayReport(
                date=run["window_start"].isoformat(),
                run_id=run_id,
                files_seen=int(run["files_seen"] or 0),
                new_count=len(new_files),
                updated_count=len(updated_files),
                new_files=new_files,
                updated_files=updated_files,
                document_changes=document_changes,
                failures=[
                    *(
                        [{"file_number": None, "stage": "run", "message": run["error_message"]}]
                        if run.get("error_message")
                        else []
                    ),
                    *[
                    {
                        "file_number": row.get("file_number"),
                        "stage": row["stage"],
                        "message": row["message"],
                    }
                    for row in failures_by_run.get(run_id, [])
                    ],
                ],
            )
        )
    return CityWiseTrialReportResponse(
        generated_at=datetime.now(tz=UTC).isoformat(),
        total_runs=len(runs),
        days=days,
        noise_flags=noise_flags,
    )

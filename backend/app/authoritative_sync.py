from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.alerts import send_council_file_alert
from app.browser_use import BrowserUseResult, get_session_result, parse_browser_use_files, run_recent_files_task
from app.cfms import fetch_council_file_detail
from app.council import canonical_council_member_name
from app.db import get_connection
from app.matching import is_alert_candidate, matches_watched_district, matches_watched_mover, should_send_alert
from app.models import OnlineDocument
from app.models import PollResult
from app.repository import ensure_district_config, get_council_file_by_number
from app.sync_utils import compute_files_to_delete

LA_TIMEZONE = ZoneInfo("America/Los_Angeles")


@dataclass(slots=True)
class AuthoritativeSyncResult:
    poll_result: PollResult
    files_deleted: int
    browser_use_session_id: str
    browser_use_step_count: int
    synced_file_numbers: list[str]


def _window_bounds(window_days: int) -> tuple[date, date]:
    end_date = datetime.now(tz=LA_TIMEZONE).date()
    start_date = end_date - timedelta(days=window_days)
    return start_date, end_date


def _existing_recent_file_numbers(start_date: date, end_date: date) -> set[str]:
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            select file_number
            from council_files
            where coalesce(received_at, first_seen_at::date) >= %s
              and coalesce(received_at, first_seen_at::date) <= %s
            """,
            (start_date.isoformat(), end_date.isoformat()),
        )
        return {str(row["file_number"]) for row in cursor.fetchall()}


def _delete_recent_files(file_numbers: set[str], start_date: date, end_date: date) -> int:
    if not file_numbers:
        return 0
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            delete from council_files
            where file_number = any(%s)
              and coalesce(received_at, first_seen_at::date) >= %s
              and coalesce(received_at, first_seen_at::date) <= %s
            """,
            (list(file_numbers), start_date.isoformat(), end_date.isoformat()),
        )
        return cursor.rowcount


def _insert_raw_payload(run_id: str, payload_type: str, source_url: str, payload: str) -> None:
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            insert into raw_payloads (poll_run_id, payload_type, source_url, payload)
            values (%s, %s, %s, %s)
            """,
            (run_id, payload_type, source_url, payload),
        )


def _upsert_council_file(
    *,
    file_number: str,
    title: str,
    received_at: str | None,
    last_changed_at: str | None,
    status: str | None,
    movers: list[str],
    seconders: list[str],
    districts: list[str],
    initiated_by: str | None,
    cfms_url: str,
    source_row_id: str | None,
    is_in_watched_district: bool,
    is_moved_by_watched_member: bool,
    is_alert_candidate: bool,
) -> str:
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            insert into council_files (
              file_number, title, received_at, last_changed_at, status, movers, seconders,
              districts, initiated_by, cfms_url, source_row_id, is_in_watched_district,
              is_moved_by_watched_member, is_alert_candidate
            ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (file_number) do update set
              title = excluded.title,
              received_at = excluded.received_at,
              last_changed_at = excluded.last_changed_at,
              status = excluded.status,
              movers = excluded.movers,
              seconders = excluded.seconders,
              districts = excluded.districts,
              initiated_by = excluded.initiated_by,
              cfms_url = excluded.cfms_url,
              source_row_id = excluded.source_row_id,
              is_in_watched_district = excluded.is_in_watched_district,
              is_moved_by_watched_member = excluded.is_moved_by_watched_member,
              is_alert_candidate = excluded.is_alert_candidate
            returning id
            """,
            (
                file_number,
                title,
                received_at,
                last_changed_at,
                status,
                movers,
                seconders,
                districts,
                initiated_by,
                cfms_url,
                source_row_id,
                is_in_watched_district,
                is_moved_by_watched_member,
                is_alert_candidate,
            ),
        )
        return str(cursor.fetchone()["id"])


def _replace_council_file_activities(council_file_id: str, activities: list[tuple[str | None, str, list[OnlineDocument]]]) -> None:
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            "delete from council_file_activities where council_file_id = %s",
            (council_file_id,),
        )
        for index, (activity_date, description, documents) in enumerate(activities):
            cursor.execute(
                """
                insert into council_file_activities (
                  council_file_id, activity_date, description, activity_order, documents
                ) values (%s, %s, %s, %s, %s::jsonb)
                """,
                (
                    council_file_id,
                    activity_date,
                    description,
                    index,
                    json.dumps(
                        [
                            {
                                "title": document.title,
                                "url": document.url,
                                "doc_date": document.doc_date,
                            }
                            for document in documents
                        ]
                    ),
                ),
            )


def _authoritative_recent_sync_from_result(browser_result: BrowserUseResult, window_days: int = 14) -> AuthoritativeSyncResult:
    config = ensure_district_config()
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            insert into poll_runs (status, files_seen, files_inserted, alerts_sent)
            values ('success', 0, 0, 0)
            returning id
            """
        )
        run_id = str(cursor.fetchone()["id"])

    files_seen = 0
    files_inserted = 0
    alerts_sent = 0
    files_deleted = 0

    try:
        start_date, end_date = _window_bounds(window_days)
        browser_files = parse_browser_use_files(browser_result.output)
        files_seen = len(browser_files)

        _insert_raw_payload(
            run_id,
            "browser_use_recent_files",
            f"https://api.browser-use.com/api/v3/sessions/{browser_result.session_id}",
            json.dumps(
                {
                    "prompt": browser_result.prompt,
                    "sessionId": browser_result.session_id,
                    "stepCount": browser_result.step_count,
                    "output": browser_result.output,
                    "rawResponse": browser_result.raw_response,
                }
            ),
        )

        existing_recent = _existing_recent_file_numbers(start_date, end_date)
        authoritative_numbers = {item.file_number for item in browser_files}
        files_to_delete = compute_files_to_delete(existing_recent, authoritative_numbers)
        files_deleted = _delete_recent_files(files_to_delete, start_date, end_date)

        for browser_file in browser_files:
            existed_before_sync = browser_file.file_number in existing_recent
            detail_html, detail = fetch_council_file_detail(browser_file.cfms_url)
            detail_movers = [canonical_council_member_name(name) for name in detail.movers]
            detail_seconders = [canonical_council_member_name(name) for name in detail.seconders]
            in_district = matches_watched_district(detail.districts, config)
            moved_by_member = matches_watched_mover(detail_movers, config)
            alert_candidate = is_alert_candidate(detail.districts, detail_movers, config)

            _insert_raw_payload(
                run_id,
                "detail_page",
                browser_file.cfms_url,
                detail_html,
            )
            council_file_id = _upsert_council_file(
                file_number=browser_file.file_number,
                title=detail.title or browser_file.title,
                received_at=detail.received_at,
                last_changed_at=detail.last_changed_at,
                status="Direct to Council" if detail.direct_to_council else None,
                movers=detail_movers,
                seconders=detail_seconders,
                districts=detail.districts,
                initiated_by=detail.initiated_by,
                cfms_url=browser_file.cfms_url,
                source_row_id=browser_file.source_row_id,
                is_in_watched_district=in_district,
                is_moved_by_watched_member=moved_by_member,
                is_alert_candidate=alert_candidate,
            )
            _replace_council_file_activities(
                council_file_id,
                [(activity.activity_date, activity.description, activity.documents) for activity in detail.activities],
            )

            if existed_before_sync:
                continue

            files_inserted += 1
            file = get_council_file_by_number(browser_file.file_number)
            if not file or not should_send_alert(file.isAlertCandidate, file.alertSentAt):
                continue

            sent, provider_id = send_council_file_alert(file, config)
            sent_at = datetime.now(tz=UTC).isoformat() if sent else None
            with get_connection() as connection, connection.cursor() as cursor:
                cursor.execute(
                    """
                    insert into alerts (
                      council_file_id, recipient_emails, channel, provider_message_id, delivery_status, sent_at
                    ) values (%s, %s, 'email', %s, %s, %s)
                    """,
                    (
                        file.id,
                        config.alertEmails,
                        provider_id,
                        "sent" if sent else "skipped",
                        sent_at,
                    ),
                )
                if sent:
                    cursor.execute(
                        "update council_files set alert_sent_at = now() where id = %s",
                        (file.id,),
                    )
                    alerts_sent += 1

        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                update poll_runs
                set status = 'success', files_seen = %s, files_inserted = %s, alerts_sent = %s, finished_at = now()
                where id = %s
                """,
                (files_seen, files_inserted, alerts_sent, run_id),
            )
        return AuthoritativeSyncResult(
            poll_result=PollResult(
                runId=run_id,
                filesSeen=files_seen,
                filesInserted=files_inserted,
                alertsSent=alerts_sent,
                status="success",
            ),
            files_deleted=files_deleted,
            browser_use_session_id=browser_result.session_id,
            browser_use_step_count=browser_result.step_count,
            synced_file_numbers=sorted(authoritative_numbers),
        )
    except Exception as error:
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                update poll_runs
                set status = 'error', files_seen = %s, files_inserted = %s, alerts_sent = %s, error_message = %s, finished_at = now()
                where id = %s
                """,
                (files_seen, files_inserted, alerts_sent, str(error), run_id),
            )
        raise


def authoritative_recent_sync(window_days: int = 14) -> AuthoritativeSyncResult:
    start_date, end_date = _window_bounds(window_days)
    browser_result = run_recent_files_task(start_date, end_date)
    return _authoritative_recent_sync_from_result(browser_result, window_days=window_days)


def authoritative_recent_sync_from_session(session_id: str, window_days: int = 14) -> AuthoritativeSyncResult:
    browser_result = get_session_result(session_id)
    return _authoritative_recent_sync_from_result(browser_result, window_days=window_days)

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.alerts import send_council_file_alert
from app.cfms import fetch_council_file_detail, fetch_search_results
from app.config import get_poll_lookback_minutes
from app.db import get_connection
from app.matching import is_alert_candidate, matches_watched_district, matches_watched_mover, should_send_alert
from app.models import PollResult
from app.repository import ensure_district_config, get_council_file_by_number


def poll_cfms(lookback_minutes: int | None = None) -> PollResult:
    config = ensure_district_config()
    with get_connection() as connection, connection.cursor() as cursor:
        if not config.pollingEnabled:
            cursor.execute(
                """
                insert into poll_runs (status, files_seen, files_inserted, alerts_sent, error_message, finished_at)
                values ('success', 0, 0, 0, 'Polling disabled', now())
                returning id
                """
            )
            run_id = str(cursor.fetchone()["id"])
            return PollResult(runId=run_id, filesSeen=0, filesInserted=0, alertsSent=0, status="success")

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
    try:
        window_end = datetime.now(tz=UTC)
        effective_lookback_minutes = lookback_minutes or get_poll_lookback_minutes()
        window_start = window_end - timedelta(minutes=effective_lookback_minutes)
        html, results = fetch_search_results(window_start, window_end)
        files_seen = len(results)

        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                insert into raw_payloads (poll_run_id, payload_type, source_url, payload)
                values (%s, 'search_results', %s, %s)
                """,
                (
                    run_id,
                    'https://cityclerk.lacity.org/lacityclerkconnect/index.cfm?fa=vcfi.doSearch',
                    html,
                ),
            )

        for result in results:
            existing = get_council_file_by_number(result.file_number)
            if existing:
                continue

            detail_html, detail = fetch_council_file_detail(result.cfms_url)
            in_district = matches_watched_district(detail.districts, config)
            moved_by_member = matches_watched_mover(detail.movers, config)
            alert_candidate = is_alert_candidate(detail.districts, detail.movers, config)

            with get_connection() as connection, connection.cursor() as cursor:
                cursor.execute(
                    """
                    insert into raw_payloads (poll_run_id, payload_type, source_url, payload)
                    values (%s, 'detail_page', %s, %s)
                    """,
                    (run_id, result.cfms_url, detail_html),
                )
                cursor.execute(
                    """
                    insert into council_files (
                      file_number, title, received_at, last_changed_at, status, movers, seconders,
                      districts, initiated_by, cfms_url, source_row_id, is_in_watched_district,
                      is_moved_by_watched_member, is_alert_candidate
                    ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (file_number) do nothing
                    returning id
                    """,
                    (
                        result.file_number,
                        detail.title or result.title,
                        detail.received_at,
                        detail.last_changed_at or result.last_changed_at,
                        'Direct to Council' if detail.direct_to_council else None,
                        detail.movers,
                        detail.seconders,
                        detail.districts,
                        detail.initiated_by,
                        result.cfms_url,
                        result.source_row_id,
                        in_district,
                        moved_by_member,
                        alert_candidate,
                    ),
                )
                inserted = cursor.fetchone()
            if not inserted:
                continue

            files_inserted += 1
            file = get_council_file_by_number(result.file_number)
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
                        'sent' if sent else 'skipped',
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
        return PollResult(
            runId=run_id,
            filesSeen=files_seen,
            filesInserted=files_inserted,
            alertsSent=alerts_sent,
            status='success',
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

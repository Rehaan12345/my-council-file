from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from app.cfms import fetch_search_results
from app.config import get_district_config_from_env, get_poll_interval_minutes
from app.council import canonical_council_member_name, get_council_member_by_name
from app.db import get_connection, has_optional_db
from app.matching import is_alert_candidate, matches_watched_district, matches_watched_mover
from app.models import (
    CouncilFile,
    CouncilFileActivity,
    CouncilFileActivityDocument,
    CouncilFileDetail,
    DistrictConfig,
    FileListQuery,
    FileListResponse,
    StatsResponse,
    UploadCalendarData,
    UploadCalendarDay,
    WatchConfigResponse,
)
from app.utils import serialize_dateish


def normalize_activity_dates(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [serialized for item in value if (serialized := serialize_dateish(item))]


def map_council_file(row: dict) -> CouncilFile:
    return CouncilFile(
        id=str(row["id"]),
        fileNumber=row["file_number"],
        title=row["title"],
        receivedAt=serialize_dateish(row.get("received_at")),
        lastChangedAt=serialize_dateish(row.get("last_changed_at")),
        status=row.get("status"),
        movers=row.get("movers") or [],
        seconders=row.get("seconders") or [],
        districts=row.get("districts") or [],
        initiatedBy=row.get("initiated_by"),
        cfmsUrl=row["cfms_url"],
        sourceRowId=row.get("source_row_id"),
        isInWatchedDistrict=row.get("is_in_watched_district", False),
        isMovedByWatchedMember=row.get("is_moved_by_watched_member", False),
        isAlertCandidate=row.get("is_alert_candidate", False),
        firstSeenAt=serialize_dateish(row.get("first_seen_at")) or datetime.fromtimestamp(0, tz=UTC).isoformat(),
        alertSentAt=serialize_dateish(row.get("alert_sent_at")),
        activityDates=normalize_activity_dates(row.get("activity_dates")),
        activityCount=int(row.get("activity_count") or 0),
    )


def map_council_file_activity(row: dict) -> CouncilFileActivity:
    raw_documents = row.get("documents")
    documents_value = json.loads(raw_documents) if isinstance(raw_documents, str) else raw_documents
    documents = documents_value if isinstance(documents_value, list) else []
    return CouncilFileActivity(
        id=str(row["id"]),
        activityDate=serialize_dateish(row.get("activity_date")),
        description=row["description"],
        documents=[
            CouncilFileActivityDocument(
                title=str(item.get("title") or ""),
                url=str(item.get("url") or ""),
                docDate=serialize_dateish(item.get("doc_date")),
            )
            for item in documents
            if isinstance(item, dict) and item.get("title")
        ],
    )


def build_file_select_sql(where_sql: str = "true") -> str:
    return f"""
        select
          cf.*,
          coalesce(act.activity_dates, '{{}}'::date[]) as activity_dates,
          coalesce(act.activity_count, 0) as activity_count
        from council_files cf
        left join lateral (
          select
            array_agg(distinct activity_date order by activity_date desc) as activity_dates,
            count(*)::int as activity_count
          from council_file_activities
          where council_file_id = cf.id
        ) act on true
        where {where_sql}
    """


def get_file_upload_date(file: CouncilFile) -> str | None:
    return (file.receivedAt or file.firstSeenAt)[:10] if (file.receivedAt or file.firstSeenAt) else None


def is_within_last_day(value: str | None) -> bool:
    if not value:
        return False
    date_value = datetime.fromisoformat(f"{value[:10]}T00:00:00+00:00")
    return date_value >= datetime.now(tz=UTC) - timedelta(days=1)


def matches_fallback_filter(file: CouncilFile, filter_value: str) -> bool:
    if filter_value == "in-district":
        return file.isInWatchedDistrict
    if filter_value == "out-of-district":
        return not file.isInWatchedDistrict
    if filter_value == "mover-match":
        return file.isMovedByWatchedMember
    if filter_value == "alerted":
        return bool(file.alertSentAt)
    if filter_value == "last-day":
        return is_within_last_day(file.receivedAt or file.lastChangedAt)
    return True


def recompute_council_file_flags(config: DistrictConfig) -> None:
    if not has_optional_db():
        return
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute("select id, districts, movers from council_files")
        for row in cursor.fetchall():
            districts = row.get("districts") or []
            movers = row.get("movers") or []
            cursor.execute(
                """
                update council_files
                set is_in_watched_district = %s,
                    is_moved_by_watched_member = %s,
                    is_alert_candidate = %s
                where id = %s
                """,
                (
                    matches_watched_district(districts, config),
                    matches_watched_mover(movers, config),
                    is_alert_candidate(districts, movers, config),
                    row["id"],
                ),
            )


def ensure_district_config() -> DistrictConfig:
    fallback = get_district_config_from_env()
    if not has_optional_db():
        return fallback
    try:
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                insert into district_config (
                  singleton_key, watched_district, watched_member, alert_emails, polling_enabled
                ) values (%s, %s, %s, %s, %s)
                on conflict (singleton_key) do nothing
                """,
                (
                    "default",
                    fallback.watchedDistrict,
                    fallback.watchedMember,
                    fallback.alertEmails,
                    fallback.pollingEnabled,
                ),
            )
            cursor.execute(
                """
                select watched_district, watched_member, alert_emails, polling_enabled
                from district_config
                where singleton_key = %s
                limit 1
                """,
                ("default",),
            )
            row = cursor.fetchone()
            if not row:
                return fallback
            return DistrictConfig(
                watchedDistrict=row.get("watched_district") or fallback.watchedDistrict,
                watchedMember=canonical_council_member_name(row.get("watched_member") or fallback.watchedMember),
                alertEmails=row.get("alert_emails") or fallback.alertEmails,
                pollingEnabled=row.get("polling_enabled") if row.get("polling_enabled") is not None else fallback.pollingEnabled,
            )
    except Exception:
        return fallback


def get_watch_config() -> WatchConfigResponse:
    config = ensure_district_config()
    return WatchConfigResponse(**config.model_dump(), pollIntervalMinutes=get_poll_interval_minutes())


def update_district_config(watched_member: str) -> WatchConfigResponse:
    fallback = get_district_config_from_env()
    canonical_member = canonical_council_member_name(watched_member.strip())
    watched_district = (get_council_member_by_name(canonical_member) or {}).get("district", fallback.watchedDistrict)
    next_config = DistrictConfig(
        watchedDistrict=watched_district,
        watchedMember=canonical_member,
        alertEmails=fallback.alertEmails,
        pollingEnabled=fallback.pollingEnabled,
    )
    if has_optional_db():
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                insert into district_config (
                  singleton_key, watched_district, watched_member, alert_emails, polling_enabled
                ) values (%s, %s, %s, %s, %s)
                on conflict (singleton_key) do update set
                  watched_district = excluded.watched_district,
                  watched_member = excluded.watched_member,
                  updated_at = now()
                """,
                (
                    "default",
                    next_config.watchedDistrict,
                    next_config.watchedMember,
                    next_config.alertEmails,
                    next_config.pollingEnabled,
                ),
            )
        recompute_council_file_flags(next_config)
    return WatchConfigResponse(**next_config.model_dump(), pollIntervalMinutes=get_poll_interval_minutes())


def activity_date_exists_sql(date_sql: str) -> str:
    return f"""
        (
          exists (
            select 1
            from council_file_activities activity_filter
            where activity_filter.council_file_id = cf.id
              and activity_filter.activity_date = {date_sql}
          )
          or (
            not exists (
              select 1
              from council_file_activities activity_presence
              where activity_presence.council_file_id = cf.id
            )
            and coalesce(cf.received_at, cf.first_seen_at::date) = {date_sql}
          )
        )
    """


def recent_activity_exists_sql() -> str:
    return """
        (
          exists (
            select 1
            from council_file_activities activity_filter
            where activity_filter.council_file_id = cf.id
              and activity_filter.activity_date >= current_date - interval '1 day'
          )
          or (
            not exists (
              select 1
              from council_file_activities activity_presence
              where activity_presence.council_file_id = cf.id
            )
            and cf.received_at >= current_date - interval '1 day'
          )
        )
    """


def filter_where_clause(filter_value: str) -> str:
    clauses = {
        "in-district": "cf.is_in_watched_district = true",
        "out-of-district": "cf.is_in_watched_district = false",
        "mover-match": "cf.is_moved_by_watched_member = true",
        "alerted": "cf.alert_sent_at is not null",
        "last-day": recent_activity_exists_sql(),
        "all": "true",
    }
    return clauses.get(filter_value, "true")


def build_live_fallback_files(query: FileListQuery) -> FileListResponse:
    end_date = datetime.now(tz=UTC)
    start_date = end_date - timedelta(days=7)
    _, results = fetch_search_results(start_date, end_date)
    search = (query.search or "").strip().lower()
    fallback_items: list[CouncilFile] = []
    for index, item in enumerate(results):
        file = CouncilFile(
            id=f"live-{item.file_number}-{index}",
            fileNumber=item.file_number,
            title=item.title,
            receivedAt=item.last_changed_at,
            lastChangedAt=item.last_changed_at,
            status=None,
            movers=[],
            seconders=[],
            districts=[],
            initiatedBy=None,
            cfmsUrl=item.cfms_url,
            sourceRowId=item.source_row_id,
            isInWatchedDistrict=False,
            isMovedByWatchedMember=False,
            isAlertCandidate=False,
            firstSeenAt=item.last_changed_at or datetime.fromtimestamp(0, tz=UTC).isoformat(),
            alertSentAt=None,
            activityDates=[item.last_changed_at] if item.last_changed_at else [],
            activityCount=1 if item.last_changed_at else 0,
        )
        if search and search not in file.fileNumber.lower() and search not in file.title.lower():
            continue
        if query.uploaded_on and get_file_upload_date(file) != query.uploaded_on:
            continue
        if not matches_fallback_filter(file, query.filter):
            continue
        fallback_items.append(file)
    offset = (query.page - 1) * query.page_size
    return FileListResponse(
        items=fallback_items[offset : offset + query.page_size],
        page=query.page,
        pageSize=query.page_size,
        total=len(fallback_items),
    )


def list_council_files(query: FileListQuery) -> FileListResponse:
    if not has_optional_db():
        return build_live_fallback_files(query)
    try:
        offset = (query.page - 1) * query.page_size
        where_clause = filter_where_clause(query.filter)
        sql = build_file_select_sql(where_clause)
        params: list[object] = []
        if query.search and query.search.strip():
            like = f"%{query.search.strip()}%"
            sql += " and (cf.file_number ilike %s or cf.title ilike %s or coalesce(cf.initiated_by, '') ilike %s)"
            params.extend([like, like, like])
        if query.uploaded_on:
            sql += f" and {activity_date_exists_sql('%s')}"
            params.append(query.uploaded_on)
        count_sql = f"select count(*)::int as count from ({sql}) as filtered"
        sql += " order by coalesce(cf.last_changed_at, cf.received_at, cf.first_seen_at::date) desc, cf.file_number desc limit %s offset %s"
        params.extend([query.page_size, offset])
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            cursor.execute(count_sql, params[:-2])
            count_row = cursor.fetchone() or {"count": 0}
        return FileListResponse(
            items=[map_council_file(row) for row in rows],
            page=query.page,
            pageSize=query.page_size,
            total=int(count_row.get("count", 0)),
        )
    except Exception:
        return build_live_fallback_files(query)


def get_council_file_by_number(file_number: str) -> CouncilFile | None:
    if not has_optional_db():
        return None
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(f"{build_file_select_sql('cf.file_number = %s')} limit 1", (file_number,))
        row = cursor.fetchone()
    return map_council_file(row) if row else None


def get_council_file_detail_by_number(file_number: str) -> CouncilFileDetail | None:
    if not has_optional_db():
        return None
    with get_connection() as connection, connection.cursor() as cursor:
        cursor.execute(f"{build_file_select_sql('cf.file_number = %s')} limit 1", (file_number,))
        file_row = cursor.fetchone()
        if not file_row:
            return None
        cursor.execute(
            """
            select id, activity_date, description, documents
            from council_file_activities
            where council_file_id = %s
            order by activity_date desc nulls last, activity_order asc
            """,
            (file_row["id"],),
        )
        activity_rows = cursor.fetchall()
    file = map_council_file(file_row)
    return CouncilFileDetail(**file.model_dump(), activities=[map_council_file_activity(row) for row in activity_rows])


def get_stats() -> StatsResponse:
    if not has_optional_db():
        _, results = fetch_search_results(datetime.now(tz=UTC) - timedelta(days=7), datetime.now(tz=UTC))
        return StatsResponse(
            total=len(results),
            inDistrict=0,
            outOfDistrict=len(results),
            moverMatch=0,
            alerted=0,
            lastSyncAt=datetime.now(tz=UTC).isoformat(),
            lastRunStatus=None,
            lastRunError="Database is unavailable. Showing live CFMS fallback data.",
        )
    try:
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                select
                  count(*)::int as total,
                  count(*) filter (where is_in_watched_district)::int as in_district,
                  count(*) filter (where not is_in_watched_district)::int as out_of_district,
                  count(*) filter (where is_moved_by_watched_member)::int as mover_match,
                  count(*) filter (where alert_sent_at is not null)::int as alerted
                from council_files
                """
            )
            counts = cursor.fetchone() or {}
            cursor.execute(
                """
                select finished_at, status, error_message
                from poll_runs
                order by started_at desc
                limit 1
                """
            )
            last_run = cursor.fetchone() or {}
        return StatsResponse(
            total=int(counts.get("total") or 0),
            inDistrict=int(counts.get("in_district") or 0),
            outOfDistrict=int(counts.get("out_of_district") or 0),
            moverMatch=int(counts.get("mover_match") or 0),
            alerted=int(counts.get("alerted") or 0),
            lastSyncAt=serialize_dateish(last_run.get("finished_at")),
            lastRunStatus=last_run.get("status"),
            lastRunError=last_run.get("error_message"),
        )
    except Exception:
        _, results = fetch_search_results(datetime.now(tz=UTC) - timedelta(days=7), datetime.now(tz=UTC))
        return StatsResponse(
            total=len(results),
            inDistrict=0,
            outOfDistrict=len(results),
            moverMatch=0,
            alerted=0,
            lastSyncAt=datetime.now(tz=UTC).isoformat(),
            lastRunStatus=None,
            lastRunError="Database is unavailable. Showing live CFMS fallback data.",
        )


def normalize_month(value: str | None) -> str:
    if value and len(value) == 7 and value[4] == "-":
        return value
    now = datetime.now(tz=UTC)
    return f"{now.year}-{now.month:02d}"


def get_upload_calendar(month: str | None) -> UploadCalendarData:
    normalized_month = normalize_month(month)
    year, month_number = [int(part) for part in normalized_month.split("-")]
    month_start = f"{normalized_month}-01"
    if month_number == 12:
        next_month_start = f"{year + 1}-01-01"
    else:
        next_month_start = f"{year}-{month_number + 1:02d}-01"
    if not has_optional_db():
        end_date = datetime.now(tz=UTC)
        start_date = end_date - timedelta(days=31)
        _, results = fetch_search_results(start_date, end_date)
        counts: dict[str, int] = {}
        for item in results:
            date_value = (item.last_changed_at or "")[:10]
            if not date_value.startswith(normalized_month):
                continue
            counts[date_value] = counts.get(date_value, 0) + 1
        return UploadCalendarData(
            month=normalized_month,
            days=[UploadCalendarDay(date=date_value, count=count) for date_value, count in sorted(counts.items())],
        )
    try:
        with get_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                with event_dates as (
                  select council_file_id, activity_date as event_date
                  from council_file_activities
                  where activity_date is not null
                  union all
                  select cf.id as council_file_id, coalesce(cf.received_at, cf.first_seen_at::date) as event_date
                  from council_files cf
                  where not exists (
                    select 1
                    from council_file_activities activity_presence
                    where activity_presence.council_file_id = cf.id
                  )
                )
                select event_date as upload_date, count(distinct council_file_id)::int as count
                from event_dates
                where event_date >= %s
                  and event_date < %s
                group by upload_date
                order by upload_date asc
                """,
                (month_start, next_month_start),
            )
            rows = cursor.fetchall()
        return UploadCalendarData(
            month=normalized_month,
            days=[
                UploadCalendarDay(date=(serialize_dateish(row.get("upload_date")) or month_start)[:10], count=int(row.get("count") or 0))
                for row in rows
            ],
        )
    except Exception:
        return UploadCalendarData(month=normalized_month, days=[])

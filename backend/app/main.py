from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.cfms import fetch_search_results
from app.citywise_sync import build_trial_report, run_citywise_sync_delta
from app.config import get_frontend_origins, get_poll_lookback_minutes, get_poll_secret, has_database_config
from app.db import close_pool
from app.models import (
    CityWiseSyncDeltaRequest,
    DashboardFilter,
    FileListQuery,
    SearchResultDebugItem,
    SearchResultsDebugResponse,
    WatchConfigUpdateRequest,
)
from app.poller import poll_cfms
from app.repository import (
    get_council_file_detail_by_number,
    get_stats,
    get_upload_calendar,
    get_watch_config,
    list_council_files,
    update_district_config,
)

app = FastAPI(title="MyCIS API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_frontend_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
def shutdown_event() -> None:
    close_pool()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/watch-config")
def read_watch_config():
    return get_watch_config()


@app.post("/api/watch-config")
def write_watch_config(payload: WatchConfigUpdateRequest):
    watched_member = payload.watchedMember.strip()
    if not watched_member:
        raise HTTPException(status_code=400, detail="Watched councilmember is required.")
    return update_district_config(watched_member)


@app.get("/api/stats")
def read_stats():
    return get_stats()


@app.get("/api/files")
def read_files(
    filter: DashboardFilter = Query("all"),
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=100),
    search: str | None = None,
    date: str | None = None,
):
    return list_council_files(
        FileListQuery(
            filter=filter,
            page=page,
            page_size=pageSize,
            search=search,
            uploaded_on=date,
        )
    )


@app.get("/api/files/{file_number}")
def read_file(file_number: str):
    file = get_council_file_detail_by_number(file_number)
    if not file:
        raise HTTPException(status_code=404, detail="Council file not found.")
    return file


@app.get("/api/calendar")
def read_calendar(month: str | None = None):
    return get_upload_calendar(month)


def is_authorized(authorization: str | None, secret: str | None) -> bool:
    poll_secret = get_poll_secret()
    if authorization == f"Bearer {poll_secret}":
        return True
    return secret == poll_secret


@app.get("/api/cfms-search-results")
def read_cfms_search_results(
    authorization: str | None = Header(default=None),
    secret: str | None = Query(default=None),
    lookbackMinutes: int = Query(default_factory=get_poll_lookback_minutes, ge=1, le=10080),
):
    if not is_authorized(authorization, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
    end_date = datetime.now(tz=UTC)
    start_date = end_date - timedelta(minutes=lookbackMinutes)
    html, results = fetch_search_results(start_date, end_date)
    return SearchResultsDebugResponse(
        startDate=start_date.isoformat(),
        endDate=end_date.isoformat(),
        html=html,
        results=[
            SearchResultDebugItem(
                fileNumber=result.file_number,
                title=result.title,
                lastChangedAt=result.last_changed_at,
                cfmsUrl=result.cfms_url,
                sourceRowId=result.source_row_id,
            )
            for result in results
        ],
    )


@app.get("/api/poll-cfms")
def poll_cfms_get(
    authorization: str | None = Header(default=None),
    secret: str | None = Query(default=None),
    lookbackMinutes: int | None = Query(default=None, ge=1, le=10080),
):
    if not is_authorized(authorization, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
    if not has_database_config():
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured.")
    return poll_cfms(lookback_minutes=lookbackMinutes)


@app.post("/api/poll-cfms")
def poll_cfms_post(
    authorization: str | None = Header(default=None),
    secret: str | None = Query(default=None),
    lookbackMinutes: int | None = Query(default=None, ge=1, le=10080),
):
    return poll_cfms_get(
        authorization=authorization,
        secret=secret,
        lookbackMinutes=lookbackMinutes,
    )


@app.post("/api/citywise/sync-delta")
def citywise_sync_delta(
    payload: CityWiseSyncDeltaRequest,
    authorization: str | None = Header(default=None),
    secret: str | None = Query(default=None),
):
    if not is_authorized(authorization, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        return run_citywise_sync_delta(payload)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/citywise/trial-report")
def citywise_trial_report(
    authorization: str | None = Header(default=None),
    secret: str | None = Query(default=None),
):
    if not is_authorized(authorization, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        return build_trial_report()
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

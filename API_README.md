# MyCIS API README

This document describes the HTTP APIs implemented in this repository so another LLM can read the system quickly and reason about behavior, inputs, outputs, auth, and side effects without re-tracing the codebase.

## Scope

This repo exposes two API surfaces:

1. A FastAPI backend in `backend/app/main.py`.
2. A Next.js server route in `frontend/app/api/run-scraper/route.ts`.

The FastAPI backend is the real system API. The Next.js route is a thin internal proxy used by the frontend to trigger backend polling.

## High-Level Behavior

MyCIS tracks Los Angeles City Council files from CFMS and organizes them for a watched councilmember/district workflow.

Main responsibilities:

- Store and return watch configuration.
- List and filter council files for the dashboard.
- Return detailed council-file activity and attached documents.
- Aggregate dashboard stats and calendar counts.
- Poll/scrape recent CFMS data and persist new items.
- Send alerts for newly inserted matching files.
- Run a separate CityWise-style trial sync that detects normalized payload changes across date windows.

## Base URLs

Local defaults implied by the repo:

- Backend API: `http://127.0.0.1:8000`
- Frontend app: `http://localhost:3000`

The frontend normally calls the backend over HTTP using environment-configured backend URL helpers.

## Authentication Model

Authentication is only required for scraper/debug/sync endpoints.

Protected endpoints accept either:

- `Authorization: Bearer <MYCIS_POLL_SECRET>`
- Query param: `?secret=<MYCIS_POLL_SECRET>`

Protected endpoints:

- `GET /api/cfms-search-results`
- `GET /api/poll-cfms`
- `POST /api/poll-cfms`
- `POST /api/citywise/sync-delta`
- `GET /api/citywise/trial-report`

Unauthenticated endpoints:

- `GET /health`
- `GET /api/watch-config`
- `POST /api/watch-config`
- `GET /api/stats`
- `GET /api/files`
- `GET /api/files/{file_number}`
- `GET /api/calendar`
- `POST /api/run-scraper` on the frontend app

## Data Model Summary

Core council file object:

```json
{
  "id": "uuid-or-synthetic-id",
  "fileNumber": "26-0685",
  "title": "Council file title",
  "receivedAt": "2026-05-18",
  "lastChangedAt": "2026-05-20",
  "status": "Direct to Council",
  "movers": ["Councilmember A"],
  "seconders": ["Councilmember B"],
  "districts": ["14"],
  "initiatedBy": "Some department",
  "cfmsUrl": "https://cityclerk.lacity.org/...",
  "sourceRowId": "123456",
  "isInWatchedDistrict": true,
  "isMovedByWatchedMember": false,
  "isAlertCandidate": true,
  "firstSeenAt": "2026-05-20T14:31:12+00:00",
  "alertSentAt": null,
  "activityDates": ["2026-05-20", "2026-05-18"],
  "activityCount": 2
}
```

Watch config object:

```json
{
  "watchedDistrict": "14",
  "watchedMember": "Councilmember Name",
  "alertEmails": ["alerts@example.com"],
  "pollingEnabled": true,
  "pollIntervalMinutes": 60
}
```

Poll result object:

```json
{
  "runId": "uuid",
  "filesSeen": 12,
  "filesInserted": 3,
  "alertsSent": 1,
  "status": "success"
}
```

## Endpoint Reference

### `GET /health`

Purpose:

- Lightweight liveness check for the backend service.

Request:

- No parameters.
- No auth.

Response:

```json
{
  "status": "ok"
}
```

Notes:

- Does not verify database connectivity.

---

### `GET /api/watch-config`

Purpose:

- Return the current watch configuration used by filtering, matching, and polling behavior.

Request:

- No parameters.
- No auth.

Response shape:

```json
{
  "watchedDistrict": "14",
  "watchedMember": "Councilmember Name",
  "alertEmails": ["alerts@example.com"],
  "pollingEnabled": true,
  "pollIntervalMinutes": 60
}
```

Behavior:

- Reads config from the database when available.
- If the optional DB is unavailable, falls back to environment-derived defaults.
- Ensures a singleton config row exists when DB access is available.

Use cases:

- Initial dashboard config load.
- Showing the currently watched councilmember and district.

---

### `POST /api/watch-config`

Purpose:

- Change the watched councilmember and update the corresponding watched district.

Request body:

```json
{
  "watchedMember": "Councilmember Name"
}
```

Validation:

- `watchedMember` is required after trimming whitespace.
- Empty string returns `400`.

Response:

- Same shape as `GET /api/watch-config`.

Behavior:

- Canonicalizes the councilmember name.
- Looks up the district for that member.
- Stores the updated config in the singleton config row when DB access exists.
- Recomputes existing `council_files` flags:
  - `is_in_watched_district`
  - `is_moved_by_watched_member`
  - `is_alert_candidate`

Side effects:

- Updates persisted config.
- Updates derived flags for all stored council files.

Typical error:

```json
{
  "detail": "Watched councilmember is required."
}
```

---

### `GET /api/stats`

Purpose:

- Return dashboard summary counts and the latest poll run status.

Request:

- No parameters.
- No auth.

Response shape:

```json
{
  "total": 120,
  "inDistrict": 15,
  "outOfDistrict": 105,
  "moverMatch": 7,
  "alerted": 4,
  "lastSyncAt": "2026-05-24T12:00:00+00:00",
  "lastRunStatus": "success",
  "lastRunError": null
}
```

Behavior:

- Reads aggregate counts from `council_files`.
- Reads latest poll run status from `poll_runs`.
- If DB is unavailable, falls back to a live CFMS query for the last 7 days.

Fallback semantics when DB is unavailable:

- `total` becomes the number of recent live CFMS results.
- `inDistrict`, `moverMatch`, `alerted` become `0`.
- `outOfDistrict` becomes the full total.
- `lastRunStatus` becomes `null`.
- `lastRunError` explains that live fallback data is being shown.

---

### `GET /api/files`

Purpose:

- Return paginated council files for the dashboard with filtering and search.

Query parameters:

- `filter`: one of:
  - `all`
  - `in-district`
  - `out-of-district`
  - `mover-match`
  - `alerted`
  - `last-day`
- `page`: integer, minimum `1`
- `pageSize`: integer, minimum `1`, maximum `100`
- `search`: optional text search against file number, title, and `initiated_by`
- `date`: optional `YYYY-MM-DD` day filter

Example:

```text
/api/files?filter=last-day&page=1&pageSize=50&search=housing&date=2026-05-20
```

Response shape:

```json
{
  "items": [
    {
      "id": "uuid",
      "fileNumber": "26-0685",
      "title": "Council file title",
      "receivedAt": "2026-05-18",
      "lastChangedAt": "2026-05-20",
      "status": null,
      "movers": [],
      "seconders": [],
      "districts": [],
      "initiatedBy": null,
      "cfmsUrl": "https://cityclerk.lacity.org/...",
      "sourceRowId": "123",
      "isInWatchedDistrict": false,
      "isMovedByWatchedMember": false,
      "isAlertCandidate": false,
      "firstSeenAt": "2026-05-20T00:00:00+00:00",
      "alertSentAt": null,
      "activityDates": ["2026-05-20"],
      "activityCount": 1
    }
  ],
  "page": 1,
  "pageSize": 50,
  "total": 1
}
```

Filter semantics:

- `in-district`: only files where `is_in_watched_district = true`
- `out-of-district`: only files where `is_in_watched_district = false`
- `mover-match`: only files where `is_moved_by_watched_member = true`
- `alerted`: only files where `alert_sent_at is not null`
- `last-day`: files with an activity date in the last 24 hours, or files without explicit activity rows whose received date is in the last 24 hours
- `all`: no filter

Behavior:

- Uses DB-backed listing when possible.
- Sorts descending by `last_changed_at`, else `received_at`, else `first_seen_at`.
- Includes derived activity aggregates per file:
  - `activityDates`
  - `activityCount`

Fallback behavior when DB is unavailable:

- Scrapes live CFMS search results for the past 7 days.
- Builds synthetic council file objects with limited metadata.
- Search and date filtering still apply.
- Watch-related booleans become `false`.

Important limitation:

- Live fallback data is much less complete than DB-backed data. It does not include parsed detail-page fields like movers, seconders, and districts.

---

### `GET /api/files/{file_number}`

Purpose:

- Return one stored council file plus full activity history.

Path params:

- `file_number`: CFMS council file number, for example `26-0685`

Request:

- No auth.

Response shape:

```json
{
  "id": "uuid",
  "fileNumber": "26-0685",
  "title": "Council file title",
  "receivedAt": "2026-05-18",
  "lastChangedAt": "2026-05-20",
  "status": "Direct to Council",
  "movers": ["Councilmember A"],
  "seconders": ["Councilmember B"],
  "districts": ["14"],
  "initiatedBy": "Department",
  "cfmsUrl": "https://cityclerk.lacity.org/...",
  "sourceRowId": "123",
  "isInWatchedDistrict": true,
  "isMovedByWatchedMember": false,
  "isAlertCandidate": true,
  "firstSeenAt": "2026-05-20T14:31:12+00:00",
  "alertSentAt": null,
  "activityDates": ["2026-05-20", "2026-05-18"],
  "activityCount": 2,
  "activities": [
    {
      "id": "activity-uuid",
      "activityDate": "2026-05-20",
      "description": "Some CFMS activity text",
      "documents": [
        {
          "title": "Attachment title",
          "url": "https://cityclerk.lacity.org/...",
          "docDate": "2026-05-20"
        }
      ]
    }
  ]
}
```

Behavior:

- Only works against persisted DB data.
- Returns `404` if the file is not present in the database.
- Activity rows are sorted by date descending, then `activity_order` ascending.

Important limitation:

- There is no live fallback for this endpoint. If the DB is unavailable or the file was never inserted, the route returns `404`.

Typical error:

```json
{
  "detail": "Council file not found."
}
```

---

### `GET /api/calendar`

Purpose:

- Return per-day counts for a month to drive the dashboard calendar/heatmap.

Query parameters:

- `month`: optional `YYYY-MM`

Examples:

- `/api/calendar`
- `/api/calendar?month=2026-05`

Response shape:

```json
{
  "month": "2026-05",
  "days": [
    {
      "date": "2026-05-18",
      "count": 4
    },
    {
      "date": "2026-05-20",
      "count": 7
    }
  ]
}
```

Behavior:

- If `month` is missing or malformed, defaults to the current UTC month.
- In DB mode, counts distinct council files by activity date.
- Files without activity rows fall back to `received_at` or `first_seen_at`.
- In fallback mode, scrapes the last 31 days of live CFMS results and counts items by `last_changed_at`.

Limitation:

- Fallback mode only approximates upload activity and may not match DB-backed activity semantics.

---

### `GET /api/cfms-search-results`

Purpose:

- Protected debug endpoint for inspecting raw CFMS search output and the parser’s extracted rows.

Auth:

- Required.

Query parameters:

- `lookbackMinutes`: integer from `1` to `10080`
- `secret`: optional auth alternative to bearer token

Response shape:

```json
{
  "startDate": "2026-05-17T12:00:00+00:00",
  "endDate": "2026-05-24T12:00:00+00:00",
  "html": "<html>...</html>",
  "results": [
    {
      "fileNumber": "26-0685",
      "title": "Council file title",
      "lastChangedAt": "2026-05-20",
      "cfmsUrl": "https://cityclerk.lacity.org/...",
      "sourceRowId": "123"
    }
  ]
}
```

Behavior:

- Computes a window ending at current UTC time.
- Calls the CFMS search scraper for that window.
- Returns:
  - raw response HTML
  - parsed result rows

Primary use:

- Scraper debugging
- Parser validation
- Fixture collection

Security note:

- Response includes raw remote HTML. This endpoint is intended for internal use only.

Typical errors:

- `401 Unauthorized` if auth is missing or invalid

---

### `GET /api/poll-cfms`

Purpose:

- Protected ingestion endpoint that runs the primary CFMS polling workflow.

Auth:

- Required.

Query parameters:

- `lookbackMinutes`: optional integer from `1` to `10080`
- `secret`: optional auth alternative to bearer token

Response:

- `PollResult`

Example:

```json
{
  "runId": "uuid",
  "filesSeen": 12,
  "filesInserted": 3,
  "alertsSent": 1,
  "status": "success"
}
```

Behavior:

1. Loads current watch configuration.
2. Creates a `poll_runs` record.
3. If polling is disabled, records a successful no-op run and exits.
4. Scrapes CFMS search results for the requested lookback window.
5. Stores raw search HTML in `raw_payloads`.
6. For each search result:
   - skip if that file number already exists
   - fetch the detail page
   - compute district/mover/alert flags
   - store raw detail HTML in `raw_payloads`
   - insert the new `council_files` record
   - send an email alert if the file qualifies and has not been alerted before
   - insert an `alerts` row
7. Updates the `poll_runs` row with final counts and status.

Side effects:

- Writes to `poll_runs`
- Writes to `raw_payloads`
- Writes to `council_files`
- Potentially writes to `alerts`
- Potentially sends outbound alerts

Important characteristics:

- This poller only inserts files not already present by `file_number`.
- Existing files are not updated in this workflow.
- The route returns `503` if `DATABASE_URL` is not configured.

Typical errors:

- `401 Unauthorized`
- `503 {"detail":"DATABASE_URL is not configured."}`
- Unhandled scraper or DB exceptions propagate after the poll run is marked `error`

---

### `POST /api/poll-cfms`

Purpose:

- Same behavior as `GET /api/poll-cfms`.

Auth:

- Required.

Query parameters:

- Same as the GET variant.

Request body:

- None.

Behavior:

- Direct wrapper around the GET implementation.

Primary use:

- Easier triggering from browser-oriented clients or frontend server actions.

---

### `POST /api/citywise/sync-delta`

Purpose:

- Protected trial endpoint that normalizes CFMS detail data into CityWise-style project payloads and emits only `new` or `updated` payloads for a date range.

Auth:

- Required.

Request body:

```json
{
  "start_date": "2026-05-18",
  "end_date": "2026-05-18",
  "limit": 10,
  "include_payload": true
}
```

Field meanings:

- `start_date`: inclusive date in `YYYY-MM-DD`
- `end_date`: inclusive date in `YYYY-MM-DD`
- `limit`: optional cap on how many search results to process
- `include_payload`: if `false`, change records omit the large normalized payload body

Response shape:

```json
{
  "run_id": "uuid",
  "window_start": "2026-05-18",
  "window_end": "2026-05-18",
  "files_seen": 4,
  "changes": [
    {
      "file_number": "26-0685",
      "change_type": "new",
      "detected_at": "2026-05-24T12:00:00+00:00",
      "last_changed_date": "2026-05-20",
      "payload_hash": "sha256hex",
      "project_payload": {
        "title": "Council file title",
        "start_date": "2026-05-18",
        "last_changed_date": "2026-05-20",
        "end_date": null,
        "council_district": "14",
        "reference_numbers": null,
        "mover_seconder_comment": null,
        "url": "https://cityclerk.lacity.org/...",
        "file_activities": [],
        "attachments": [],
        "vote_info": {},
        "vote_members": [],
        "project_movers": []
      }
    }
  ]
}
```

Behavior:

1. Requires a separate trial database config: `MYCIS_TRIAL_DATABASE_URL`.
2. Ensures the trial schema exists.
3. Fetches CFMS search results for the requested date window.
4. For each file:
   - fetch detail page
   - build a normalized CityWise-style payload
   - compute a canonical SHA-256 payload hash
   - compare against previously stored snapshot for that file number
   - if unchanged, only touch the snapshot timestamp
   - if new or changed, upsert snapshot and record a change event
5. Returns only changed records.

Change detection rules:

- `new`: file number has no prior snapshot
- `updated`: either:
  - `last_changed_date` changed, or
  - normalized payload hash changed

Persisted trial tables:

- `cfms_trial_runs`
- `cfms_trial_file_snapshots`
- `cfms_trial_change_events`
- `cfms_trial_failures`

Typical errors:

- `401 Unauthorized`
- `400` if `end_date < start_date`
- `503` if `MYCIS_TRIAL_DATABASE_URL` is not configured

Use cases:

- Downstream sync prototype
- Payload-delta detection
- Measuring noise/stability in normalized CFMS data

---

### `GET /api/citywise/trial-report`

Purpose:

- Protected reporting endpoint that summarizes historical CityWise trial runs.

Auth:

- Required.

Request:

- No body.
- Optional `secret` query auth alternative.

Response shape:

```json
{
  "generated_at": "2026-05-24T12:00:00+00:00",
  "total_runs": 5,
  "days": [
    {
      "date": "2026-05-18",
      "run_id": "uuid",
      "files_seen": 4,
      "new_count": 2,
      "updated_count": 1,
      "new_files": ["26-0685"],
      "updated_files": ["26-0450"],
      "document_changes": {
        "26-0450": ["https://cityclerk.lacity.org/..."]
      },
      "failures": []
    }
  ],
  "noise_flags": [
    "2026-05-18: 26-0450 updated only by payload hash without visible doc/activity delta"
  ]
}
```

Behavior:

- Loads all trial runs, trial change events, and recorded failures.
- Groups them by run/day.
- Summarizes:
  - files seen
  - new file count
  - updated file count
  - exact new and updated file numbers
  - document URL additions
  - run-level and file-level failures
- Produces `noise_flags` for updates where:
  - payload hash changed
  - but last changed date did not
  - and there was no visible added/removed document or activity delta

Primary use:

- Evaluate whether the trial sync is emitting meaningful changes or noisy ones.

Typical errors:

- `401 Unauthorized`
- `503` if `MYCIS_TRIAL_DATABASE_URL` is not configured

---

### `POST /api/run-scraper` (frontend route)

Purpose:

- Frontend-owned proxy endpoint that triggers backend polling with the configured secret.

Location:

- Implemented in the Next.js app, not the FastAPI backend.

Effective flow:

1. Reads `MYCIS_POLL_SECRET` from runtime env or `.env` files.
2. Calls backend `POST /api/poll-cfms`.
3. Forces `lookbackMinutes=10080` (7 days).
4. Returns backend JSON or a normalized error object.

Request:

- No body required.
- No explicit client auth required because the route itself injects backend auth.

Response on success:

- Same `PollResult` shape returned by backend polling.

Response on failure:

```json
{
  "error": "Unable to run scraper."
}
```

or:

```json
{
  "error": "Specific backend detail message"
}
```

Use cases:

- Trigger scrape from the UI without exposing the backend secret to the browser.

Important limitation:

- This route is a convenience wrapper, not a source of truth. The backend `POST /api/poll-cfms` remains the real ingestion endpoint.

## Operational Notes

### Database dependency levels

There are effectively three operating modes:

1. Full DB mode:
   - dashboard routes return persisted, enriched data
   - polling and alerts work
2. Live fallback mode:
   - some read routes still work by scraping recent CFMS results directly
   - returned data is much less complete
3. Trial sync mode:
   - separate from normal DB mode
   - requires `MYCIS_TRIAL_DATABASE_URL`

### Which routes support fallback?

Routes with live fallback behavior:

- `GET /api/stats`
- `GET /api/files`
- `GET /api/calendar`

Routes without live fallback:

- `GET /api/files/{file_number}`
- `GET|POST /api/poll-cfms`
- all CityWise trial endpoints

### Time handling

- Polling windows are computed in UTC.
- `lookbackMinutes` is capped at `10080` minutes, which is 7 days.
- Calendar month fallback defaults to the current UTC month when input is invalid.

### Polling behavior detail

The main poller is insert-only for `council_files`:

- If a file number already exists, that item is skipped.
- The poller does not refresh or overwrite existing stored files.

This matters if another system expects polling to mutate historical records. In the current implementation, it does not.

## Suggested Mental Model For Another LLM

If you need to reason about this API quickly, use this model:

- `watch-config` controls who is being watched.
- `stats`, `files`, `calendar`, and `files/{id}` are dashboard read APIs.
- `poll-cfms` is the main ingestion job.
- `cfms-search-results` is a scraper/debug route.
- `citywise/sync-delta` is a separate experimental delta feed, not the main dashboard ingestion path.
- `citywise/trial-report` helps evaluate the quality of that experimental delta feed.
- `run-scraper` is just a frontend proxy to `poll-cfms`.

## Suggested Future Documentation Additions

This README documents current behavior, but these additions would make the API easier for automated consumers:

- Explicit OpenAPI examples for each endpoint
- Exact environment variable reference
- Database schema diagram
- Alert delivery provider behavior
- Rate-limit and retry expectations for CFMS scraping

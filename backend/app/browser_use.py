from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import date

import httpx

from app.config import get_browser_use_api_key

BROWSER_USE_API_BASE_URL = "https://api.browser-use.com/api/v3"
CFMS_HOME_URL = "https://cityclerk.lacity.org/lacityclerkconnect/"


@dataclass(slots=True)
class BrowserUseCouncilFile:
    file_number: str
    title: str
    cfms_url: str
    source_row_id: str | None


@dataclass(slots=True)
class BrowserUseResult:
    session_id: str
    status: str
    is_task_successful: bool
    step_count: int
    output: dict[str, object]
    raw_response: dict[str, object]
    prompt: str


def build_recent_files_prompt(start_date: date, end_date: date) -> str:
    start_label = start_date.strftime("%m/%d/%Y")
    end_label = end_date.strftime("%m/%d/%Y")
    return (
        f"Open {CFMS_HOME_URL}. Use the Council File advanced search and set "
        f"Date Received / Introduced from {start_label} through {end_label}. "
        "Collect every result across all result pages. Return only structured output. "
        "For each result, include the council file number as file_number, the displayed title, "
        "the absolute council file detail URL as cfms_url, and the source row id if visible as source_row_id. "
        "Do not browse unrelated pages. Do not summarize."
    )


def recent_files_output_schema() -> dict[str, object]:
    file_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "file_number": {"type": "string"},
            "title": {"type": "string"},
            "cfms_url": {"type": "string"},
            "source_row_id": {"type": ["string", "null"]},
        },
        "required": ["file_number", "title", "cfms_url", "source_row_id"],
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "files": {"type": "array", "items": file_schema},
        },
        "required": ["files"],
    }


def parse_browser_use_files(output: dict[str, object]) -> list[BrowserUseCouncilFile]:
    raw_files = output.get("files")
    if not isinstance(raw_files, list):
        raise RuntimeError("Browser Use response did not include a files list.")

    files: list[BrowserUseCouncilFile] = []
    seen_numbers: set[str] = set()
    for item in raw_files:
        if not isinstance(item, dict):
            continue
        file_number = str(item.get("file_number") or "").strip()
        title = str(item.get("title") or "").strip()
        cfms_url = str(item.get("cfms_url") or "").strip()
        source_row_id_value = item.get("source_row_id")
        source_row_id = str(source_row_id_value).strip() if source_row_id_value not in (None, "") else None
        if not file_number or not title or not cfms_url:
            continue
        if file_number in seen_numbers:
            continue
        seen_numbers.add(file_number)
        files.append(
            BrowserUseCouncilFile(
                file_number=file_number,
                title=title,
                cfms_url=cfms_url,
                source_row_id=source_row_id,
            )
        )

    if not files:
        raise RuntimeError("Browser Use returned zero council files for the requested window.")
    return files


def _headers() -> dict[str, str]:
    return {
        "X-Browser-Use-API-Key": get_browser_use_api_key(),
        "Content-Type": "application/json",
    }


def run_recent_files_task(start_date: date, end_date: date, timeout_seconds: int = 480) -> BrowserUseResult:
    prompt = build_recent_files_prompt(start_date, end_date)
    payload = {
        "task": prompt,
        "model": "bu-mini",
        "keepAlive": False,
        "proxyCountryCode": "us",
        "outputSchema": recent_files_output_schema(),
        "enableRecording": False,
        "cacheScript": False,
    }
    with httpx.Client(timeout=60.0) as client:
        response = client.post(f"{BROWSER_USE_API_BASE_URL}/sessions", headers=_headers(), json=payload)
        response.raise_for_status()
        session = response.json()
        session_id = str(session["id"])

        deadline = time.monotonic() + timeout_seconds
        while True:
            status = str(session.get("status") or "")
            if status in {"stopped", "timed_out", "error"}:
                break
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Browser Use session {session_id} did not finish within {timeout_seconds} seconds.")
            time.sleep(3)
            poll_response = client.get(f"{BROWSER_USE_API_BASE_URL}/sessions/{session_id}", headers=_headers())
            poll_response.raise_for_status()
            session = poll_response.json()

    status = str(session.get("status") or "")
    is_task_successful = bool(session.get("isTaskSuccessful"))
    output = session.get("output")
    if not isinstance(output, dict):
        raise RuntimeError(f"Browser Use session {session_id} returned invalid output: {json.dumps(session)}")
    if status != "stopped" or not is_task_successful:
        raise RuntimeError(
            "Browser Use task did not complete successfully: "
            f"status={status}, success={is_task_successful}, last_step={session.get('lastStepSummary')}"
        )

    return BrowserUseResult(
        session_id=session_id,
        status=status,
        is_task_successful=is_task_successful,
        step_count=int(session.get("stepCount") or 0),
        output=output,
        raw_response=session,
        prompt=prompt,
    )


def get_session_result(session_id: str) -> BrowserUseResult:
    with httpx.Client(timeout=60.0) as client:
        response = client.get(f"{BROWSER_USE_API_BASE_URL}/sessions/{session_id}", headers=_headers())
        response.raise_for_status()
        session = response.json()

    status = str(session.get("status") or "")
    is_task_successful = bool(session.get("isTaskSuccessful"))
    output = session.get("output")
    if status != "stopped" or not is_task_successful or not isinstance(output, dict):
        raise RuntimeError(
            "Browser Use session is not ready for reuse: "
            f"status={status}, success={is_task_successful}, last_step={session.get('lastStepSummary')}"
        )

    return BrowserUseResult(
        session_id=session_id,
        status=status,
        is_task_successful=is_task_successful,
        step_count=int(session.get("stepCount") or 0),
        output=output,
        raw_response=session,
        prompt="[reused existing Browser Use session]",
    )

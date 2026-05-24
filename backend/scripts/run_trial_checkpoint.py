from __future__ import annotations

import argparse
import json
import os
from datetime import date

import httpx

FRIDAY_DATE = "2026-05-22"
SATURDAY_DATE = "2026-05-23"


def run_friday(base_url: str, secret: str) -> dict:
    response = httpx.post(
        f"{base_url.rstrip('/')}/api/citywise/sync-delta",
        params={"secret": secret},
        json={
            "start_date": FRIDAY_DATE,
            "end_date": FRIDAY_DATE,
            "include_payload": False,
        },
        timeout=120.0,
    )
    response.raise_for_status()
    return response.json()


def run_saturday(base_url: str, secret: str) -> dict:
    response = httpx.get(
        f"{base_url.rstrip('/')}/api/citywise/trial-report",
        params={"secret": secret},
        timeout=120.0,
    )
    response.raise_for_status()
    return response.json()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the fixed Friday/Saturday MyCIS trial checkpoints."
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "friday", "saturday"],
        default="auto",
        help="auto uses today's date; friday runs the Friday sync; saturday prints the Saturday report.",
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("MYCIS_API_BASE_URL", "http://127.0.0.1:8000"),
    )
    parser.add_argument(
        "--secret",
        default=os.getenv("MYCIS_POLL_SECRET", "replace-me"),
    )
    args = parser.parse_args()

    mode = args.mode
    if mode == "auto":
        today = date.today().isoformat()
        if today == FRIDAY_DATE:
            mode = "friday"
        elif today == SATURDAY_DATE:
            mode = "saturday"
        else:
            raise SystemExit(
                f"auto mode only runs on {FRIDAY_DATE} or {SATURDAY_DATE}; today is {today}"
            )

    if mode == "friday":
        result = {
            "checkpoint": "friday",
            "date": FRIDAY_DATE,
            "result": run_friday(args.base_url, args.secret),
        }
    else:
        result = {
            "checkpoint": "saturday",
            "date": SATURDAY_DATE,
            "result": run_saturday(args.base_url, args.secret),
        }

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

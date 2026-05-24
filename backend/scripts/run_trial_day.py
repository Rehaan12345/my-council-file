from __future__ import annotations

import argparse
import json
import os

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one MyCIS CityWise trial sync day.")
    parser.add_argument("date", help="Date window in YYYY-MM-DD format.")
    parser.add_argument("--base-url", default=os.getenv("MYCIS_API_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--secret", default=os.getenv("MYCIS_POLL_SECRET", "replace-me"))
    parser.add_argument("--include-payload", action="store_true", help="Include full CityWise payloads in the response.")
    parser.add_argument("--limit", type=int, default=None, help="Optional result limit for smaller trial runs.")
    args = parser.parse_args()

    payload: dict[str, object] = {
        "start_date": args.date,
        "end_date": args.date,
        "include_payload": args.include_payload,
    }
    if args.limit is not None:
        payload["limit"] = args.limit

    response = httpx.post(
        f"{args.base_url.rstrip('/')}/api/citywise/sync-delta",
        params={"secret": args.secret},
        json=payload,
        timeout=120.0,
    )
    response.raise_for_status()
    print(json.dumps(response.json(), indent=2))


if __name__ == "__main__":
    main()

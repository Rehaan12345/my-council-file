from __future__ import annotations

import argparse
import json
import os

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Print the current MyCIS CityWise trial report.")
    parser.add_argument("--base-url", default=os.getenv("MYCIS_API_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--secret", default=os.getenv("MYCIS_POLL_SECRET", "replace-me"))
    args = parser.parse_args()

    response = httpx.get(
        f"{args.base_url.rstrip('/')}/api/citywise/trial-report",
        params={"secret": args.secret},
        timeout=120.0,
    )
    response.raise_for_status()
    print(json.dumps(response.json(), indent=2))


if __name__ == "__main__":
    main()

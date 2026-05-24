from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from app.models import DistrictConfig, WatchConfigResponse

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def read_env(name: str, fallback: str | None = None) -> str:
    value = os.getenv(name, fallback)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def get_app_url() -> str:
    return read_env("MYCIS_APP_URL", "http://localhost:3000")


def get_database_url() -> str:
    return read_env("DATABASE_URL")


def has_database_config() -> bool:
    return bool(os.getenv("DATABASE_URL"))


def get_trial_database_url() -> str:
    return read_env("MYCIS_TRIAL_DATABASE_URL")


def has_trial_database_config() -> bool:
    return bool(os.getenv("MYCIS_TRIAL_DATABASE_URL"))


def get_poll_secret() -> str:
    return read_env("MYCIS_POLL_SECRET", "dev-secret")


def get_district_config_from_env() -> DistrictConfig:
    return DistrictConfig(
        watchedDistrict=read_env("MYCIS_WATCHED_DISTRICT", "1"),
        watchedMember=read_env("MYCIS_WATCHED_MEMBER", "EUNISSES HERNANDEZ"),
        alertEmails=[
            value.strip()
            for value in os.getenv("MYCIS_ALERT_EMAILS", "").split(",")
            if value.strip()
        ],
        pollingEnabled=read_env("MYCIS_POLL_ENABLED", "true").lower() == "true",
    )


def get_poll_lookback_minutes() -> int:
    return int(read_env("MYCIS_POLL_LOOKBACK_MINUTES", "30"))


def get_poll_interval_minutes() -> int:
    return int(read_env("MYCIS_POLL_INTERVAL_MINUTES", "15"))


def get_browser_use_api_key() -> str:
    return read_env("BROWSER_USE_API_KEY")


def get_watch_config_response(config: DistrictConfig) -> WatchConfigResponse:
    return WatchConfigResponse(
        **config.model_dump(),
        pollIntervalMinutes=get_poll_interval_minutes(),
    )


def get_resend_config() -> dict[str, str] | None:
    api_key = os.getenv("MYCIS_RESEND_API_KEY")
    sender = os.getenv("MYCIS_EMAIL_FROM")
    if not api_key or not sender:
        return None
    return {"api_key": api_key, "from": sender}


def get_frontend_origins() -> list[str]:
    raw = os.getenv(
        "MYCIS_FRONTEND_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    return [item.strip() for item in raw.split(",") if item.strip()]

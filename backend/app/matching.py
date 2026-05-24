from __future__ import annotations

from app.models import DistrictConfig
from app.utils import normalize_district, normalize_name


def matches_watched_district(districts: list[str], config: DistrictConfig) -> bool:
    watched = normalize_district(config.watchedDistrict)
    return any(normalize_district(district) == watched for district in districts)


def matches_watched_mover(movers: list[str], config: DistrictConfig) -> bool:
    watched = normalize_name(config.watchedMember)
    return any(normalize_name(mover) == watched for mover in movers)


def is_alert_candidate(districts: list[str], movers: list[str], config: DistrictConfig) -> bool:
    return matches_watched_district(districts, config) and matches_watched_mover(movers, config)


def should_send_alert(is_alert_candidate_value: bool, alert_sent_at: str | None) -> bool:
    return is_alert_candidate_value and not alert_sent_at

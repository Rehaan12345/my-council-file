from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime


def to_iso_date(date_text: str | None) -> str | None:
    if not date_text:
        return None
    match = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", date_text.strip())
    if not match:
        return None
    month, day, year = match.groups()
    return f"{year}-{month}-{day}"


def to_cfms_date(value: datetime) -> str:
    return value.strftime("%m/%d/%Y")


def normalize_space(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def normalize_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    without_diacritics = "".join(char for char in normalized if not unicodedata.combining(char))
    return normalize_space(without_diacritics).upper()


def normalize_district(value: str) -> str:
    return re.sub(r"^CD", "", value.strip(), flags=re.IGNORECASE)


def split_people(values: list[str]) -> list[str]:
    people: list[str] = []
    for value in values:
        for part in re.split(r"\n|,", value):
            clean = normalize_space(part)
            if clean:
                people.append(clean)
    return people


def serialize_dateish(value: date | datetime | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value

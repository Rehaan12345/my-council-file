from pathlib import Path

from app.cfms import parse_council_file_detail
from app.citywise_sync import build_citywise_payload, compute_change_reasons, compute_payload_hash

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"


def read_fixture(name: str) -> str:
    return (FIXTURE_DIR / name).read_text()


def test_build_citywise_payload_matches_expected_shape() -> None:
    detail = parse_council_file_detail(read_fixture("cfms-detail.html"))

    payload = build_citywise_payload(
        detail,
        cfms_url="https://cityclerk.lacity.org/lacityclerkconnect/index.cfm?fa=ccfi.viewrecord&cfnumber=26-0685",
    ).model_dump(mode="json")

    assert payload["title"] == "Supplemental Tree Care / AB1290 Fund / Bureau of Street Services / Council District 1"
    assert payload["start_date"] == "2026-05-06"
    assert payload["last_changed_date"] == "2026-05-06"
    assert payload["council_district"] == "1"
    assert payload["url"].endswith("cfnumber=26-0685")
    assert payload["file_activities"][0]["activity"] == "Motion referred to Council."
    assert payload["file_activities"][0]["attached_files"][0]["doc_title"] == "Motion"
    assert payload["attachments"][0]["text"] == "Motion"
    assert payload["project_movers"][0]["role"] == "primary"
    assert payload["project_movers"][1]["role"] == "secondary"


def test_compute_payload_hash_is_stable() -> None:
    detail = parse_council_file_detail(read_fixture("cfms-detail.html"))
    payload = build_citywise_payload(detail, cfms_url="https://example.com/file").model_dump(mode="json")

    assert compute_payload_hash(payload) == compute_payload_hash(payload)


def test_compute_change_reasons_detects_document_and_activity_updates() -> None:
    previous_payload = {
        "attachments": [{"text": "Old", "url": "https://example.com/old.pdf", "date": "2026-05-06"}],
        "file_activities": [{"date": "2026-05-06", "activity": "Old activity", "attached_files": []}],
    }
    current_payload = {
        "attachments": [{"text": "New", "url": "https://example.com/new.pdf", "date": "2026-05-07"}],
        "file_activities": [{"date": "2026-05-07", "activity": "New activity", "attached_files": []}],
    }

    reasons = compute_change_reasons(
        previous_payload=previous_payload,
        previous_last_changed_date="2026-05-06",
        current_payload=current_payload,
        current_last_changed_date="2026-05-07",
    )

    assert reasons["last_changed_date_changed"] is True
    assert reasons["payload_hash_changed"] is True
    assert reasons["added_document_urls"] == ["https://example.com/new.pdf"]
    assert reasons["removed_document_urls"] == ["https://example.com/old.pdf"]
    assert reasons["added_activities"] == ["2026-05-07|New activity"]
    assert reasons["removed_activities"] == ["2026-05-06|Old activity"]

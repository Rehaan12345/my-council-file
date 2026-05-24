from pathlib import Path

from app.cfms import parse_council_file_detail, parse_search_results
from app.matching import is_alert_candidate, matches_watched_district, matches_watched_mover, should_send_alert
from app.models import DistrictConfig

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"


def read_fixture(name: str) -> str:
    return (FIXTURE_DIR / name).read_text()


district_config = DistrictConfig(
    watchedDistrict="1",
    watchedMember="EUNISSES HERNANDEZ",
    alertEmails=["alerts@example.com"],
    pollingEnabled=True,
)


def test_parse_search_results_extracts_file_rows() -> None:
    html = read_fixture("cfms-results.html")
    results = parse_search_results(html)

    assert len(results) == 2
    assert results[0].file_number == "26-0685"
    assert "Supplemental Tree Care" in results[0].title
    assert results[0].last_changed_at == "2026-05-06"
    assert results[0].source_row_id == "222249"
    assert "cfnumber=26-0685" in results[0].cfms_url


def test_parse_council_file_detail_extracts_fields() -> None:
    html = read_fixture("cfms-detail.html")
    detail = parse_council_file_detail(html)

    assert detail.file_number == "26-0685"
    assert detail.received_at == "2026-05-06"
    assert detail.last_changed_at == "2026-05-06"
    assert detail.direct_to_council is True
    assert detail.districts == ["1"]
    assert detail.movers == ["EUNISSES HERNANDEZ"]
    assert detail.seconders == ["BOB BLUMENFIELD"]
    assert detail.initiated_by == "Mayor"
    assert detail.activity_count == 1
    assert detail.activities[0].activity_date == "2026-05-06"
    assert detail.activities[0].description == "Motion referred to Council."
    assert detail.activities[0].documents[0].title == "Motion"
    assert detail.online_docs[0].title == "Motion"


def test_matching_helpers() -> None:
    assert matches_watched_district(["1", "14"], district_config) is True
    assert matches_watched_mover(["Eunisses Hernandez"], district_config) is True
    assert is_alert_candidate(["1"], ["EUNISSES HERNANDEZ"], district_config) is True
    assert should_send_alert(True, None) is True
    assert should_send_alert(True, "2026-05-07T19:00:00.000Z") is False

"""Guards for the approved 2027 calendar wired into the EA (prefix GTX3, FOMC dates tentative)."""

import json
from collections import Counter
from pathlib import Path

from scripts.economic_calendar_contract import canonical_calendar_snapshot, verify_generated_include

ROOT = Path(__file__).resolve().parents[1]
WIRED = ROOT / "config" / "economic_calendar.2027.json"
INCLUDE = ROOT / "MQL5" / "Include" / "GoldenTradeX" / "EconomicCalendarData2027.mqh"
FREEZE = ROOT / "data" / "research" / "calendar-freeze-2027"


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_wired_contract_is_the_frozen_approved_calendar() -> None:
    assert WIRED.read_bytes() == (FREEZE / "economic_calendar.approved.json").read_bytes()
    assert INCLUDE.read_bytes() == (FREEZE / "EconomicCalendarData2027.approved.mqh").read_bytes()
    snapshot = canonical_calendar_snapshot(_json(WIRED))
    assert snapshot["approved"] is True
    assert snapshot["coverage"] == {
        "start_utc": "2027-01-01T00:00:00Z",
        "end_utc": "2027-12-31T23:59:59Z",
    }
    assert Counter(row["event"] for row in snapshot["events"]) == {"NFP": 12, "CPI": 12, "FOMC": 8}


def test_wired_include_matches_contract_and_keeps_its_own_prefix() -> None:
    verify_generated_include(WIRED, INCLUDE, "GTX3")
    text = INCLUDE.read_text(encoding="utf-8")
    assert "GTX3_ECONOMIC_CALENDAR_APPROVED = true" in text
    assert "GTX2_" not in text and "GTX_ECONOMIC" not in text


def test_approval_record_denies_live_trading_and_marks_fomc_tentative() -> None:
    record = _json(FREEZE / "economic_calendar.approval.json")
    request = _json(FREEZE / "approval_request.json")
    assert record["decision"] == "APPROVED_FOR_OFFICIAL_VALIDATION"
    assert record["live_trading_authorized"] is False and record["real_capital_authorized"] is False
    assert request["fomc_dates_tentative"] is True
    assert request["validation_scope"] == "OFFICIAL_VALIDATION_ONLY"


def test_news_filter_consults_the_2027_calendar_only_when_approved() -> None:
    source = (ROOT / "MQL5" / "Include" / "GoldenTradeX" / "NewsFilter.mqh").read_text(encoding="utf-8")
    assert "#include <GoldenTradeX/EconomicCalendarData2027.mqh>" in source
    assert "if(!GTX3_ECONOMIC_CALENDAR_APPROVED) return false;" in source
    for fn in ("Nfp", "Cpi", "Fomc"):
        assert f"GTX3_IsExact{fn}" in source

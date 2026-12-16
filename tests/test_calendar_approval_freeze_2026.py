"""The formal approval freeze must reproduce deterministically for the captured 2026 calendar.

Nothing is approved here: the freeze runs in a temp dir against the committed, still-unapproved
capture, proving the owner's later approval step will pass before they take it.
"""

import json
from pathlib import Path

import pytest

from scripts.economic_calendar_contract import (
    generate_mql5_include,
    verify_generated_include,
)
from scripts.freeze_approved_economic_calendar import (
    CONFIRMATION,
    CalendarApprovalError,
    freeze_approved_calendar,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "data" / "research" / "calendar-sources" / "2026"
REVIEW = ROOT / "data" / "research" / "calendar-review-2026"


def _freeze(**overrides):
    kwargs = dict(
        start_year=2026,
        end_year=2026,
        source_dir=SOURCES,
        review_calendar_path=REVIEW / "economic_calendar.generated.json",
        review_audit_path=REVIEW / "economic_calendar.audit.json",
        approved_by="owner",
        approval_note="prueba de reproducibilidad",
        approved_at_utc="2026-12-16T00:00:00Z",
        confirmation=CONFIRMATION,
    )
    kwargs.update(overrides)
    return freeze_approved_calendar(**kwargs)


def test_2026_freeze_reproduces_from_committed_snapshots_and_stays_validation_only() -> None:
    document, record = _freeze()
    assert document["approved"] is True
    assert record["decision"] == "APPROVED_FOR_OFFICIAL_VALIDATION"
    assert record["event_count"] == 32
    assert record["calendar_id"] == "GTX-ECONOMIC-CALENDAR-2026-2026-V1"
    assert record["live_trading_authorized"] is False
    assert record["real_capital_authorized"] is False


def test_2026_frozen_include_uses_the_gtx2_prefix_and_verifies(tmp_path: Path) -> None:
    document, _ = _freeze()
    contract = tmp_path / "economic_calendar.approved.json"
    contract.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    include = generate_mql5_include(document, tmp_path / "EconomicCalendarData2026.approved.mqh", "GTX2")
    text = include.read_text(encoding="utf-8")
    assert "GTX2_ECONOMIC_CALENDAR_APPROVED = true" in text
    assert "GTX2_IsExactNfpReleaseDate" in text and "GTX_IsExact" not in text.replace("GTX2_", "")
    verify_generated_include(contract, include, "GTX2")


def test_2026_freeze_rejects_a_mismatched_year_window() -> None:
    with pytest.raises(CalendarApprovalError):
        _freeze(start_year=2021, end_year=2025)


def test_2026_freeze_requires_the_explicit_confirmation() -> None:
    with pytest.raises(CalendarApprovalError, match="confirmation"):
        _freeze(confirmation="yes")

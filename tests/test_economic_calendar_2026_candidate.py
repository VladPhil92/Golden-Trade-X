"""Guards for the captured, still-unapproved 2026 economic-calendar candidate.

The candidate lives under data/research and must never be mistaken for the approved V1
contract (config/economic_calendar.v1.json), which the EA compiles in.
"""

import hashlib
import json
from collections import Counter
from pathlib import Path

from scripts.economic_calendar_contract import (
    canonical_calendar_snapshot,
    verify_generated_include,
)

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data" / "research" / "calendar-review-2026"
SOURCES = ROOT / "data" / "research" / "calendar-sources" / "2026"
CALENDAR = REVIEW / "economic_calendar.generated.json"
AUDIT = REVIEW / "economic_calendar.audit.json"
INCLUDE = REVIEW / "EconomicCalendarData.generated.mqh"


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_candidate_is_unapproved_and_does_not_reuse_v1_identity() -> None:
    snapshot = canonical_calendar_snapshot(_json(CALENDAR))
    v1 = _json(ROOT / "config" / "economic_calendar.v1.json")
    assert snapshot["approved"] is False
    assert snapshot["calendar_id"] != v1["calendar_id"]
    assert snapshot["coverage"] == {
        "start_utc": "2026-01-01T00:00:00Z",
        "end_utc": "2026-12-31T23:59:59Z",
    }


def test_candidate_events_match_expected_2026_families() -> None:
    events = canonical_calendar_snapshot(_json(CALENDAR))["events"]
    assert Counter(row["event"] for row in events) == {"NFP": 12, "CPI": 12, "FOMC": 8}
    assert all(row["release_utc"].startswith("2026-") for row in events)


def test_candidate_include_matches_candidate_contract() -> None:
    verify_generated_include(CALENDAR, INCLUDE)
    assert "GTX_ECONOMIC_CALENDAR_APPROVED = false" in INCLUDE.read_text(encoding="utf-8")


def test_audit_is_verified_and_snapshots_match_recorded_hashes() -> None:
    audit = _json(AUDIT)
    assert audit["source_manifest_verified"] is True
    assert audit["approved"] is False
    assert audit["live_trading_authorized"] is False
    assert audit["real_capital_authorized"] is False
    assert audit["event_count"] == 32
    recorded = {row["snapshot_name"]: row["snapshot_sha256"] for row in audit["sources"]["bls"]}
    recorded[audit["sources"]["federal_reserve"]["snapshot_name"]] = audit["sources"][
        "federal_reserve"
    ]["snapshot_sha256"]
    for name, digest in recorded.items():
        assert hashlib.sha256((SOURCES / name).read_bytes()).hexdigest() == digest


def test_wired_2026_contract_and_include_are_in_sync_with_the_capture() -> None:
    wired = ROOT / "config" / "economic_calendar.2026.json"
    # Approval metadata may legitimately differ once the owner approves the wired contract.
    wired_snapshot = canonical_calendar_snapshot(_json(wired))
    captured_snapshot = canonical_calendar_snapshot(_json(CALENDAR))
    for key in ("calendar_id", "coverage", "events"):
        assert wired_snapshot[key] == captured_snapshot[key]
    verify_generated_include(
        wired, ROOT / "MQL5" / "Include" / "GoldenTradeX" / "EconomicCalendarData2026.mqh", "GTX2"
    )


def test_v1_include_is_unchanged_by_the_prefix_option(tmp_path: Path) -> None:
    v1 = ROOT / "config" / "economic_calendar.v1.json"
    include = ROOT / "MQL5" / "Include" / "GoldenTradeX" / "EconomicCalendarData.mqh"
    verify_generated_include(v1, include)
    text = include.read_text(encoding="utf-8")
    assert "GTX_ECONOMIC_CALENDAR_APPROVED" in text and "GTX2_" not in text


def test_prefix_must_be_a_safe_gtx_identifier(tmp_path: Path) -> None:
    import pytest

    from scripts.economic_calendar_contract import (
        EconomicCalendarValidationError,
        generate_mql5_include,
    )

    with pytest.raises(EconomicCalendarValidationError, match="prefix"):
        generate_mql5_include(_json(CALENDAR), tmp_path / "x.mqh", "bad prefix;")

"""Preparatory offline normalization; synthetic original evidence only."""
import pytest

from scripts import agent_daily_session_calendar as cal
from scripts import agent_native_mtf_causal_normalization as norm
from scripts import agent_timeframe_registry as tf
from tests.test_agent_native_mtf_evidence import synthetic, pack


def entry(e):
    raw, sha, p, c = pack(e)
    return (raw, sha), p, c, e["capture"]["as_of_utc"]


def test_seven_native_rows_and_repeatability():
    first, p, c, cutoff = entry(synthetic())
    result = norm.normalize([first, first], p, c, cutoff)
    assert result["artifact_count"] == result["duplicate_artifact_count"] == 1
    assert [r["timeframe"] for r in result["rows"]] == list(tf.FRAMES)
    for row in result["rows"]:
        assert row["start_utc"] < row["end_utc"] <= row["available_from_retained_sweep_utc"] == cutoff
        assert row["bar"]["close"] == 101.
        assert len(row["variants"][0]["witnesses"]) == 1
    assert result == norm.normalize([first, first], p, c, cutoff)
    assert result["training_authorized"] is result["new_order_authorized"] is False
    assert result["historical_artifact_availability_verified"] is False


def test_conflicts_preserve_variants_without_usable_payload():
    e = synthetic()
    first, p, c, cutoff = entry(e)
    e["capture"]["frames"][0]["bar"]["close"] = 100.5
    other, _, _, _ = entry(e)
    report = norm.normalize([first, other], p, c, cutoff)
    row = report["rows"][0]
    assert row["status"] == "QUARANTINED_CONFLICT"
    assert row["bar"] is row["end_utc"] is row["available_from_retained_sweep_utc"] is None
    assert len(row["variants"]) == 2
    assert report == norm.normalize([other, first], p, c, cutoff)


def test_missing_frame_never_filled():
    e = synthetic()
    r = e["capture"]
    r["frames"].pop(0)
    r["rejected"]["M1"] = "NATIVE_CLOSED_BAR_UNAVAILABLE"
    r["status"] = "PARTIAL_OR_STALE_PILOT"
    first, p, c, cutoff = entry(e)
    report = norm.normalize([first], p, c, cutoff)
    assert report["frame_counts"]["M1"]["unique_origins"] == 0
    assert report["artifacts"][0]["rejected"] == r["rejected"]
    assert len(report["rows"]) == 6


def test_sweep_availability_not_backdated_to_receipt():
    e = synthetic()
    first, p, c, cutoff = entry(e)
    r = e["capture"]
    later = cutoff+1
    r["as_of_utc"] = later
    r["clock_check_after"] = dict(r["clock_check_after"], host_utc=later,
                                  corrected_tick_age_seconds=1)
    pr = e["profile_utf8"].encode("utf-8")
    cr = e["calendar_utf8"].encode("utf-8")
    for item in r["frames"]:
        o = item["observation"]
        o["as_of_utc"] = later
        if o["timeframe"] == "D1":
            item["boundary"] = cal.verify_daily_boundary(cr, pr, p, o)
        else:
            item["boundary"] = tf.validate_closed_boundary(pr, p, o)
    second, _, _, _ = entry(e)
    with pytest.raises(ValueError, match="after ledger cutoff"):
        norm.normalize([second], p, c, cutoff)
    row = norm.normalize([second], p, c, later)["rows"][0]
    assert row["available_from_retained_sweep_utc"] == later
    assert row["variants"][0]["earliest_claimed_receipt_utc"] == cutoff
    combined = norm.normalize([second, first], p, c, later)
    assert combined["rows"][0]["available_from_retained_sweep_utc"] == cutoff
    assert len(combined["rows"][0]["variants"][0]["witnesses"]) == 2
    assert combined == norm.normalize([first, second], p, c, later)


@pytest.mark.parametrize("change", ["artifact", "profile", "calendar", "cutoff"])
def test_invalid_pins_and_cutoff_rejected(change):
    first, p, c, cutoff = entry(synthetic())
    if change == "artifact":
        first = (first[0]+b" ", first[1])
    elif change == "profile":
        p = "c"*64
    elif change == "calendar":
        c = "d"*64
    else:
        cutoff -= 1
    with pytest.raises(ValueError):
        norm.normalize([first], p, c, cutoff)


def test_output_bound(monkeypatch):
    first, p, c, cutoff = entry(synthetic())
    monkeypatch.setattr(norm, "MAX_OUTPUT_BYTES", 1)
    with pytest.raises(ValueError, match="normalization output byte budget"):
        norm.normalize([first], p, c, cutoff)


def test_normalization_remains_operator_only():
    from pathlib import Path
    from scripts import agent_capability_contracts as contracts

    config = Path(norm.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items() if
            "scripts/agent_native_mtf_causal_normalization.py" in v["modules"]] == ["causal_data_intelligence"]
    assert caps["causal_data_intelligence"]["mode"] == "operator_only"
    assert "causal_data_intelligence" not in allowed

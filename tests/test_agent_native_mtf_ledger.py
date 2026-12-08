"""Synthetic retained evidence consolidation; no live capture."""
import json

import pytest

from scripts import agent_timeframe_registry as tf
from scripts import agent_native_mtf_ledger as ledger
from tests.test_agent_native_mtf_evidence import synthetic, pack


def input_artifact(e):
    raw, sha, profile, calendar = pack(e)
    return (raw, sha), profile, calendar, e["capture"]["as_of_utc"]


def test_deduplicates_artifacts_and_preserves_conflicting_variants():
    e = synthetic()
    first, p, c, cutoff = input_artifact(e)
    e["capture"]["frames"][0]["bar"]["close"] = 100.5
    second, _, _, _ = input_artifact(e)
    r = ledger.consolidate([first, second, first], p, c, cutoff)
    assert r["artifact_count"] == 2 and r["duplicate_artifact_count"] == 1
    assert r["unique_origins"] == 7 and r["conflicted_origins"] == 1
    assert r["frame_counts"]["M1"] == {"unique_origins": 1, "conflicted_origins": 1, "witnesses": 2}
    assert r["frame_counts"]["H4"] == {"unique_origins": 1, "conflicted_origins": 0, "witnesses": 2}
    conflict = next(x for x in r["origins"] if x["timeframe"] == "M1")
    assert conflict["status"] == "QUARANTINED_CONFLICT"
    assert len(conflict["variants"]) == 2
    assert r == ledger.consolidate([second, first, first], p, c, cutoff)
    assert not r["training_authorized"] and not r["new_order_authorized"]


def test_repeated_origin_witnesses_and_partial_sweep():
    e = synthetic()
    first, p, c, cutoff = input_artifact(e)
    r = e["capture"]
    r["frames"].pop(0)
    r["rejected"]["M1"] = "NATIVE_CLOSED_BAR_UNAVAILABLE"
    r["status"] = "PARTIAL_OR_STALE_PILOT"
    second, _, _, _ = input_artifact(e)
    result = ledger.consolidate([first, second], p, c, cutoff)
    assert result["unique_origins"] == 7 and result["conflicted_origins"] == 0
    assert result["frame_counts"]["M1"]["witnesses"] == 1
    assert result["frame_counts"]["D1"]["witnesses"] == 2
    assert any(a["rejected"] == r["rejected"] for a in result["artifacts"])


def test_cutoff_pins_and_budgets_fail_closed(monkeypatch):
    first, p, c, cutoff = input_artifact(synthetic())
    for args in (([first], p, c, cutoff-1), ([first], "c"*64, c, cutoff),
                 ([(first[0], "d"*64)], p, c, cutoff)):
        with pytest.raises(ValueError):
            ledger.consolidate(*args)
    monkeypatch.setattr(ledger, "MAX_INPUT_BYTES", 1)
    with pytest.raises(ValueError, match="input byte budget"):
        ledger.consolidate([first], p, c, cutoff)


def test_mixed_fixed_offsets_rejected():
    e = synthetic()
    first, p, c, cutoff = input_artifact(e)
    r = e["capture"]
    r["server_offset_seconds"] = 900
    for clock in ("clock_check_before", "clock_check_after"):
        r[clock]["raw_tick_time"] += 900
    for row in r["frames"]:
        row["bar"]["raw_start"] += 900
    second, _, _, _ = input_artifact(e)
    with pytest.raises(ValueError, match="mixed fixed offsets"):
        ledger.consolidate([first, second], p, c, cutoff)


def test_rebuild_and_exclusive_publish(tmp_path):
    first, p, c, cutoff = input_artifact(synthetic())
    out = tmp_path/"ledger.json"
    receipt = ledger.publish(out, [first], p, c, cutoff)
    data = out.read_bytes()
    assert receipt["ledger_sha256"] == tf.digest(data)
    assert json.loads(data) == ledger.consolidate([first], p, c, cutoff)
    with pytest.raises(FileExistsError):
        ledger.publish(out, [first], p, c, cutoff)
    assert out.read_bytes() == data


def test_catalog_remains_operator_only():
    from pathlib import Path
    from scripts import agent_capability_contracts as contracts

    config = Path(ledger.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items() if "scripts/agent_native_mtf_ledger.py" in v["modules"]] == ["capture"]
    assert "capture" not in allowed

def test_retained_sweep_cutoff_distinct_from_claimed_receipt():
    from scripts import agent_daily_session_calendar as cal

    e = synthetic()
    first, p, c, cutoff = input_artifact(e)
    r = e["capture"]
    later = cutoff+1
    r["as_of_utc"] = later
    r["clock_check_after"] = dict(r["clock_check_after"], host_utc=later,
                                   corrected_tick_age_seconds=1)
    profile_raw = e["profile_utf8"].encode("utf-8")
    calendar_raw = e["calendar_utf8"].encode("utf-8")
    for item in r["frames"]:
        o = item["observation"]
        o["as_of_utc"] = later
        if o["timeframe"] == "D1":
            item["boundary"] = cal.verify_daily_boundary(calendar_raw, profile_raw, p, o)
        else:
            item["boundary"] = tf.validate_closed_boundary(profile_raw, p, o)
    second, _, _, _ = input_artifact(e)
    only_later = ledger.consolidate([second], p, c, later)
    variant = next(x for x in only_later["origins"] if x["timeframe"] == "M1")["variants"][0]
    assert variant["earliest_claimed_receipt_utc"] == cutoff
    assert variant["earliest_retained_sweep_cutoff_utc"] == later
    assert variant["witnesses"][0]["capture_as_of_utc"] == later
    assert not only_later["historical_artifact_availability_verified"]
    with pytest.raises(ValueError, match="after ledger cutoff"):
        ledger.consolidate([second], p, c, cutoff)
    combined = ledger.consolidate([second, first], p, c, later)
    variant = next(x for x in combined["origins"] if x["timeframe"] == "M1")["variants"][0]
    assert variant["earliest_retained_sweep_cutoff_utc"] == cutoff
    assert sorted(w["capture_as_of_utc"] for w in variant["witnesses"]) == [cutoff, later]
    assert combined == ledger.consolidate([first, second], p, c, later)
    assert not combined["training_authorized"]


def test_conflicting_payload_never_gets_single_causal_availability():
    e = synthetic()
    first, p, c, cutoff = input_artifact(e)
    e["capture"]["frames"][0]["bar"]["close"] = 100.5
    second, _, _, _ = input_artifact(e)
    report = ledger.consolidate([first, second], p, c, cutoff)
    row = next(x for x in report["origins"] if x["timeframe"] == "M1")
    assert row["status"] == "QUARANTINED_CONFLICT"
    assert len(row["variants"]) == 2
    assert "earliest_retained_sweep_cutoff_utc" not in row
    assert all(v["earliest_retained_sweep_cutoff_utc"] == cutoff for v in row["variants"])
    assert not report["historical_artifact_availability_verified"]

"""Offline campaign reconciliation using independently generated synthetic artifacts."""
import pytest

from scripts import agent_timeframe_registry as tf
from scripts import agent_native_mtf_campaign as campaign
from tests.test_agent_native_mtf_evidence import synthetic, pack


def setup():
    e = synthetic()
    r = e["capture"]
    now = r["as_of_utc"]
    # Move receipt/cutoff to :10 while retaining the same closed intervals.
    from scripts import agent_daily_session_calendar as cal
    pr, cr = e["profile_utf8"].encode(), e["calendar_utf8"].encode()
    start = now//60*60+10
    for clock in ("clock_check_before", "clock_check_after"):
        r[clock].update(raw_tick_time=start, corrected_tick_utc=start, host_utc=start)
    r["as_of_utc"] = start
    for row in r["frames"]:
        o = row["observation"]
        o.update(received_at_utc=start, as_of_utc=start)
        row["boundary"] = (cal.verify_daily_boundary(cr, pr, e["profile_sha256"], o)
                           if o["timeframe"] == "D1"
                           else tf.validate_closed_boundary(pr, e["profile_sha256"], o))
    p = {"schema": 1, "model": campaign.MODEL, "profile_sha256": e["profile_sha256"],
         "calendar_sha256": e["calendar_sha256"], "server_offset_seconds": 0,
         "declared_at_utc": start-1, "start_utc": start, "slot_count": 3,
         "cadence_seconds": 60}
    raw = tf.encoded(p)
    artifact, sha, _, _ = pack(e)
    return p, raw, tf.digest(raw), pr, cr, (1, artifact, sha)


def test_slot_reconciliation_distinguishes_observed_missing_open_and_future():
    p, raw, sha, pr, cr, entry = setup()
    start = p["start_utc"]
    r = campaign.reconcile(raw, sha, pr, cr, [entry], start+60)
    assert [s["status"] for s in r["slots"]] == ["COMPLETE_ARTIFACT", "OPEN_WINDOW", "NOT_DUE"]
    final = campaign.reconcile(raw, sha, pr, cr, [entry], start+180)
    assert final["counts"]["MISSING_EVIDENCE"] == 2 and final["all_slots_elapsed"]
    assert not final["training_authorized"] and not final["new_order_authorized"]
    assert final == campaign.reconcile(raw, sha, pr, cr, [entry], start+180)


def test_rejects_backdated_assignment_duplicate_and_future_evidence():
    p, raw, sha, pr, cr, entry = setup()
    start = p["start_utc"]
    for entries, cutoff in (([(2, *entry[1:])], start+120),
                            ([entry, entry], start+120), ([entry], start-1)):
        with pytest.raises(ValueError):
            campaign.reconcile(raw, sha, pr, cr, entries, cutoff)


@pytest.mark.parametrize("field,value", [("slot_count", 301), ("cadence_seconds", 15),
                                         ("server_offset_seconds", 1), ("start_utc", 1)])
def test_invalid_plan_rejected_even_if_repinned(field, value):
    p, _, _, pr, cr, _ = setup()
    p[field] = value
    raw = tf.encoded(p)
    with pytest.raises(ValueError):
        campaign.parse_plan(raw, tf.digest(raw), pr, cr)


def test_catalog_remains_operator_only():
    from pathlib import Path
    from scripts import agent_capability_contracts as contracts

    config = Path(campaign.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items() if "scripts/agent_native_mtf_campaign.py" in v["modules"]] == ["capture"]
    assert "capture" not in allowed

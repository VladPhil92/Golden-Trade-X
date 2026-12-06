"""Deterministic cost stress and matched-population regression tests."""
import csv
import io
import json

import pytest

from scripts.strategy_shadow_replay import OBS_HEADER, STRATEGIES, ReplayPolicy, digest
from scripts.agent_cost_resilience import (
    SCENARIOS, scenario_policies, resilience_report, paired_segments, net_metrics,
)


def inputs():
    f = io.StringIO()
    writer = csv.writer(f)
    writer.writerow(OBS_HEADER)
    for i, strategy in enumerate(STRATEGIES):
        writer.writerow([1, "XM-DEMO", 1, 1, "BTCUSD", 15, 1800, 1801, 900, strategy,
                         1 if i == 0 else 0, 1, 1,
                         "RESEARCH_CANDIDATE" if i == 0 else "NO_SIGNAL",
                         100, 1, 102, 98, 100, 99, 100, 100.01, 1801])
    obs = f.getvalue().encode()
    ticks = b"Server,Symbol,TimeMsc,Bid,Ask\nXM-DEMO,BTCUSD,1802000,100,100.01\nXM-DEMO,BTCUSD,1803000,103.5,103.51\n"
    policy = dict(window_start=1000, window_end=5000, sl_atr=2, tp_atr=3,
                  hold_seconds=60, entry_timeout_seconds=5, max_tick_gap_seconds=60,
                  max_spread_bps=6, slippage_bps_per_side=1,
                  commission_bps_roundtrip=2, financing_bps_roundtrip=0)
    raw = json.dumps(policy).encode()
    provenance = dict(schema=1, source_type="synthetic", server="XM-DEMO",
                      clock_id="TEST", git_sha="a"*40, preset_sha256="b"*64,
                      observation_sha256=digest(obs), tick_sha256=digest(ticks),
                      policy_sha256=digest(raw))
    return obs, ticks, raw, json.dumps(provenance).encode()


def test_real_replay_stress_and_original_provenance():
    obs, ticks, policy, provenance = inputs()
    report = resilience_report(obs, ticks, policy, provenance)
    segment = next(s for s in report["segments"] if s["strategy"] == STRATEGIES[0])
    assert segment["matched_resolved"] == 1
    r = [s["matched_metrics"]["mean_net_r"] for s in segment["scenarios"]]
    assert r[0] > r[1] > r[2] > 0
    assert report["scenario_inputs"]["BASE"]["policy_sha256"] == digest(policy)
    assert report["input_provenance_sha256"] == digest(provenance)
    assert report["scenario_inputs"]["SEVERE"]["derived"]
    assert not report["execution_costs_verified"] and not report["profitability_verified"]
    assert not report["new_order_authorized"]
    for s in report["segments"]:
        if s["strategy"] != STRATEGIES[0]:
            assert s["matched_resolved"] == 0
            assert s["scenarios"][0]["matched_metrics"]["mean_net_r"] is None


def test_tampered_ticks_rejected():
    obs, ticks, policy, provenance = inputs()
    with pytest.raises(ValueError, match="digest mismatch"):
        resilience_report(obs, ticks+b"\n", policy, provenance)


def test_derived_policy_cannot_exceed_existing_limits():
    p = ReplayPolicy(**json.loads(inputs()[2]))
    from dataclasses import replace
    with pytest.raises(ValueError, match="invalid policy"):
        scenario_policies(replace(p, slippage_bps_per_side=1000))


def test_matched_population_does_not_mix_censored_outcomes():
    a = ["XM", 1, 1, "BTCUSD", 1800, STRATEGIES[0]]
    b = ["XM", 1, 1, "BTCUSD", 2700, STRATEGIES[0]]
    reports = {}
    for name in SCENARIOS:
        reports[name] = {"outcomes": [
            {"identity": a, "net_r": 1 if name == "BASE" else .5, "status": "TARGET"},
            {"identity": b, "net_r": 10 if name == "BASE" else None,
             "status": "TARGET" if name == "BASE" else "CENSORED_END_OF_DATA"}]}
    segment = paired_segments(reports)[0]
    assert segment["matched_resolved"] == 1
    assert segment["base_resolved_missing_in_stress"] == 1
    base, moderate, _ = segment["scenarios"]
    assert base["all_resolved_metrics"]["mean_net_r"] == 5.5
    assert base["matched_metrics"]["mean_net_r"] == 1
    assert moderate["matched_mean_change_vs_base_r"] == -.5


def test_net_expectancy_keeps_flat_and_no_double_cost():
    result = net_metrics([2, -1, 0, -1])
    assert result["mean_net_r"] == 0
    assert result["win_rate"] == .25 and result["flats"] == 1
    assert result["profit_factor_r"] == 1
    assert net_metrics([])["mean_net_r"] is None
    assert net_metrics([1, 2])["profit_factor_r"] is None


def test_identity_mismatch_rejected():
    reports = {name: {"outcomes": []} for name in SCENARIOS}
    reports["BASE"]["outcomes"].append({"identity": ["XM", 1, 1, "BTCUSD", 1800, STRATEGIES[0]],
                                      "net_r": 1, "status": "TARGET"})
    with pytest.raises(ValueError, match="identities differ"):
        paired_segments(reports)

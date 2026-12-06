"""Chronological statistical diagnostics with deterministic synthetic inputs."""
import json
from dataclasses import replace

import pytest

from scripts import agent_statistical_validation as qrl
from scripts.strategy_shadow_replay import ReplayPolicy
from tests.test_agent_comparative_backtesting import data

SPLIT = 86400*10
PLAN = {"schema": 1, "split_broker_epoch": SPLIT, "block_days": 1}


def policy(days=20):
    return replace(ReplayPolicy(**json.loads(data()[2])), window_start=SPLIT-86400,
                   window_end=SPLIT+days*86400)


def sample(days=20):
    expected, rows = {}, []
    for day in range(days):
        for i in range(5):
            decision = SPLIT+day*86400+i*900
            expected[decision] = decision+1
            values = {a: float(j)*(1+day%3/10) for j, a in enumerate(qrl.ARMS)}
            rows.append({"symbol": "BTCUSD", "decision": decision, "net_r_per_opportunity": values,
                         "status": {a: "RESOLVED_TRADE" for a in qrl.ARMS}})
    return {"symbol": "BTCUSD", "common_rows": rows, "all_arm_evaluable": len(rows),
            "total_opportunities": len(expected)}, expected


def test_real_replay_small_sample_has_no_interval():
    raw = json.dumps({"schema": 1, "split_broker_epoch": 2700, "block_days": 1}).encode()
    r = qrl.report(*data(), raw)
    assert r["method"]["planned_comparisons"] == 15
    s = r["segments"][0]
    assert s["discovery_matched_opportunities"] == 1
    assert s["holdout_matched_opportunities"] == 0
    assert all(c["approximate_bonferroni_block_interval_r"] is None for c in s["contrasts"])
    assert not r["official_oos"] and not r["statistical_significance_verified"]


def test_temporal_purge_and_partial_tail():
    p = replace(policy(), window_end=SPLIT+20*86400+1800)
    end = SPLIT+20*86400
    expected = {SPLIT-1800: SPLIT-1799, SPLIT-900: SPLIT-1,
                SPLIT: SPLIT+1, end-900: end-1, end: end+1}
    a, b, excluded, n, cutoff = qrl.partition(expected, p, PLAN)
    assert a == {SPLIT-1800} and b == {SPLIT}
    assert n == 20 and cutoff == end
    assert excluded == {"DISCOVERY_BOUNDARY_PURGE": 1, "HOLDOUT_BOUNDARY_PURGE": 1,
                        "PARTIAL_HOLDOUT_TAIL": 1}


def test_block_bootstrap_paired_and_adjusted():
    s, expected = sample()
    result = qrl.summarize_symbol(s, expected, policy(), PLAN, 30)
    assert result["review_flags"] == [] and result["holdout_matched_opportunities"] == 100
    c = result["contrasts"][0]
    assert c["holdout_mean_difference_r"] < -1
    low, high = c["approximate_bonferroni_block_interval_r"]
    assert low < c["holdout_mean_difference_r"] < high < 0
    assert c["interval_status"] == "DESCRIPTIVE_EXCLUDES_ZERO"


def test_empty_blocks_and_missing_rows_not_zero():
    s, expected = sample()
    s["common_rows"] = s["common_rows"][25:]
    s["all_arm_evaluable"] = 75
    r = qrl.summarize_symbol(s, expected, policy(), PLAN, 15)
    assert r["holdout_matched_coverage"] == .75
    assert {"EMPTY_HOLDOUT_BLOCKS", "LOW_MATCHED_COVERAGE",
            "INSUFFICIENT_MATCHED_OPPORTUNITIES"} <= set(r["review_flags"])
    assert r["contrasts"][0]["approximate_bonferroni_block_interval_r"] is None


def test_degenerate_bootstrap_does_not_certify_zero_uncertainty():
    blocks = [(5, [float(i*5) for i in range(len(qrl.ARMS))])]*20
    assert qrl.bootstrap(blocks, 15) == [None]*15


def test_invalid_plan_and_bad_pair_rejected():
    with pytest.raises(ValueError, match="integers"):
        qrl.validate_plan(json.dumps(dict(PLAN, block_days=True)).encode(), policy())
    with pytest.raises(ValueError, match="grid"):
        qrl.validate_plan(json.dumps(dict(PLAN, split_broker_epoch=SPLIT+1)).encode(), policy())
    s, expected = sample(1)
    s["common_rows"][0]["net_r_per_opportunity"][qrl.ARMS[0]] = float("nan")
    with pytest.raises(ValueError, match="outcome"):
        qrl.summarize_symbol(s, expected, policy(1), PLAN, 15)


def test_lag_one_correlation_unknown_when_constant_or_missing():
    assert qrl.block_correlation([1, 1, 1, 1]) is None
    assert qrl.block_correlation([1, None, 2]) is None
    assert qrl.block_correlation([1, 2, 3, 4]) == pytest.approx(1.)

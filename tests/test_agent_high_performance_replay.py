"""Indexed replay parity, exact horizon bounds and fail-closed input tests."""
import json
from dataclasses import replace

import pytest

from scripts import agent_high_performance_replay as fast
from scripts import strategy_shadow_replay as ref
from tests.test_agent_strategy_ensemble import dataset, P


@pytest.mark.parametrize("directions", [(1,1,0,-1), (1,1,1,1), (0,0,0,0), (-1,-1,-1,-1)])
def test_exact_reference_report_and_deduplicated_calls(directions):
    inputs = dataset(holdout_directions=directions)[:4]
    result = fast.report(*inputs, verify_reference=True)
    assert result["reference_report"] == ref.build_report(*inputs)
    assert result["reference_equivalence_checked"]
    work = result["work"]
    assert work["reused_results"] > 0
    assert work["unique_replay_calls"] < work["observations"]
    assert work["indexed_horizon_tick_visit_upper_bound"] <= work["reference_horizon_tick_visit_upper_bound"]
    assert work["reference_horizon_tick_visit_upper_bound"] < work["full_series_scan_upper_bound"]
    assert not work["runtime_speedup_measured"]
    assert not result["new_order_authorized"]
    assert result["actual_account_pnl"] is None


def test_reuse_is_real_not_a_counter(monkeypatch):
    inputs = dataset()[:4]
    original = ref.replay
    calls = []
    def counted(*args):
        calls.append(args[0].identity)
        return original(*args)
    monkeypatch.setattr(ref, "replay", counted)
    result = fast.report(*inputs)
    assert len(calls) == result["work"]["unique_replay_calls"]
    assert not result["reference_equivalence_checked"]


def test_exact_deadline_inclusive_and_end_censor_bound():
    o = next(o for o in ref.parse_observations(dataset()[0])[0] if o.direction)
    first = (o.observed+1)*1000
    times = [first-1, first, first+1000, first+P.hold_seconds*1000,
             first+(P.hold_seconds+1)*1000]
    assert fast.work_bound(o, times, P) == 3
    assert fast.work_bound(o, times[:3], P) == 2
    assert fast.work_bound(o, [first+(P.entry_timeout_seconds+1)*1000], P) == 0
    assert fast.work_bound(replace(o, direction=0), times, P) == 0


def test_gap_censoring_and_quote_coverage_match_reference():
    obs, ticks, policy, provenance = dataset(training=False)[:4]
    lines = ticks.splitlines()
    ticks = b"\n".join([lines[0], lines[1], lines[-1]])+b"\n"
    manifest = json.loads(provenance)
    manifest["tick_sha256"] = ref.digest(ticks)
    provenance = json.dumps(manifest).encode()
    result = fast.report(obs,ticks,policy,provenance,verify_reference=True)
    assert result["reference_report"] == ref.build_report(obs,ticks,policy,provenance)
    assert result["quote_coverage"]["BTCUSD"]["gaps_above_policy_tolerance"] == 1
    assert not result["quote_coverage"]["BTCUSD"]["upstream_tick_completeness_verified"]
    assert any(r["net_r"] is None for r in result["reference_report"]["outcomes"])


def test_budget_and_provenance_fail_closed(monkeypatch):
    obs,ticks,policy,provenance = dataset()[:4]
    with pytest.raises(ValueError,match="provenance digest mismatch"):
        fast.report(obs,ticks+b"\n",policy,provenance)
    monkeypatch.setattr(fast,"MAX_WORK",1)
    with pytest.raises(ValueError,match="work budget"):
        fast.report(obs,ticks,policy,provenance)


def test_reference_verification_budget(monkeypatch):
    inputs = dataset()[:4]
    result = fast.report(*inputs)
    monkeypatch.setattr(fast,"MAX_WORK",result["work"]["indexed_horizon_tick_visit_upper_bound"])
    assert fast.report(*inputs)["reference_report"] == result["reference_report"]
    with pytest.raises(ValueError,match="combined reference"):
        fast.report(*inputs,verify_reference=True)


def test_cli_exclusive_output(tmp_path,monkeypatch):
    paths = []
    for name,raw in zip(("observations","ticks","policy","provenance"),dataset()[:4],strict=True):
        path = tmp_path/name
        path.write_bytes(raw)
        paths.extend(["--"+name,str(path)])
    out = tmp_path/"report.json"
    monkeypatch.setattr("sys.argv",["replay",*paths,"--output",str(out),"--verify-reference"])
    fast.main()
    first = out.read_bytes()
    with pytest.raises(SystemExit) as err:
        fast.main()
    assert err.value.code == 2
    assert out.read_bytes() == first

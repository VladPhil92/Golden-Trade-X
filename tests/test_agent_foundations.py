"""Regression tests for research-only replay and owner-controlled lifecycle."""
import csv
import io
import json
from dataclasses import replace

import pytest

from scripts import strategy_shadow_replay as sr
from scripts.agent_control import FinancialSnapshot, OwnerPolicy, State, evaluate_state


def encode(header, rows):
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return f.getvalue().encode()


def observation_rows():
    return [[1, "XM-DEMO", 123, 932200, "GOLD", 15, 9000, 9002, 8100, name,
             1 if i == 0 else 0, 1, 1, "RESEARCH_CANDIDATE" if i == 0 else "NO_SIGNAL",
             100, 2, 110, 90, 101, 100, 99.9, 100, 9002]
            for i, name in enumerate(sr.STRATEGIES)]


def policy():
    return sr.ReplayPolicy(9000, 10000, 1, 2, 30, 5, 5, 100, 1, 2, 0)


def test_observation_dedup_and_conflict():
    rows = observation_rows()
    obs, duplicate = sr.parse_observations(encode(sr.OBS_HEADER, rows + rows))
    assert len(obs) == 4 and duplicate == 4
    changed = rows[0].copy()
    changed[7] = 9003
    with pytest.raises(ValueError, match="conflicting"):
        sr.parse_observations(encode(sr.OBS_HEADER, rows + [changed]))
    with pytest.raises(ValueError, match="incomplete"):
        sr.parse_observations(encode(sr.OBS_HEADER, rows[:3]))


@pytest.mark.parametrize("index,value", [(7, 8999), (8, 9000), (16, "nan"), (22, 9003), (11, 2)])
def test_invalid_observation(index, value):
    rows = observation_rows()
    rows[0][index] = value
    with pytest.raises(ValueError):
        sr.parse_observations(encode(sr.OBS_HEADER, rows))


def candidate():
    return next(o for o in sr.parse_observations(encode(sr.OBS_HEADER, observation_rows()))[0]
                if o.direction)


def run_replay(ticks, p=None, o=None):
    return sr.replay(o or candidate(), ticks, [x.time_ms for x in ticks], p or policy())


def test_replay_excludes_same_second_and_charges_costs():
    ticks = [sr.Tick(9002999, 95, 95.1), sr.Tick(9003000, 99.9, 100),
             sr.Tick(9004000, 104.1, 104.2)]
    result = run_replay(ticks)
    assert result.status == "TARGET"
    assert result.entry_ms == 9003000
    assert result.entry == pytest.approx(100.01)
    assert result.net_r < 2.05 and result.net_r > 1.9


def test_short_stop_and_gap_are_not_guaranteed_fills():
    p = replace(policy(), slippage_bps_per_side=0, commission_bps_roundtrip=0)
    o = replace(candidate(), direction=-1)
    result = run_replay([sr.Tick(9003000, 100, 100.1), sr.Tick(9004000, 103, 103.1)], p, o)
    assert result.status == "STOP"
    assert result.net_r == pytest.approx(-1.55)
    gap = run_replay([sr.Tick(9003000, 100, 100.1), sr.Tick(9010000, 103, 103.1)], p, o)
    assert gap.status == "CENSORED_TICK_GAP" and gap.net_r is None


def test_time_exit_and_missing_entries():
    p = replace(policy(), hold_seconds=2)
    result = run_replay([sr.Tick(9003000, 99.9, 100), sr.Tick(9005000, 100.2, 100.3)], p)
    assert result.status == "TIME"
    assert run_replay([]).status == "ENTRY_MISSING"
    assert run_replay([sr.Tick(9003000, 90, 100)]).status == "SPREAD_REJECTED"
    assert run_replay([], replace(policy(), window_end=9010)).status == "WINDOW_BOUNDARY"
    assert run_replay([], o=replace(candidate(), quote_valid=0)).status == "NOT_ELIGIBLE"
    assert run_replay([sr.Tick(9003000, 99.9, 100)]).status == "CENSORED_END_OF_DATA"


def test_provenance_and_no_official_claim():
    obs = encode(sr.OBS_HEADER, observation_rows())
    ticks = encode(sr.TICK_HEADER, [["XM-DEMO", "GOLD", 9003000, 99.9, 100],
                                  ["XM-DEMO", "GOLD", 9004000, 104.1, 104.2]])
    from dataclasses import asdict
    p = json.dumps(asdict(policy())).encode()
    manifest = {"schema": 1, "source_type": "synthetic", "server": "XM-DEMO",
                "clock_id": "test-clock", "git_sha": "a"*40, "preset_sha256": "b"*64,
                "observation_sha256": sr.digest(obs), "tick_sha256": sr.digest(ticks),
                "policy_sha256": sr.digest(p)}
    report = sr.build_report(obs, ticks, p, json.dumps(manifest).encode())
    assert report["official_oos"] is False and report["live_authorized"] is False
    assert len(report["segments"]) == 4 and sum(s["resolved"] for s in report["segments"]) == 1
    with pytest.raises(ValueError, match="digest mismatch"):
        sr.build_report(obs, ticks + b"\n", p, json.dumps(manifest).encode())


def test_ticks_reject_ambiguous_order():
    rows = [["XM-DEMO", "GOLD", 9003000, 100, 101],
            ["XM-DEMO", "GOLD", 9003000, 102, 103]]
    with pytest.raises(ValueError, match="ambiguous"):
        sr.parse_ticks(encode(sr.TICK_HEADER, rows), "XM-DEMO")


def snapshot():
    return FinancialSnapshot("USD", 30, 1000, 1050, 100, 20, 100, 1050, 1000)


def owner_policy():
    return OwnerPolicy(10, 5, 15, 60, True)


def evaluate(s=None, p=None, **changes):
    kwargs = dict(now=1020, owner_shutdown=False, emergency=False, evidence_ready=True)
    kwargs.update(changes)
    return evaluate_state(s or snapshot(), p or owner_policy(), **kwargs)


def test_economic_metrics_and_no_permission():
    m = snapshot().metrics()
    assert m["net_operating_profit"] == 80 and m["cost_coverage_ratio"] == 5
    assert m["runway_days_cost_only"] == pytest.approx(150)
    decision = evaluate()
    assert decision.state == State.DEMO_ACTIVE
    assert not decision.new_order_authorized and not decision.resource_acquisition_authorized


def test_lifecycle_owner_and_risk_precedence():
    assert evaluate(owner_shutdown=True, emergency=True).state == State.SHUTDOWN
    assert evaluate(previous=State.SHUTDOWN).state == State.SHUTDOWN
    assert evaluate(emergency=True).state == State.EMERGENCY_STOP
    assert evaluate(previous=State.EMERGENCY_STOP).state == State.EMERGENCY_STOP
    assert evaluate(replace(snapshot(), equity=900)).state == State.CAPITAL_PRESERVATION
    assert evaluate(replace(snapshot(), authorized_operating_reserve=1)).state == State.HIBERNATION
    assert evaluate(previous=State.HIBERNATION, now=9999).state == State.HIBERNATION
    assert evaluate(replace(snapshot(), net_trading_pnl=-1)).state == State.CAUTIOUS
    assert evaluate(evidence_ready=False).state == State.RESEARCH
    assert evaluate(now=1100).state == State.RESEARCH
    assert evaluate(replace(snapshot(), equity=float("nan"))).state == State.RESEARCH
    assert evaluate(p=replace(owner_policy(), demo_authorized=False)).state == State.RESEARCH


def test_drawdown_exact_threshold_is_protective():
    s = replace(snapshot(), high_water_equity=1000, equity=900)
    assert evaluate(s).state == State.CAPITAL_PRESERVATION
    assert evaluate(replace(s, equity=950)).state == State.CAUTIOUS
    assert evaluate(replace(s, equity=950.01)).state == State.DEMO_ACTIVE

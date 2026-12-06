"""Regression coverage for strict shared replay input and numeric geometry."""
import csv
import io
import json
from dataclasses import replace

import pytest

from scripts.strategy_shadow_replay import (
    Observation, Tick, ReplayPolicy, STRATEGIES, OBS_HEADER, replay, digest, build_report,
)
from scripts.agent_portfolio_risk import simulation


P = ReplayPolicy(1000, 5000, 2, 3, 60, 5, 60, 6, 1, 2, 0)


def candidate(direction=1, atr=1):
    return Observation("TEST", 1, 1, "BTCUSD", 1800, 1801, 900, STRATEGIES[0],
                       direction, 1, 1, "RESEARCH_CANDIDATE", (100, atr, 102, 98, 100, 99),
                       100, 100.01, 1801)


@pytest.mark.parametrize("direction", [1, -1])
def test_positive_distances_rounding_to_entry_are_rejected(direction):
    ticks = [Tick(1802000, 100, 100.01)]
    outcome = replay(candidate(direction, atr=1e-18), ticks, [1802000], P)
    assert outcome.status == "INVALID_GEOMETRY"
    assert outcome.entry_ms is None


def test_target_distance_rounding_rejected_even_when_stop_is_valid():
    ticks = [Tick(1802000, 100, 100.01)]
    outcome = replay(candidate(), ticks, [1802000], replace(P, tp_atr=1e-18))
    assert outcome.status == "INVALID_GEOMETRY"


def inputs():
    f = io.StringIO()
    writer = csv.writer(f)
    writer.writerow(OBS_HEADER)
    for i, name in enumerate(STRATEGIES):
        writer.writerow([1, "TEST", 1, 1, "BTCUSD", 15, 1800, 1801, 900, name,
                         int(i == 0), 1, 1, "RESEARCH_CANDIDATE" if i == 0 else "NO_SIGNAL",
                         100, 1, 102, 98, 100, 99, 100, 100.01, 1801])
    obs = f.getvalue().encode()
    ticks = b"Server,Symbol,TimeMsc,Bid,Ask\nTEST,BTCUSD,1802000,100,100.01\nTEST,BTCUSD,1803000,103.5,103.51\n"
    policy = json.dumps(P.__dict__).encode()
    provenance = dict(schema=1, source_type="synthetic", server="TEST",
                      clock_id="TEST", git_sha="a"*40, preset_sha256="b"*64,
                      observation_sha256=digest(obs), tick_sha256=digest(ticks),
                      policy_sha256=digest(policy))
    return obs, ticks, policy, provenance


def test_duplicate_policy_key_rejected_even_with_matching_hash():
    obs, ticks, policy, provenance = inputs()
    policy = b'{"sl_atr":99,'+policy[1:]
    provenance["policy_sha256"] = digest(policy)
    with pytest.raises(ValueError, match="duplicate JSON key"):
        build_report(obs, ticks, policy, json.dumps(provenance).encode())


def test_duplicate_provenance_and_boolean_schema_rejected():
    obs, ticks, policy, provenance = inputs()
    duplicate = b'{"schema":1,'+json.dumps(provenance).encode()[1:]
    with pytest.raises(ValueError, match="duplicate JSON key"):
        build_report(obs, ticks, policy, duplicate)
    provenance["schema"] = True
    with pytest.raises(ValueError, match="unrecognized provenance"):
        build_report(obs, ticks, policy, json.dumps(provenance).encode())


def test_valid_replay_unchanged():
    obs, ticks, policy, provenance = inputs()
    result = build_report(obs, ticks, policy, json.dumps(provenance).encode())
    assert sum(r["status"] == "TARGET" for r in result["outcomes"]) == 1


def test_nonfinite_closed_drawdown_rejected_before_serialization():
    row = {"identity": ["TEST", 1, 1, "BTCUSD", 1800, STRATEGIES[0]],
           "status": "STOP", "entry_ms": 1802000, "exit_ms": 1803000, "net_r": -1e308}
    limits = dict(risk_per_position_bps=50, max_portfolio_risk_bps=100,
                  max_symbol_risk_bps=50, max_concurrent_positions=3,
                  max_closed_drawdown_bps=100)
    with pytest.raises(ValueError, match="nonfinite closed drawdown"):
        simulation([row], limits)

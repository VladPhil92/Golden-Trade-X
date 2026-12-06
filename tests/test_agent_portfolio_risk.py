"""Portfolio risk replay regressions. No broker or live account access."""
import copy
import csv
import io
import json

import pytest

from scripts.agent_portfolio_risk import simulation, validate_limits, portfolio_report
from scripts.strategy_shadow_replay import STRATEGIES, OBS_HEADER, digest


LIMITS = dict(risk_per_position_bps=50, max_portfolio_risk_bps=100,
              max_symbol_risk_bps=50, max_concurrent_positions=3,
              max_closed_drawdown_bps=100)


def row(symbol="BTCUSD", strategy=STRATEGIES[0], decision=1800,
        entry=1802000, exit_at=1803000, net=1, status="TARGET"):
    return {"identity": ["XM", 1, 1, symbol, decision, strategy],
            "status": status, "entry_ms": entry, "exit_ms": exit_at, "net_r": net}


def test_same_symbol_cap_and_gross_cross_symbol_exposure():
    result = simulation([row(), row(strategy=STRATEGIES[1]), row(symbol="GOLD")], LIMITS)
    assert result["admitted"] == result["closed"] == 2
    assert result["skipped_counts"] == {"SYMBOL_RISK_LIMIT": 1}
    assert result["peak_reserved_bps"] == 100
    assert result["final_reference_balance_index"] == 101


def test_portfolio_cap_and_same_timestamp_entry_before_exit():
    rows = [row(), row(symbol="GOLD"),
            row(symbol="EURUSD", entry=1803000, exit_at=1804000)]
    result = simulation(rows, LIMITS)
    assert result["skipped_counts"] == {"PORTFOLIO_RISK_LIMIT": 1}
    assert result["closed"] == 2
    assert result["remaining_reserved_bps"] == 0


def test_concurrent_limit():
    result = simulation([row(), row(symbol="GOLD")], dict(LIMITS, max_concurrent_positions=1))
    assert result["skipped_counts"] == {"CONCURRENT_POSITION_LIMIT": 1}


def test_closed_drawdown_latches_after_actual_exit():
    rows = [row(net=-2, status="STOP"),
            row(symbol="GOLD", entry=1804000, exit_at=1805000)]
    result = simulation(rows, LIMITS)
    assert result["circuit_breaker_latched"]
    assert result["max_closed_drawdown_bps"] == 100
    assert result["skipped_counts"] == {"CLOSED_DRAWDOWN_CIRCUIT_BREAKER": 1}
    assert result["final_reference_balance_index"] == 99


def test_censored_entry_is_reserved_without_fabricating_profit():
    result = simulation([row(exit_at=None, net=None, status="CENSORED_END_OF_DATA"),
                         row(strategy=STRATEGIES[1], entry=1804000, exit_at=1805000)], LIMITS)
    assert result["status"] == "INCOMPLETE_CENSORED_POSITIONS"
    assert result["unresolved_admitted"] == 1
    assert result["remaining_reserved_bps"] == 50
    assert result["skipped_counts"] == {"SYMBOL_RISK_LIMIT": 1}
    assert result["final_reference_balance_index"] is None


def test_admission_not_ranked_by_future_return():
    rows = [row(net=-3, status="STOP"), row(strategy=STRATEGIES[1], net=100)]
    first = simulation(rows, LIMITS)
    changed = copy.deepcopy(rows)
    changed[0]["net_r"], changed[1]["net_r"] = 100, -3
    later = simulation(changed, LIMITS)
    def admitted(r):
        return [x["identity"] for x in r["audit"] if x["event"] == "ADMITTED_SIMULATION"]
    assert admitted(first) == admitted(later)


def test_invalid_limits_and_outcomes():
    with pytest.raises(ValueError, match="positive integers"):
        validate_limits(dict(LIMITS, risk_per_position_bps=True))
    with pytest.raises(ValueError, match="inconsistent"):
        validate_limits(dict(LIMITS, max_symbol_risk_bps=25))
    with pytest.raises(ValueError, match="duplicate"):
        simulation([row(), row()], LIMITS)
    with pytest.raises(ValueError, match="invalid resolved"):
        simulation([row(net=float("nan"))], LIMITS)


def inputs():
    f = io.StringIO()
    writer = csv.writer(f)
    writer.writerow(OBS_HEADER)
    for i, strategy in enumerate(STRATEGIES):
        writer.writerow([1, "XM-DEMO", 1, 1, "BTCUSD", 15, 1800, 1801, 900, strategy,
                         int(i == 0), 1, 1, "RESEARCH_CANDIDATE" if i == 0 else "NO_SIGNAL",
                         100, 1, 102, 98, 100, 99, 100, 100.01, 1801])
    obs = f.getvalue().encode()
    ticks = b"Server,Symbol,TimeMsc,Bid,Ask\nXM-DEMO,BTCUSD,1802000,100,100.01\nXM-DEMO,BTCUSD,1803000,103.5,103.51\n"
    policy = json.dumps(dict(window_start=1000, window_end=5000, sl_atr=2, tp_atr=3,
                             hold_seconds=60, entry_timeout_seconds=5, max_tick_gap_seconds=60,
                             max_spread_bps=6, slippage_bps_per_side=1,
                             commission_bps_roundtrip=2, financing_bps_roundtrip=0)).encode()
    provenance = json.dumps(dict(schema=1, source_type="synthetic", server="XM-DEMO",
                                  clock_id="TEST", git_sha="a"*40, preset_sha256="b"*64,
                                  observation_sha256=digest(obs), tick_sha256=digest(ticks),
                                  policy_sha256=digest(policy))).encode()
    return obs, ticks, policy, provenance


def test_full_existing_quote_replay_and_hash_validation():
    obs, ticks, policy, provenance = inputs()
    limits = json.dumps(LIMITS).encode()
    result = portfolio_report(obs, ticks, policy, provenance, limits)
    sim = result["simulation"]
    assert sim["admitted"] == sim["closed"] == 1
    assert sim["no_modeled_entry_counts"] == {"NOT_ELIGIBLE": 3}
    assert sim["final_reference_balance_index"] > 100
    assert not result["new_order_authorized"] and not result["mark_to_market_equity_simulated"]
    with pytest.raises(ValueError, match="digest mismatch"):
        portfolio_report(obs, ticks+b"\n", policy, provenance, limits)

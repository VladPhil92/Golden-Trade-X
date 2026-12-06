"""Offline portfolio admission and closed-result risk replay.

Uses isolated quote replay, not live orders, broker margin, marked-to-market
equity or a portfolio execution engine. All risk budgets are operator inputs.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

try:
    from scripts.agent_memory import strict_json
    from scripts.strategy_shadow_replay import build_report, digest, parse_observations
except ModuleNotFoundError:
    from agent_memory import strict_json
    from strategy_shadow_replay import build_report, digest, parse_observations

VERSION = "PORTFOLIO_ADMISSION_REPLAY_V1"
MAX_BYTES = 128*1024*1024
MAX_OBSERVATIONS = 20000
RESOLVED = {"STOP", "TARGET", "TIME"}
CENSORED = {"CENSORED_TICK_GAP", "CENSORED_END_OF_DATA"}


def validate_limits(limits):
    fields = {"risk_per_position_bps", "max_portfolio_risk_bps", "max_symbol_risk_bps",
              "max_concurrent_positions", "max_closed_drawdown_bps"}
    if not isinstance(limits, dict) or set(limits) != fields:
        raise ValueError("invalid portfolio limits contract")
    if any(type(v) is not int or v <= 0 for v in limits.values()):
        raise ValueError("limits must be positive integers")
    risk, total, symbol = (limits[k] for k in ("risk_per_position_bps",
                           "max_portfolio_risk_bps", "max_symbol_risk_bps"))
    if not risk <= symbol <= total <= 10000:
        raise ValueError("inconsistent nominal risk limits")
    if limits["max_concurrent_positions"] > 100 or limits["max_closed_drawdown_bps"] > 10000:
        raise ValueError("limit outside supported range")
    return dict(limits)


def simulation(outcomes, limits, *, allocation=None):
    limits = validate_limits(limits)
    risk = limits["risk_per_position_bps"]
    rows, events, unavailable = {}, defaultdict(lambda: [[], []]), Counter()
    for row in outcomes:
        ident = tuple(row["identity"])
        if len(ident) != 6 or ident in rows:
            raise ValueError("duplicate or invalid opportunity identity")
        rows[ident] = row
        status, entry, exit_at, net = (row[k] for k in ("status", "entry_ms", "exit_ms", "net_r"))
        if entry is None:
            if status in RESOLVED | CENSORED or exit_at is not None or net is not None:
                raise ValueError("inconsistent missing entry")
            unavailable[status] += 1
            continue
        if type(entry) is not int or entry < (ident[4]+1)*1000:
            raise ValueError("invalid entry timestamp")
        if status in RESOLVED:
            if (type(exit_at) is not int or exit_at < entry or type(net) not in (int, float)
                    or not math.isfinite(net)):
                raise ValueError("invalid resolved outcome")
            events[exit_at][1].append(ident)
        elif status not in CENSORED or exit_at is not None or net is not None:
            raise ValueError("invalid censored outcome")
        events[entry][0].append(ident)

    if allocation is not None:
        if not isinstance(allocation, dict) or set(allocation) != {"symbol_caps_bps", "strategy_caps_bps"}:
            raise ValueError("invalid allocation cap contract")
        for field, index, maximum in (("symbol_caps_bps", 3, limits["max_symbol_risk_bps"]),
                                      ("strategy_caps_bps", 5, limits["max_portfolio_risk_bps"])):
            caps = allocation[field]
            if (not isinstance(caps, dict) or set(caps) != {i[index] for i in rows}
                    or any(type(v) is not int or not 0 <= v <= maximum for v in caps.values())):
                raise ValueError("invalid allocation caps or incomplete sleeve coverage")
    # Risk is a fixed nominal fraction of initial reference capital. Closing
    # balance index starts at 100; it is not mark-to-market account equity.
    active, symbol_used, strategy_used = {}, Counter(), Counter()
    accepted, rejected, closed, audit = set(), Counter(), [], []
    reserved = peak_reserved = peak_concurrent = 0
    balance = peak_balance = 100.0
    max_dd = 0.0
    tripped = False
    for stamp, (entries, exits) in sorted(events.items()):
        # Same-ms entries precede all same-ms exits, including their own.
        # Identity ordering is fixed before outcomes are read; no ranking by P&L.
        for ident in sorted(entries):
            symbol = ident[3]
            reason = None
            if tripped:
                reason = "CLOSED_DRAWDOWN_CIRCUIT_BREAKER"
            elif len(active) >= limits["max_concurrent_positions"]:
                reason = "CONCURRENT_POSITION_LIMIT"
            elif reserved+risk > limits["max_portfolio_risk_bps"]:
                reason = "PORTFOLIO_RISK_LIMIT"
            elif symbol_used[symbol]+risk > limits["max_symbol_risk_bps"]:
                reason = "SYMBOL_RISK_LIMIT"
            elif allocation is not None and symbol_used[symbol]+risk > allocation["symbol_caps_bps"][symbol]:
                reason = "ALLOCATION_SYMBOL_CAP"
            elif allocation is not None and strategy_used[ident[5]]+risk > allocation["strategy_caps_bps"][ident[5]]:
                reason = "ALLOCATION_STRATEGY_CAP"
            if reason:
                rejected[reason] += 1
                audit.append({"time_msc": stamp, "identity": list(ident), "event": "SKIPPED",
                              "reason": reason, "reserved_bps": reserved})
                continue
            active[ident] = risk
            accepted.add(ident)
            reserved += risk
            symbol_used[symbol] += risk
            strategy_used[ident[5]] += risk
            peak_reserved = max(peak_reserved, reserved)
            peak_concurrent = max(peak_concurrent, len(active))
            audit.append({"time_msc": stamp, "identity": list(ident), "event": "ADMITTED_SIMULATION",
                          "reserved_bps": reserved})
        # Aggregate simultaneous realized outcomes before evaluating drawdown;
        # no arbitrary intra-millisecond balance path.
        batch = []
        for ident in sorted(exits):
            if ident not in active:
                continue
            nominal = active.pop(ident)
            reserved -= nominal
            symbol_used[ident[3]] -= nominal
            strategy_used[ident[5]] -= nominal
            net = rows[ident]["net_r"]
            change = net*(nominal/100)
            if not math.isfinite(change):
                raise ValueError("nonfinite reference balance change")
            batch.append(change)
            closed.append(net)
            audit.append({"time_msc": stamp, "identity": list(ident), "event": "CLOSED_SIMULATION",
                          "net_r": net, "reference_balance_change": change,
                          "reserved_bps": reserved})
        if batch:
            balance += math.fsum(batch)
            if not math.isfinite(balance):
                raise ValueError("nonfinite reference balance")
            peak_balance = max(peak_balance, balance)
            dd = (peak_balance-balance)/peak_balance*10000
            if not math.isfinite(dd):
                raise ValueError("nonfinite closed drawdown")
            max_dd = max(max_dd, dd)
            if not tripped and (dd >= limits["max_closed_drawdown_bps"]
                                or math.isclose(dd, limits["max_closed_drawdown_bps"], abs_tol=1e-9)):
                tripped = True
                audit.append({"time_msc": stamp, "event": "CIRCUIT_BREAKER_LATCHED",
                              "closed_drawdown_bps": dd})
    if len(accepted) != len(closed)+len(active):
        raise ValueError("inconsistent simulated position accounting")
    return {"status": "INCOMPLETE_CENSORED_POSITIONS" if active else "DESCRIPTIVE_CLOSED_REPLAY",
            "observations": len(rows), "no_modeled_entry_counts": dict(sorted(unavailable.items())),
            "admitted": len(accepted), "skipped_counts": dict(sorted(rejected.items())),
            "closed": len(closed), "unresolved_admitted": len(active),
            "unresolved_identities": [list(i) for i in sorted(active)],
            "remaining_reserved_bps": reserved, "peak_reserved_bps": peak_reserved,
            "peak_concurrent_positions": peak_concurrent,
            "closed_only_balance_index": balance, "closed_only_peak_balance_index": peak_balance,
            "max_closed_drawdown_bps": max_dd, "circuit_breaker_latched": tripped,
            "final_reference_balance_index": None if active else balance,
            "audit": audit}


def portfolio_report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw):
    if any(not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES
           for raw in (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw)):
        raise ValueError("invalid input size")
    limits = validate_limits(strict_json(limits_raw.decode("utf-8")))
    strict_json(policy_raw.decode("utf-8"))
    strict_json(provenance_raw.decode("utf-8"))
    observations, _ = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    isolated = build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    result = simulation(isolated["outcomes"], limits)
    return {"schema": 1, "model": VERSION, "limits": limits,
            "limits_sha256": digest(limits_raw), "input_provenance": isolated["provenance"],
            "input_provenance_sha256": isolated["provenance_sha256"],
            "replay_policy": isolated["policy"], "simulation": result,
            "source_authentication_verified": False, "broker_margin_simulated": False,
            "mark_to_market_equity_simulated": False, "official_oos": False,
            "profitability_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False, "automatic_promotion_authorized": False,
            "limitations": [
                "Fixed nominal initial-capital risk, not lot sizing or broker margin.",
                "Gross stop-distance reservations; actual losses can exceed nominal risk.",
                "Closed-result drawdown only; intratrade equity drawdown is unknown.",
                "Independent fills reused; no market impact, liquidity or netting simulation.",
                "No correlation discount, position exit automation or live risk reservation.",
                "Censored admitted positions remain reserved; final reference balance is unknown."]}


def read(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError("input exceeds size budget")
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("observations", "ticks", "policy", "provenance", "limits", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = portfolio_report(*(read(getattr(args, name)) for name in
                                    ("observations", "ticks", "policy", "provenance", "limits")))
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({"status": result["simulation"]["status"],
                          "admitted": result["simulation"]["admitted"],
                          "unresolved": result["simulation"]["unresolved_admitted"],
                          "new_order_authorized": False}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "GTX portfolio replay rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

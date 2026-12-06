"""Operator-run, read-only DEMO preflight. Never authorizes or sends orders."""
from __future__ import annotations

import argparse
import json
import time
import sqlite3
from pathlib import Path

try:
    from scripts import agent_execution_state as lifecycle
    from scripts.agent_mt5_capture import verify_terminal, check_clock, save_json
    from scripts.agent_margin_contract import snapshot, compare_frozen, quote, MAX_AGE, MAX_CONTRACT_BYTES
except ModuleNotFoundError:
    import agent_execution_state as lifecycle
    from agent_mt5_capture import verify_terminal, check_clock, save_json
    from agent_margin_contract import snapshot, compare_frozen, quote, MAX_AGE, MAX_CONTRACT_BYTES

VERSION = "SUPERVISED_DEMO_READ_ONLY_PREFLIGHT_V1"
MAX_DURATION_SECONDS = 30
MAX_INVENTORY = 10000


def inventory(mt5, server, login):
    # Unfiltered account-wide reads: external/manual trades must not disappear.
    result = {}
    for name, reader in (("positions", mt5.positions_get), ("orders", mt5.orders_get)):
        verify_terminal(mt5, server, login)
        rows = reader()
        verify_terminal(mt5, server, login)
        if not isinstance(rows, tuple) or len(rows) > MAX_INVENTORY:
            raise ValueError("unavailable or oversized "+name+" inventory")
        seen = set()
        for row in rows:
            ticket = getattr(row, "ticket", None)
            if type(ticket) is not int or not 0 < ticket <= 2**64-1 or ticket in seen:
                raise ValueError("invalid or duplicate inventory ticket")
            seen.add(ticket)
        result[name] = frozenset(seen)
    return result


def review_rehearsal(state):
    counts = {}
    for row in state["intents"].values():
        label = row["status"]
        counts[label] = counts.get(label, 0)+1
    flags = []
    if not state["halted"]:
        flags.append("REHEARSAL_NOT_HALTED")
    if state["usage"]["reserved_bps"] or state["usage"]["active_count"]:
        flags.append("REHEARSAL_RISK_REMAINS")
    if not counts.get("RESOLVED_SYNTHETIC"):
        flags.append("NO_RESOLVED_SYNTHETIC_REHEARSAL")
    return {"checkpoint": state["checkpoint"], "scope_id": state["scope_id"],
            "halted": state["halted"], "intent_status_counts": counts,
            "nominal_usage": state["usage"], "flags": flags,
            "broker_account_binding_verified": False}


def preflight(mt5, db, *, server, login, symbol, offset, frozen_raw,
              operator_acknowledged, clock=time.time, reference="BTCUSD"):
    if operator_acknowledged is not True:
        raise ValueError("explicit read-only diagnostic acknowledgement required")
    if not isinstance(server, str) or not server.strip() or type(login) is not int or login <= 0:
        raise ValueError("explicit DEMO server/login required")
    if not isinstance(symbol, str) or not symbol.strip() or len(symbol) > 64:
        raise ValueError("invalid exact instrument")
    rehearsal_before = lifecycle.status(db)
    verify_terminal(mt5, server, login)
    start = check_clock(mt5, offset, reference, clock)
    context, account_before = snapshot(mt5, server, login, symbol)
    frozen = compare_frozen(frozen_raw, context)
    q = quote(mt5, symbol, offset, clock)
    inv_before = inventory(mt5, server, login)
    inv_after = inventory(mt5, server, login)
    final_context, account_after = snapshot(mt5, server, login, symbol)
    if final_context != context:
        raise ValueError("account or contract context changed")
    q_after = quote(mt5, symbol, offset, clock)
    end = check_clock(mt5, offset, reference, clock)
    verify_terminal(mt5, server, login)
    rehearsal_after = lifecycle.status(db)
    if rehearsal_before != rehearsal_after:
        raise ValueError("rehearsal checkpoint changed")
    finished = int(clock())
    timeline = [start["host_utc"], q["host_utc"], q_after["host_utc"],
                end["host_utc"], finished]
    if timeline != sorted(timeline) or finished-timeline[0] > MAX_DURATION_SECONDS:
        raise ValueError("preflight clock regression or duration exceeded")
    if (q_after["raw_time_msc"] < q["raw_time_msc"]
            or end["raw_tick_time"] < start["raw_tick_time"]):
        raise ValueError("quote timestamp regression")
    if finished-q["corrected_time_candidate_msc"]//1000 > MAX_AGE:
        raise ValueError("initial instrument quote aged during preflight")
    rehearsal = review_rehearsal(rehearsal_before)
    flags = list(rehearsal["flags"])
    if frozen["status"] != "OBSERVED_FIELDS_MATCH":
        flags.append("FROZEN_ENVIRONMENT_MISMATCH")
    if inv_before != inv_after:
        flags.append("ACCOUNT_INVENTORY_CHANGED")
    if inv_before["positions"] or inv_after["positions"]:
        flags.append("OPEN_ACCOUNT_POSITIONS")
    if inv_before["orders"] or inv_after["orders"]:
        flags.append("PENDING_ACCOUNT_ORDERS")
    if any(a["margin"] != 0 for a in (account_before, account_after)):
        flags.append("NONZERO_USED_MARGIN")
    if any(a["equity"] <= 0 or a["margin_free"] <= 0
           for a in (account_before, account_after)):
        flags.append("NONPOSITIVE_EQUITY_OR_FREE_MARGIN")
    return {"schema": 1, "model": VERSION,
            "status": "OBSERVATIONS_REQUIRE_REVIEW" if flags else "READ_ONLY_CHECKS_CONSISTENT",
            "review_flags": sorted(flags),
            "mandatory_unresolved_requirements": [
                "AUTHENTICATED_BROKER_HISTORY_AND_POSITION_RECONCILIATION",
                "ACCOUNT_WIDE_ATOMIC_ACTUAL_RISK_COORDINATION",
                "INDEPENDENT_EXECUTION_AND_RECOVERY_VALIDATION",
                "SEPARATE_EXPLICIT_OPERATOR_EXECUTION_AUTHORIZATION"],
            "observed_at_utc": finished, "context": context,
            "frozen_environment_comparison": frozen,
            "clock_before": start, "clock_after": end,
            "quote_before": q, "quote_after": q_after,
            "inventory_counts_before": {k: len(v) for k, v in inv_before.items()},
            "inventory_counts_after": {k: len(v) for k, v in inv_after.items()},
            "inventory_ticket_sets_equal": inv_before == inv_after,
            "rehearsal": rehearsal,
            "operator_read_only_acknowledged": True,
            "local_demo_identity_checked": True, "python_trading_disabled": True,
            "account_snapshot_atomic": False, "broker_history_verified": False,
            "source_authentication_verified": False, "actual_risk_reserved": False,
            "execution_ready": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False, "automatic_promotion_authorized": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("terminal", "db", "frozen-environment", "output"):
        p.add_argument("--"+name, required=True, type=Path)
    p.add_argument("--server", required=True)
    p.add_argument("--login", required=True, type=int)
    p.add_argument("--symbol", required=True)
    p.add_argument("--server-offset-seconds", required=True, type=int)
    p.add_argument("--clock-reference", default="BTCUSD")
    p.add_argument("--acknowledge-read-only", action="store_true")
    args = p.parse_args()
    if not args.acknowledge_read_only or not args.terminal.is_file() or args.output.exists():
        p.error("acknowledgement, existing terminal executable and new output required")
    try:
        with args.frozen_environment.open("rb") as f:
            raw = f.read(MAX_CONTRACT_BYTES+1)
        if not 0 < len(raw) <= MAX_CONTRACT_BYTES:
            raise ValueError("invalid frozen environment size")
        # Verify the independent rehearsal before opening an MT5 connection.
        lifecycle.status(args.db)
        import MetaTrader5 as mt5
    except (ImportError, ValueError, OSError, sqlite3.Error) as exc:
        p.exit(2, "GTX preflight rejected: "+str(exc)+"\n")
    if not mt5.initialize(str(args.terminal), timeout=10000):
        p.error("MT5 IPC initialization failed")
    try:
        result = preflight(mt5, args.db, server=args.server, login=args.login,
                           symbol=args.symbol, offset=args.server_offset_seconds,
                           frozen_raw=raw, operator_acknowledged=args.acknowledge_read_only,
                           reference=args.clock_reference)
        save_json(args.output, result)
        print(json.dumps({k: result[k] for k in ("status", "review_flags", "execution_ready",
                                                "new_order_authorized")}, indent=2))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error,
            ArithmeticError) as exc:
        p.exit(2, "GTX preflight rejected: "+str(exc)+"\n")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()

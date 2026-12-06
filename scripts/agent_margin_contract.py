"""One-shot read-only DEMO contract and standalone margin diagnostic.

No order submission, strategy selection, sizing recommendation, journal writes,
automatic permission changes or live execution. Operator supplies volume and
hypothetical adverse price distance explicitly.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from decimal import Decimal
from pathlib import Path

try:
    from scripts.agent_memory import strict_json
    from scripts.agent_mt5_capture import verify_terminal, check_clock, save_json
    from scripts.execution_environment import validate_execution_environment
except ModuleNotFoundError:
    from agent_memory import strict_json
    from agent_mt5_capture import verify_terminal, check_clock, save_json
    from execution_environment import validate_execution_environment

VERSION = "DEMO_MARGIN_CONTRACT_DIAGNOSTIC_V1"
MAX_AGE = 5
MAX_DURATION = 30
MAX_CONTRACT_BYTES = 65536


def number(value, name, *, positive=False, nonnegative=False):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("invalid numeric field: "+name)
    if (positive and value <= 0) or (nonnegative and value < 0):
        raise ValueError("invalid numeric field: "+name)
    return float(value)


def integer(value, name, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("invalid integer field: "+name)
    return value


def currency(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 16:
        raise ValueError("invalid currency: "+name)
    return value.upper()


def snapshot(mt5, server, login, symbol):
    a, terminal = verify_terminal(mt5, server, login)
    info = mt5.symbol_info(symbol)
    if info is None or not info.visible or info.name != symbol:
        raise ValueError("symbol must already be visible under the exact name")
    spec = {}
    for field in ("point", "trade_contract_size", "trade_tick_size",
                  "volume_min", "volume_max", "volume_step"):
        spec[field] = number(getattr(info, field), field, positive=True)
    for field in ("trade_tick_value", "trade_tick_value_profit", "trade_tick_value_loss",
                  "volume_limit", "margin_initial", "margin_maintenance"):
        spec[field] = number(getattr(info, field), field, nonnegative=True)
    for field in ("digits", "trade_calc_mode", "trade_mode", "trade_stops_level",
                  "trade_freeze_level", "order_mode", "filling_mode"):
        spec[field] = integer(getattr(info, field), field)
    for field in ("currency_base", "currency_profit", "currency_margin"):
        spec[field] = currency(getattr(info, field), field)
    if spec["volume_min"] > spec["volume_max"]:
        raise ValueError("invalid volume bounds")
    if spec["digits"] > 12 or spec["trade_tick_size"] < spec["point"]:
        raise ValueError("unsupported price precision")
    if Decimal(str(spec["point"])) != Decimal(10)**(-spec["digits"]):
        raise ValueError("point/digits mismatch")
    tick_units = Decimal(str(spec["trade_tick_size"]))/Decimal(str(spec["point"]))
    if tick_units != tick_units.to_integral_value():
        raise ValueError("tick size not representable at declared price precision")
    if not isinstance(a.company, str) or not a.company.strip():
        raise ValueError("missing account company")
    context = {"account_company": a.company, "account_server": a.server,
               "account_currency": currency(a.currency, "account"),
               "leverage": integer(a.leverage, "leverage", 1),
               "margin_mode": integer(a.margin_mode, "margin_mode"),
               "terminal_build": integer(terminal.build, "build", 1),
               "symbol": symbol, "symbol_contract": spec}
    account = {field: number(getattr(a, field), field) for field in
               ("balance", "equity", "margin", "margin_free")}
    if account["margin"] < 0:
        raise ValueError("negative used margin")
    verify_terminal(mt5, server, login)
    return context, account


def quote(mt5, symbol, offset, clock):
    tick = mt5.symbol_info_tick(symbol)
    now = int(clock())
    if tick is None:
        raise ValueError("symbol quote unavailable")
    raw = integer(tick.time_msc, "tick time_msc", 1)
    sec = integer(tick.time, "tick time", 1)
    if raw//1000 != sec:
        raise ValueError("inconsistent quote timestamp")
    corrected = raw-offset*1000
    # Host clock is sampled at second granularity; allow same-second
    # fractional quote time but never a quote from a later whole second.
    age = now-corrected//1000
    if not 0 <= age <= MAX_AGE:
        raise ValueError("symbol quote stale or clock mismatch")
    bid = number(tick.bid, "bid", positive=True)
    ask = number(tick.ask, "ask", positive=True)
    if bid > ask:
        raise ValueError("crossed quote")
    return {"bid": bid, "ask": ask, "raw_time_msc": raw,
            "corrected_time_candidate_msc": corrected, "host_utc": now,
            "age_seconds": age}


def compare_frozen(raw, context):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_CONTRACT_BYTES:
        raise ValueError("invalid frozen environment size")
    obj = strict_json(raw.decode("utf-8"))
    if not isinstance(obj, dict) or type(obj.get("schema_version")) is not int:
        raise ValueError("invalid frozen environment schema")
    frozen = validate_execution_environment(obj)
    if frozen["approved"] is not True or frozen["symbol_contract"] is None:
        raise ValueError("approved environment with symbol contract required")
    if frozen["symbol"] != context["symbol"]:
        raise ValueError("frozen environment symbol differs from requested instrument")
    pairs = {k: (frozen[k], context[k]) for k in ("account_company", "account_server",
                                               "symbol", "leverage")}
    pairs["mt5_build"] = (frozen["mt5_build"], str(context["terminal_build"]))
    pairs["currency"] = (frozen["currency"], context["account_currency"])
    for k, v in frozen["symbol_contract"].items():
        pairs["symbol_contract."+k] = (v, context["symbol_contract"][k])
    mismatches = [{"field": k, "expected": expected, "observed": actual}
                  for k, (expected, actual) in sorted(pairs.items())
                  if expected != actual]
    return {"environment_id": frozen["environment_id"],
            "file_sha256": hashlib.sha256(raw).hexdigest(),
            "status": "MISMATCH" if mismatches else "OBSERVED_FIELDS_MATCH",
            "mismatches": mismatches, "official_attestation_verified": False}


def diagnose(mt5, *, server, login, symbol, volume, adverse_ticks, offset,
             frozen_raw, clock=time.time, reference="BTCUSD"):
    if not isinstance(server, str) or not server.strip() or type(login) is not int or login <= 0:
        raise ValueError("explicit DEMO server/login required")
    if not isinstance(symbol, str) or not symbol.strip() or len(symbol) > 64:
        raise ValueError("invalid symbol")
    volume = number(volume, "volume", positive=True)
    integer(adverse_ticks, "adverse_ticks", 1)
    if adverse_ticks > 1_000_000:
        raise ValueError("adverse tick distance exceeds diagnostic bound")
    verify_terminal(mt5, server, login)
    before = check_clock(mt5, offset, reference, clock)
    context, account_before = snapshot(mt5, server, login, symbol)
    spec = context["symbol_contract"]
    if not spec["volume_min"] <= volume <= spec["volume_max"]:
        raise ValueError("volume outside broker bounds")
    v, step = Decimal(str(volume)), Decimal(str(spec["volume_step"]))
    if v % step:
        raise ValueError("volume not aligned to broker step")
    frozen = compare_frozen(frozen_raw, context)
    q = quote(mt5, symbol, offset, clock)
    verify_terminal(mt5, server, login)
    if q["host_utc"] < before["host_utc"]:
        raise ValueError("host clock regressed")
    tick_size = Decimal(str(spec["trade_tick_size"]))
    for price in (q["bid"], q["ask"]):
        if Decimal(str(price)) % tick_size:
            raise ValueError("quote not aligned to tick size")
    results = []
    for side, action, sign, price in (
            ("BUY", mt5.ORDER_TYPE_BUY, 1, q["ask"]),
            ("SELL", mt5.ORDER_TYPE_SELL, -1, q["bid"])):
        adverse = float(Decimal(str(price))-sign*adverse_ticks*tick_size)
        if not math.isfinite(adverse) or adverse <= 0 or sign*(price-adverse) <= 0:
            raise ValueError("invalid adverse price geometry")
        verify_terminal(mt5, server, login)
        margin = number(mt5.order_calc_margin(action, symbol, volume, price),
                        "standalone margin", nonnegative=True)
        verify_terminal(mt5, server, login)
        pnl = number(mt5.order_calc_profit(action, symbol, volume, price, adverse),
                     "hypothetical gross P/L")
        verify_terminal(mt5, server, login)
        if pnl >= 0:
            raise ValueError("adverse price did not produce a negative gross result")
        results.append({"side": side, "volume_lots": volume, "reference_entry": price,
                        "hypothetical_adverse_exit": adverse,
                        "standalone_margin_account_currency": margin,
                        "gross_adverse_pnl_account_currency": pnl})
    final_context, account_after = snapshot(mt5, server, login, symbol)
    if final_context != context:
        raise ValueError("contract or account context changed during calculation")
    q_after = quote(mt5, symbol, offset, clock)
    after = check_clock(mt5, offset, reference, clock)
    verify_terminal(mt5, server, login)
    timeline = [before["host_utc"], q["host_utc"], q_after["host_utc"], after["host_utc"]]
    if timeline != sorted(timeline) or timeline[-1]-timeline[0] > MAX_DURATION:
        raise ValueError("diagnostic clock regression or duration exceeded")
    if q_after["raw_time_msc"] < q["raw_time_msc"] or after["raw_tick_time"] < before["raw_tick_time"]:
        raise ValueError("quote clock regressed")
    if timeline[-1]-q["corrected_time_candidate_msc"]//1000 > MAX_AGE:
        raise ValueError("reference quote aged during calculation")
    return {"schema": 1, "model": VERSION, "status": "DESCRIPTIVE_DEMO_CALCULATION",
            "context": context, "frozen_environment_comparison": frozen,
            "account_before": account_before, "account_after": account_after,
            "server_offset_seconds": offset, "clock_check_before": before,
            "clock_check_after": after, "reference_quote": q, "quote_after": q_after,
            "adverse_distance_ticks": adverse_ticks, "calculations": results,
            "python_trading_disabled": True, "account_snapshot_atomic": False,
            "existing_positions_in_margin_calculation": False,
            "commission_swap_slippage_in_pnl": False,
            "order_feasibility_verified": False, "official_oos": False,
            "source_authentication_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False, "automatic_promotion_authorized": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--terminal", type=Path)
    p.add_argument("--server", required=True)
    p.add_argument("--login", required=True, type=int)
    p.add_argument("--symbol", required=True)
    p.add_argument("--volume", required=True, type=float)
    p.add_argument("--adverse-ticks", required=True, type=int)
    p.add_argument("--server-offset-seconds", required=True, type=int)
    p.add_argument("--clock-reference", default="BTCUSD")
    p.add_argument("--frozen-environment", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    if args.output.exists():
        p.error("output already exists")
    if args.terminal and not args.terminal.is_file():
        p.error("terminal executable not found")
    try:
        with args.frozen_environment.open("rb") as f:
            raw = f.read(MAX_CONTRACT_BYTES+1)
        if len(raw) > MAX_CONTRACT_BYTES:
            raise ValueError("frozen environment too large")
        import MetaTrader5 as mt5
    except (ImportError, OSError, ValueError) as exc:
        p.exit(2, "GTX diagnostic rejected: "+str(exc)+"\n")
    initialized = (mt5.initialize(str(args.terminal), timeout=10000) if args.terminal
                   else mt5.initialize(timeout=10000))
    if not initialized:
        p.error("MT5 IPC initialization failed")
    try:
        result = diagnose(mt5, server=args.server, login=args.login, symbol=args.symbol,
                          volume=args.volume, adverse_ticks=args.adverse_ticks,
                          offset=args.server_offset_seconds, frozen_raw=raw,
                          reference=args.clock_reference)
        save_json(args.output, result)
        print(json.dumps({"status": result["status"],
                          "environment_comparison": result["frozen_environment_comparison"]["status"],
                          "new_order_authorized": False}, indent=2))
    except (ValueError, TypeError, AttributeError, KeyError, OSError, OverflowError, ArithmeticError) as exc:
        p.exit(2, "GTX diagnostic rejected: "+str(exc)+"\n")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()

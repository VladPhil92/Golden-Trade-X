"""Local, one-shot read-only MT5 DEMO connector for GTX-FIO.

No login/password supplied, no order functions, no external trading permissions.
Operator runs this in Windows against an already open dedicated terminal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

try:
    from scripts.agent_perception import TIMEFRAMES, build_world
    from scripts.agent_memory import canonical
except ModuleNotFoundError:
    from agent_perception import TIMEFRAMES, build_world
    from agent_memory import canonical


def verify_terminal(mt5, expected_server=None, expected_login=None):
    account, terminal = mt5.account_info(), mt5.terminal_info()
    if account is None or terminal is None or not terminal.connected:
        raise ValueError("MT5 terminal/account not connected")
    if account.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
        raise ValueError("DEMO account required; real/contest account rejected")
    if getattr(terminal, "tradeapi_disabled", None) is not True:
        raise ValueError("Enable 'Disable automatic trading through external Python API' in MT5")
    if expected_server is not None and account.server != expected_server:
        raise ValueError("unexpected account server")
    if expected_login is not None and account.login != expected_login:
        raise ValueError("unexpected account login")
    return account, terminal


def inspect(mt5, symbols):
    account, terminal = verify_terminal(mt5)
    result = []
    for symbol in symbols:
        info = mt5.symbol_info(symbol)
        tick = mt5.symbol_info_tick(symbol) if info is not None else None
        result.append({"symbol": symbol, "exists": info is not None,
                       "visible": bool(info.visible) if info is not None else False,
                       "last_tick_utc": int(tick.time) if tick is not None else None})
    return {"status": "CONNECTED_DEMO_READ_ONLY", "server": account.server,
            "account_suffix": str(account.login)[-4:], "terminal_build": terminal.build,
            "python_trading_disabled": True, "symbols": result,
            "new_order_authorized": False}


def capture(mt5, symbols, count, clock=time.time):
    if type(count) is not int or not 31 <= count <= 128:
        raise ValueError("bars must be between 31 and 128")
    account, _ = verify_terminal(mt5)
    series, errors = [], []
    for symbol in symbols:
        for tf, seconds in TIMEFRAMES.items():
            # Identity checks before and after each read; no account switching.
            verify_terminal(mt5, account.server, account.login)
            rates = mt5.copy_rates_from_pos(symbol, getattr(mt5, "TIMEFRAME_"+tf), 1, count)
            received = int(clock())
            verify_terminal(mt5, account.server, account.login)
            if rates is None or not 31 <= len(rates) <= count:
                errors.append({"symbol": symbol, "timeframe": tf,
                               "reason": "insufficient history or unavailable symbol"})
                continue
            try:
                bars = []
                for row in rates:
                    start = int(row["time"])
                    bars.append({"start": start, "end": start+seconds, "received_at": received,
                                 "open": float(row["open"]), "high": float(row["high"]),
                                 "low": float(row["low"]), "close": float(row["close"]),
                                 "tick_volume": int(row["tick_volume"])})
                # Preserve original order; build_world validates chronology and price geometry.
                series.append({"symbol": symbol, "timeframe": tf,
                               "source": "MT5:"+account.server, "bars": bars})
            except (ValueError, TypeError, KeyError, OverflowError):
                errors.append({"symbol": symbol, "timeframe": tf, "reason": "invalid MT5 row"})
    now = int(clock())
    bundle = {"schema": 2, "clock_id": "UTC_UNIX_SECONDS", "series": series, "context": []}
    report = build_world(bundle, now)
    valid = {(s["symbol"], tf) for s in report["symbols"] for tf in s["frames"]}
    expected = {(symbol, tf) for symbol in symbols for tf in TIMEFRAMES}
    manifest = {"schema": 1, "source": "MT5", "server": account.server,
                "captured_at": now, "capture_errors": errors,
                "missing_or_rejected_series": [list(x) for x in sorted(expected-valid)],
                "bundle_sha256": hashlib.sha256(canonical(bundle).encode("utf-8")).hexdigest(),
                "status": "COMPLETE_DESCRIPTIVE_CAPTURE" if valid == expected else "PARTIAL_OR_STALE_CAPTURE",
                "historical_receipt_times_verified": False, "session_gaps_verified": False,
                "macro_news_connected": False, "new_order_authorized": False}
    return bundle, report, manifest


def save_json(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--terminal", type=Path, help="explicit terminal64.exe path if multiple terminals exist")
    parser.add_argument("--server", help="expected exact DEMO server (optional pin)")
    parser.add_argument("--login", type=int, help="expected DEMO login (optional pin; never printed)")
    parser.add_argument("--symbols", nargs="+", default=["GOLD", "BTCUSD"])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("diagnose")
    collect = commands.add_parser("capture")
    collect.add_argument("--bars", type=int, default=64)
    collect.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= len(args.symbols) <= 4 or len(set(args.symbols)) != len(args.symbols):
        parser.error("provide 1–4 unique symbols")
    if any(not s.strip() or len(s) > 64 for s in args.symbols):
        parser.error("invalid symbol name")
    if args.terminal and not args.terminal.is_file():
        parser.error("terminal executable not found")
    try:
        import MetaTrader5 as mt5
    except ImportError:
        parser.error("Install the MetaTrader5 Python package on Windows")
    options = {"timeout": 10000}
    initialized = mt5.initialize(str(args.terminal), **options) if args.terminal else mt5.initialize(**options)
    if not initialized:
        parser.error("MT5 IPC initialization failed; confirm terminal and Python installation")
    try:
        verify_terminal(mt5, args.server, args.login)
        if args.command == "diagnose":
            print(json.dumps(inspect(mt5, args.symbols), indent=2))
        else:
            if args.server is None or args.login is None:
                parser.error("capture requires explicit --server and --login pins")
            bundle, report, manifest = capture(mt5, args.symbols, args.bars)
            verify_terminal(mt5, args.server, args.login)
            args.output_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
            save_json(args.output_dir / "market-bundle.json", bundle)
            save_json(args.output_dir / "world-report.json", report)
            save_json(args.output_dir / "capture-manifest.json", manifest)
            print(json.dumps(manifest, indent=2))
    except (ValueError, TypeError, OSError, OverflowError) as exc:
        parser.exit(2, "GTX connection rejected: "+str(exc)+"\n")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()

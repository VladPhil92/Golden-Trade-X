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


class TerminalCheckError(ValueError):
    """Typed local diagnostic, preserving the existing capture error contract."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class ClockReferenceUnavailable(ValueError):
    """Reference tick absent; does not identify a network failure."""


def verify_terminal(mt5, expected_server=None, expected_login=None):
    account, terminal = mt5.account_info(), mt5.terminal_info()
    if account is None or terminal is None:
        raise TerminalCheckError("TERMINAL_OR_ACCOUNT_UNAVAILABLE", "MT5 terminal/account not connected")
    if not terminal.connected:
        raise TerminalCheckError("TERMINAL_DISCONNECTED", "MT5 terminal/account not connected")
    if account.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
        raise TerminalCheckError("NON_DEMO_ACCOUNT", "DEMO account required; real/contest account rejected")
    if getattr(terminal, "tradeapi_disabled", None) is not True:
        raise TerminalCheckError("PYTHON_TRADING_NOT_BLOCKED", "Enable 'Disable automatic trading through external Python API' in MT5")
    if expected_server is not None and account.server != expected_server:
        raise TerminalCheckError("ACCOUNT_SERVER_MISMATCH", "unexpected account server")
    if expected_login is not None and account.login != expected_login:
        raise TerminalCheckError("ACCOUNT_LOGIN_MISMATCH", "unexpected account login")
    return account, terminal


def inspect(mt5, symbols):
    account, terminal = verify_terminal(mt5)
    result = []
    for symbol in symbols:
        info = mt5.symbol_info(symbol)
        tick = mt5.symbol_info_tick(symbol) if info is not None else None
        result.append({"symbol": symbol, "exists": info is not None,
                       "visible": bool(info.visible) if info is not None else False,
                       "last_tick_raw": int(tick.time) if tick is not None else None})
    return {"status": "CONNECTED_DEMO_READ_ONLY", "server": account.server,
            "account_suffix": str(account.login)[-4:], "terminal_build": terminal.build,
            "python_trading_disabled": True, "symbols": result,
            "new_order_authorized": False}


CLOCK_RETRY_DELAYS = (0.2, 0.35, 0.55, 0.75, 0.9)


class ClockReferenceAgeError(ValueError):
    """Preserve the original strict clock contract and expose the reason locally."""

    def __init__(self, age, host_utc):
        super().__init__("clock reference stale or offset incorrect; verify fresh BTCUSD tick and PC clock")
        self.age = age
        self.host_utc = host_utc


def check_clock(mt5, offset, reference, clock):
    """Validate an explicitly supplied offset against a fresh reference quote."""
    if type(offset) is not int or abs(offset) > 14*3600 or offset % 900:
        raise ValueError("server offset must be a signed multiple of 900 seconds within +/-14 hours")
    tick = mt5.symbol_info_tick(reference)
    now = int(clock())
    if tick is None or int(tick.time) <= 0:
        raise ClockReferenceUnavailable("clock reference quote unavailable")
    raw = int(tick.time)
    age = now - (raw - offset)
    if not 0 <= age <= 60:
        raise ClockReferenceAgeError(age, now)
    return {"reference": reference, "raw_tick_time": raw, "host_utc": now,
            "corrected_tick_utc": raw-offset, "corrected_tick_age_seconds": age}


def health_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False, ensure_ascii=True).encode("utf-8")).hexdigest()


def connection_health(mt5, *, expected_server, expected_login, offset,
                      reference="BTCUSD", clock=time.time):
    """One explicit read-only observation of an already attached terminal.

    Reuse terminal and reference validation; no initialization, retries,
    login, sleep, bar queries or process management. IPC may still block.
    A stale/future quote does not establish an internet outage or its cause.
    """
    if (not isinstance(expected_server, str) or not 1 <= len(expected_server) <= 128
            or type(expected_login) is not int or not 1 <= expected_login <= 2**63-1
            or not isinstance(reference, str) or not 1 <= len(reference) <= 64
            or type(offset) is not int or abs(offset) > 14*3600 or offset % 900):
        raise ValueError("invalid explicit connection diagnostic policy")

    def timestamp():
        now = int(clock())
        if not 0 < now < 253402300800:
            raise ValueError("invalid diagnostic timestamp")
        return now

    start = timestamp()
    last = start
    age = None
    quote_at = None
    terminal_checks = 0

    def checked_clock():
        nonlocal last
        now = timestamp()
        if now < last:
            raise TerminalCheckError("HOST_CLOCK_REGRESSION", "diagnostic clock regressed")
        last = now
        return now

    try:
        verify_terminal(mt5, expected_server, expected_login)
        terminal_checks = 1
        try:
            quote = check_clock(mt5, offset, reference, checked_clock)
            age = quote["corrected_tick_age_seconds"]
            quote_at = quote["host_utc"]
            status = "REFERENCE_FRESH"
        except ClockReferenceUnavailable:
            status = "REFERENCE_UNAVAILABLE"
        except ClockReferenceAgeError as exc:
            age = exc.age
            quote_at = exc.host_utc
            status = ("REFERENCE_FUTURE_OR_OFFSET_MISMATCH" if age < 0
                      else "REFERENCE_STALE_OR_OFFSET_MISMATCH")
        verify_terminal(mt5, expected_server, expected_login)
        terminal_checks = 2
        checked_clock()
        if status == "REFERENCE_FRESH" and age + last - quote_at > 60:
            status = "REFERENCE_STALE_DURING_CHECK"
    except TerminalCheckError as exc:
        status = exc.code
        age = None
    except (OSError, RuntimeError, ValueError, TypeError, AttributeError, OverflowError):
        status = "DIAGNOSTIC_READ_UNVERIFIED"
        age = None
    result = {
        "schema": 1, "model": "GTX_MT5_CONNECTION_HEALTH_V1", "status": status,
        "policy_sha256": health_digest({"server": expected_server, "login": expected_login,
                                        "offset": offset, "reference": reference}),
        "started_at_utc": start, "last_observed_utc": last,
        "clock_reference": reference, "declared_offset_seconds": offset,
        "reference_observed_at_utc": quote_at,
        "corrected_tick_age_at_reference_seconds": age,
        "terminal_checks_completed": terminal_checks,
        "demo_identity_and_api_block_observed": terminal_checks == 2,
        "fresh_reference_observed": status == "REFERENCE_FRESH",
        "internet_outage_verified": False, "root_cause_verified": False,
        "process_exit_verified": False, "continuous_availability_verified": False,
        "automatic_reconnect_authorized": False, "acquisition_authorized": False,
        "training_authorized": False, "new_order_authorized": False,
    }
    result["report_sha256"] = health_digest(result)
    return result


def capture_clock(mt5, offset, reference, clock, sleep, server, login):
    """Resample only a one-second lead; never accept a future quote."""
    previous = None
    for attempt in range(len(CLOCK_RETRY_DELAYS)+1):
        verify_terminal(mt5, server, login)
        try:
            result = check_clock(mt5, offset, reference, clock)
        except ClockReferenceAgeError as exc:
            verify_terminal(mt5, server, login)
            if previous is not None and exc.host_utc < previous:
                raise ValueError("host clock regressed during reference retry") from exc
            if exc.age != -1:
                raise
            if attempt == len(CLOCK_RETRY_DELAYS):
                raise ValueError("clock reference ahead by one second after bounded retries") from exc
            previous = exc.host_utc
            sleep(CLOCK_RETRY_DELAYS[attempt])
        else:
            verify_terminal(mt5, server, login)
            if previous is not None and result["host_utc"] < previous:
                raise ValueError("host clock regressed during reference retry")
            return result
    raise AssertionError("unreachable clock retry state")


def capture(mt5, symbols, count, clock=time.time, server_offset_seconds=0, clock_reference="BTCUSD",
            *, expected_server=None, expected_login=None, sleep=time.sleep):
    if type(count) is not int or not 31 <= count <= 128:
        raise ValueError("bars must be between 31 and 128")
    account, _ = verify_terminal(mt5, expected_server, expected_login)
    server, login = account.server, account.login
    # One chronology across both reference checks, every series receipt and
    # final publication. Equality is valid for integer-second timestamps.
    previous_host = None

    def checked_clock():
        nonlocal previous_host
        now = int(clock())
        if previous_host is not None and now < previous_host:
            raise ValueError("host clock regressed during capture")
        previous_host = now
        return now

    before = capture_clock(mt5, server_offset_seconds, clock_reference, checked_clock, sleep, server, login)
    verify_terminal(mt5, server, login)
    series, errors = [], []
    for symbol in symbols:
        for tf, seconds in TIMEFRAMES.items():
            # Identity checks before and after each read; no account switching.
            verify_terminal(mt5, server, login)
            rates = mt5.copy_rates_from_pos(symbol, getattr(mt5, "TIMEFRAME_"+tf), 1, count)
            received = checked_clock()
            verify_terminal(mt5, server, login)
            if rates is None or not 31 <= len(rates) <= count:
                errors.append({"symbol": symbol, "timeframe": tf,
                               "reason": "insufficient history or unavailable symbol"})
                continue
            try:
                bars = []
                for row in rates:
                    start = int(row["time"]) - server_offset_seconds
                    bars.append({"start": start, "end": start+seconds, "received_at": received,
                                 "open": float(row["open"]), "high": float(row["high"]),
                                 "low": float(row["low"]), "close": float(row["close"]),
                                 "tick_volume": int(row["tick_volume"])})
                if server_offset_seconds and any(received-b["start"] > 14*86400 for b in bars):
                    raise ValueError("fixed-offset capture exceeds 14-day research window")
                # Preserve original order; build_world validates chronology and price geometry.
                series.append({"symbol": symbol, "timeframe": tf,
                               "source": "MT5:"+server, "bars": bars})
            except (ValueError, TypeError, KeyError, OverflowError):
                errors.append({"symbol": symbol, "timeframe": tf, "reason": "invalid MT5 row"})
    after = capture_clock(mt5, server_offset_seconds, clock_reference, checked_clock, sleep, server, login)
    verify_terminal(mt5, server, login)
    now = checked_clock()
    bundle = {"schema": 2, "clock_id": "UTC_UNIX_SECONDS", "series": series, "context": []}
    report = build_world(bundle, now)
    valid = {(s["symbol"], tf) for s in report["symbols"] for tf in s["frames"]}
    expected = {(symbol, tf) for symbol in symbols for tf in TIMEFRAMES}
    manifest = {"schema": 1, "source": "MT5", "server": server,
                "captured_at": now, "capture_errors": errors,
                "server_offset_seconds": server_offset_seconds,
                "clock_check_before": before, "clock_check_after": after,
                "historical_offsets_verified": False,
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
    collect.add_argument("--bars", type=int, default=32)
    collect.add_argument("--server-offset-seconds", type=int, required=True,
                         help="explicit raw server timestamp minus host UTC, in seconds")
    collect.add_argument("--clock-reference", default="BTCUSD", help="symbol with fresh ticks")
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
            bundle, report, manifest = capture(mt5, args.symbols, args.bars,
                                               server_offset_seconds=args.server_offset_seconds,
                                               clock_reference=args.clock_reference,
                                               expected_server=args.server, expected_login=args.login)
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

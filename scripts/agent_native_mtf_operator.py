"""Explicit Windows operator interface for bounded native MTF DEMO research.

Offline preflight/init/status never connect. Run uses the isolated worker
only; no order, training, automatic initialization or credential entry.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from functools import partial
import getpass
import os
from pathlib import Path
import sys
import time

from scripts import agent_timeframe_registry as tf
from scripts import agent_daily_session_calendar as calendar
from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_capture as capture
from scripts import agent_native_mtf_runtime as runtime
from scripts import agent_native_mtf_worker as worker

MODEL = "GTX_NATIVE_MTF_OPERATOR_V1"


def inputs(args):
    plan_raw = runtime.read(args.plan, campaign.MAX_PLAN_BYTES)
    profile_raw = runtime.read(args.profile, tf.MAX_PROFILE_BYTES)
    calendar_raw = runtime.read(args.calendar, calendar.MAX_CALENDAR_BYTES)
    plan = campaign.parse_plan(plan_raw, args.plan_sha256, profile_raw, calendar_raw)
    profile = tf.parse_profile(profile_raw, plan["profile_sha256"])
    return plan_raw, profile_raw, calendar_raw, plan, profile


def preflight(plan, profile):
    return {"schema": 1, "model": MODEL, "status": "OFFLINE_PLAN_VALID",
            "slot_count": plan["slot_count"], "start_utc": plan["start_utc"],
            "end_utc": plan["start_utc"]+plan["slot_count"]*campaign.CADENCE,
            "frames": list(tf.FRAMES), "symbol": profile["source"]["symbol"],
            "terminal_connected": False, "training_authorized": False,
            "new_order_authorized": False}


def status(root, plan_raw, plan_sha, profile_raw, calendar_raw, plan):
    """Inspect only at retained high-water cutoff; do not assert current coverage."""
    root = runtime.directory(root)
    with runtime.locked(root):
        cutoff = runtime.clock_high_water(root, plan_sha, plan["declared_at_utc"])
        entries, total = runtime.recover(root, plan, plan_sha, cutoff)
        report = campaign.reconcile(plan_raw, plan_sha, profile_raw, calendar_raw, entries, cutoff)
        return {"schema": 1, "model": MODEL, "status": "RETAINED_CHECKPOINT_ONLY",
                "retained_bytes": total, "reconciliation": report,
                "training_authorized": False, "new_order_authorized": False}



def audit_terminal(root, plan_raw, plan_sha, profile_raw, calendar_raw, plan):
    """Offline terminal evidence screen; no new acquisition or gate acceptance."""
    from scripts import agent_native_mtf_ledger as ledger

    root = runtime.directory(root)
    with runtime.locked(root):
        cutoff = runtime.clock_high_water(root, plan_sha, plan["declared_at_utc"])
        entries, total = runtime.recover(root, plan, plan_sha, cutoff)
        report = campaign.reconcile(plan_raw, plan_sha, profile_raw, calendar_raw,
                                    entries, cutoff)
        if not report["all_slots_elapsed"]:
            raise ValueError("retained campaign has not reached terminal cutoff")
        counts = {name: {"unique_origins": 0, "conflicted_origins": 0,
                         "witnesses": 0, "fresh_witnesses": 0,
                         "rejected_sweeps": 0, "stale_or_unknown_sweeps": 0}
                  for name in tf.FRAMES}
        ledger_sha = None
        if entries:
            result = ledger.consolidate([(raw, sha) for _, raw, sha in entries],
                                        plan["profile_sha256"], plan["calendar_sha256"], cutoff)
            ledger_sha = result["report_sha256"]
            for name in tf.FRAMES:
                counts[name].update(result["frame_counts"][name])
                counts[name]["rejected_sweeps"] = sum(
                    name in a["rejected"] for a in result["artifacts"])
                counts[name]["stale_or_unknown_sweeps"] = sum(
                    name in a["stale_or_unknown_frames"] for a in result["artifacts"])
            for row in result["origins"]:
                counts[row["timeframe"]]["fresh_witnesses"] += sum(
                    w["fresh"] is True for v in row["variants"] for w in v["witnesses"])
        complete = report["counts"]["COMPLETE_ARTIFACT"] == report["slot_count"]
        conflict = any(v["conflicted_origins"] for v in counts.values())
        status = ("TERMINAL_REVIEW_REQUIRED" if not complete or conflict
                  else "TERMINAL_STRUCTURAL_SCREEN_COMPLETE")
        audit = {
            "schema": 1, "model": "GTX_NATIVE_MTF_TERMINAL_AUDIT_V1",
            "status": status, "plan_sha256": plan_sha,
            "profile_sha256": plan["profile_sha256"],
            "calendar_sha256": plan["calendar_sha256"],
            "as_of_utc": cutoff, "retained_bytes": total,
            "reconciliation": report, "ledger_report_sha256": ledger_sha,
            "frame_counts": counts,
            "all_slots_complete_artifacts": complete,
            "conflict_detected": conflict,
            "operator_process_exit_verified": False,
            "source_authentication_verified": False,
            "historical_artifact_availability_verified": False,
            "market_completeness_verified": False,
            "windows_resource_validation_verified": False,
            "independent_acceptance_verified": False,
            "training_authorized": False, "acquisition_authorized": False,
            "new_order_authorized": False,
        }
        audit["audit_sha256"] = tf.digest(tf.encoded(audit))
        return audit


def lease_directory():
    raw = os.environ.get("LOCALAPPDATA")
    if not raw or not Path(raw).is_absolute() or not Path(raw).is_dir():
        raise ValueError("Windows LOCALAPPDATA unavailable")
    root = Path(raw)/"GoldenTradeX"
    root.mkdir(exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("invalid cooperative lease directory")
    return root


@contextmanager
def operator_lease(root, plan_sha):
    """One cooperating operator CLI campaign per Windows user.

    Retain the marker on every abnormal exit, including Ctrl+C. It is not
    a system-wide mutex or protection against the legacy collector.
    """
    path = root/"native-mtf-campaign.lock"
    with path.open("x", encoding="ascii") as stream:
        stream.write(plan_sha+"\n")
        stream.flush()
        os.fsync(stream.fileno())
    try:
        yield
    except BaseException:
        # Do not clear potentially ambiguous process ownership automatically.
        raise
    else:
        path.unlink()


def is_windows():
    return sys.platform == "win32"


def execute(args, *, clock=time.time, prompt=getpass.getpass, emit=print):
    plan_raw, pr, cr, p, profile = inputs(args)
    if args.command == "preflight":
        return preflight(p, profile)
    if args.command == "init":
        runtime.initialize(args.runtime, plan_raw, args.plan_sha256, pr, cr, now=int(clock()))
        return dict(preflight(p, profile), status="RUNTIME_INITIALIZED")
    if args.command == "status":
        return status(args.runtime, plan_raw, args.plan_sha256, pr, cr, p)
    if args.command == "audit":
        return audit_terminal(args.runtime, plan_raw, args.plan_sha256, pr, cr, p)
    if args.command != "run":
        raise ValueError("unknown operator action")
    if not is_windows() or not args.confirm_dedicated_demo:
        raise ValueError("run requires Windows and explicit dedicated DEMO confirmation")
    # Verify existing state before prompting or launching a native connector.
    status(args.runtime, plan_raw, args.plan_sha256, pr, cr, p)
    terminal = worker.terminal_path(args.terminal)
    server = profile["source"]["server"]
    login_text = prompt("DEMO account login (identity only, not password): ")
    if not login_text.isascii() or not login_text.isdigit() or len(login_text) > 19:
        raise ValueError("invalid DEMO login")
    login = tf.integer(int(login_text), 1, 2**63-1)
    if capture.account_binding(server, login) != profile["source"]["account_binding_sha256"]:
        raise ValueError("DEMO login does not match profile pin")
    tf.identity(args.clock_reference, 64)

    def progress(outcome):
        r = outcome["reconciliation"]
        emit(tf.encoded({"status": outcome["status"], "as_of_utc": r["as_of_utc"],
                         "slot_count": r["slot_count"], "counts": r["counts"],
                         "new_order_authorized": False}).decode("utf-8"))

    with operator_lease(lease_directory(), args.plan_sha256):
        return runtime.run_foreground(
            args.runtime, plan_raw, args.plan_sha256, pr, cr, None,
            expected_server=server, expected_login=login,
            clock_reference=args.clock_reference, clock=clock,
            collector=partial(worker.collect, terminal=terminal), on_progress=progress)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--plan-sha256", required=True)
    p.add_argument("--profile", type=Path, required=True)
    p.add_argument("--calendar", type=Path, required=True)
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("preflight")
    for name in ("init", "status", "audit", "run"):
        sub = commands.add_parser(name)
        sub.add_argument("--runtime", type=Path, required=True)
        if name == "run":
            sub.add_argument("--terminal", type=Path, required=True)
            sub.add_argument("--clock-reference", required=True)
            sub.add_argument("--confirm-dedicated-demo", action="store_true")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = execute(args)
    except KeyboardInterrupt:
        print("GTX stopped; inspect retained runtime and operator lease before resuming.", file=sys.stderr)
        return 130
    except (ValueError, OSError, TypeError, OverflowError, RecursionError):
        # Redact account/path/worker error details; retain artifacts for inspection.
        print("GTX rejected operation; inspect retained inputs and runtime. No automatic retry.", file=sys.stderr)
        return 2
    print(tf.encoded(result).decode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

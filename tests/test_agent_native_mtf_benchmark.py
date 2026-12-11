"""Bounded synthetic benchmark of real native recovery/reconciliation paths.

Run explicitly as a module; normal pytest only runs the small regressions.
No real terminal, user inputs, market data, broker credentials or live runtime.
"""
import argparse
import json
import platform
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tracemalloc
from unittest.mock import patch

import pytest

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_capture as capture
from scripts import agent_native_mtf_runtime as runtime
from scripts import agent_timeframe_registry as tf
from tests.test_agent_native_mtf_capture import setup as terminal_setup

SCALES = (1, 30, 60, 150, 300)
MODES = ("raw", "compact")
ROOT = Path(__file__).resolve().parents[1]
TIMEOUT_SECONDS = 180


def fixture(root, slots):
    """Generate real-format triplets with the existing fake MT5 adapter."""
    tf.integer(slots, 1, campaign.MAX_SLOTS)
    mt5, pr, psha, cr = terminal_setup()
    start = mt5.now//60*60+10
    plan = {"schema": 1, "model": campaign.MODEL, "profile_sha256": psha,
            "calendar_sha256": tf.digest(cr), "server_offset_seconds": 0,
            "declared_at_utc": start-2, "start_utc": start, "slot_count": slots,
            "cadence_seconds": campaign.CADENCE}
    raw = tf.encoded(plan)
    sha = tf.digest(raw)
    runtime.initialize(root, raw, sha, pr, cr, now=start-1)
    for index in range(1, slots+1):
        mt5.now = start+(index-1)*campaign.CADENCE
        attempt, artifact, receipt = runtime.paths(root, index)
        runtime.put(attempt, {"schema": 1, "plan_sha256": sha, "slot": index,
                              "attempted_at_utc": mt5.now})
        result = capture.capture_to_file(
            artifact, mt5, pr, psha, cr, expected_server="synthetic",
            expected_login=123, server_offset_seconds=0, clock_reference="BTCUSD",
            clock=lambda: mt5.now, sleep=lambda _: None)
        runtime.put(receipt, {"schema": 1, "plan_sha256": sha, "slot": index,
                              "artifact_sha256": result["artifact_sha256"],
                              "artifact_bytes": result["artifact_bytes"]})
    cutoff = start+slots*campaign.CADENCE
    runtime.advance_clock(root, sha, cutoff)
    return raw, sha, pr, cr, cutoff


def measure(root, inputs, mode):
    """One terminal snapshot, not a full campaign or worker startup benchmark."""
    if mode not in MODES:
        raise ValueError("unsupported benchmark mode")
    raw, sha, pr, cr, cutoff = inputs
    calls = 0
    verify = runtime.evidence.verify

    def counted(*args, **kwargs):
        nonlocal calls
        calls += 1
        return verify(*args, **kwargs)

    def run():
        plan = campaign.parse_plan(raw, sha, pr, cr)
        with runtime.locked(root):
            if mode == "raw":
                entries, total = runtime.recover(root, plan, sha, cutoff)
                report = campaign.reconcile(raw, sha, pr, cr, entries, cutoff)
            else:
                entries, total = runtime._recover(root, plan, sha, cutoff, compact=True)
                report = campaign._report_from_verified_slots(plan, sha, dict(entries), cutoff)
        return report, total

    # Measure timings without allocation tracing, then measure allocations separately.
    with patch.object(runtime.evidence, "verify", counted):
        wall = time.perf_counter_ns()
        cpu = time.process_time_ns()
        report, total = run()
        cpu = time.process_time_ns()-cpu
        wall = time.perf_counter_ns()-wall
    if tracemalloc.is_tracing():
        raise RuntimeError("benchmark requires isolated allocation tracing")
    tracemalloc.start()
    try:
        repeated, repeated_total = run()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if repeated != report or repeated_total != total:
        raise ValueError("benchmark repeat disagreed")
    return {"mode": mode, "slots": report["slot_count"], "artifact_bytes": total,
            "verify_calls": calls, "wall_ns": wall, "cpu_ns": cpu,
            "python_peak_traced_bytes": peak, "report_sha256": report["report_sha256"],
            "counts": report["counts"], "process_peak_rss_bytes": None}


def child(slots, mode):
    if slots not in SCALES or mode not in MODES:
        raise ValueError("invalid benchmark case")
    with tempfile.TemporaryDirectory(prefix="gtx-synthetic-benchmark-") as folder:
        root = Path(folder)/"runtime"
        inputs = fixture(root, slots)
        return measure(root, inputs, mode)


def compare(raw, compact, slots):
    if (raw["mode"] != "raw" or compact["mode"] != "compact"
            or raw["slots"] != slots or compact["slots"] != slots
            or raw["verify_calls"] != 2*slots or compact["verify_calls"] != slots
            or raw["report_sha256"] != compact["report_sha256"]
            or raw["artifact_bytes"] != compact["artifact_bytes"]
            or raw["counts"] != compact["counts"]
            or raw["counts"]["COMPLETE_ARTIFACT"] != slots):
        raise ValueError("native benchmark parity or coverage failed")
    return {"slots": slots, "raw": raw, "compact": compact, "report_parity": True}


def benchmark(scales):
    cases = []
    for slots in scales:
        results = []
        for mode in MODES:
            output = subprocess.run(
                [sys.executable, "-m", "tests.test_agent_native_mtf_benchmark",
                 "--slots", str(slots), "--child", mode],
                cwd=ROOT, capture_output=True, text=True, check=True,
                timeout=TIMEOUT_SECONDS, shell=False)
            results.append(json.loads(output.stdout))
        cases.append(compare(*results, slots))
    return {"schema": 1, "model": "GTX_NATIVE_SYNTHETIC_SNAPSHOT_BENCHMARK_V1",
            "platform": platform.system(), "python": platform.python_version(),
            "cases": cases, "synthetic_only": True, "rss_measured": False,
            "live_mt5_measured": False, "operational_acceptance_verified": False,
            "training_authorized": False, "acquisition_authorized": False,
            "new_order_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slots", type=int, choices=SCALES)
    parser.add_argument("--child", choices=MODES, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.child:
        if args.slots is None:
            parser.error("child requires a scale")
        report = child(args.slots, args.child)
    else:
        report = benchmark((args.slots,) if args.slots else SCALES)
    print(json.dumps(report, indent=2, allow_nan=False))


def test_native_benchmark_snapshot_parity(tmp_path):
    root = tmp_path/"runtime"
    inputs = fixture(root, 3)
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    raw, compact = (measure(root, inputs, mode) for mode in MODES)
    result = compare(raw, compact, 3)
    assert result["report_parity"]
    assert raw["verify_calls"] == 6 and compact["verify_calls"] == 3
    assert raw["wall_ns"] >= 0 and compact["cpu_ns"] >= 0
    assert raw["python_peak_traced_bytes"] > 0
    assert compact["process_peak_rss_bytes"] is None
    assert before == {p.name: p.read_bytes() for p in root.iterdir()}


@pytest.mark.parametrize("defect", ["tamper", "missing_receipt", "unexpected_file", "clock", "budget"])
def test_native_benchmark_both_paths_fail_closed(tmp_path, monkeypatch, defect):
    root = tmp_path/"runtime"
    inputs = fixture(root, 2)
    _, artifact, receipt = runtime.paths(root, 1)
    if defect == "tamper":
        raw = artifact.read_bytes()
        artifact.write_bytes(b" "+raw[1:])
    elif defect == "missing_receipt":
        receipt.unlink()
    elif defect == "unexpected_file":
        (root/"unexpected.json").write_text("{}", encoding="utf-8")
    elif defect == "clock":
        runtime.advance_clock(root, inputs[1], inputs[-1]+1)
    else:
        monkeypatch.setattr(campaign, "MAX_INPUT_BYTES", artifact.stat().st_size-1)
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    for mode in MODES:
        with pytest.raises(ValueError):
            measure(root, inputs, mode)
        assert before == {p.name: p.read_bytes() for p in root.iterdir()}


if __name__ == "__main__":
    main()

"""Opt-in synthetic foreground allocation benchmark; no MT5 or RSS claims."""
import argparse
import json
from pathlib import Path
import tempfile
import tracemalloc
from unittest.mock import patch

import pytest

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_runtime as runtime
from scripts import agent_timeframe_registry as tf
from tests.test_agent_native_mtf_capture import setup as terminal_setup
from tests.test_agent_native_mtf_foreground_benchmark import SCALES


def sample_indices(slots):
    """Bound retained samples; include initial, quartiles, last and elapsed."""
    tf.integer(slots, 1, campaign.MAX_SLOTS)
    return {0, slots+1, *((slots*k+3)//4 for k in range(1, 5))}


def trace_loop(run):
    """Own tracing only during the supplied loop; never stop a caller's tracer."""
    if tracemalloc.is_tracing():
        raise RuntimeError("foreground memory benchmark requires isolated tracing")
    tracemalloc.start()
    try:
        outcome = run()
        current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return outcome, current, peak


def measure_memory(root, slots):
    if tracemalloc.is_tracing():
        raise RuntimeError("foreground memory benchmark requires isolated tracing")
    indices = sample_indices(slots)
    mt5, pr, psha, cr = terminal_setup()
    start = mt5.now//60*60+10
    plan = {"schema": 1, "model": campaign.MODEL, "profile_sha256": psha,
            "calendar_sha256": tf.digest(cr), "server_offset_seconds": 0,
            "declared_at_utc": start-2, "start_utc": start,
            "slot_count": slots, "cadence_seconds": campaign.CADENCE}
    raw = tf.encoded(plan)
    sha = tf.digest(raw)
    mt5.now = start-1
    runtime.initialize(root, raw, sha, pr, cr, now=mt5.now)
    statuses, samples = [], []
    calls = verified_bytes = 0
    verify = runtime.evidence.verify

    def counted(*args, **kwargs):
        nonlocal calls, verified_bytes
        calls += 1
        verified_bytes += len(args[0] if args else kwargs["raw"])
        return verify(*args, **kwargs)

    def progress(outcome):
        index = len(statuses)
        status = outcome["status"]
        statuses.append(status)
        if index in indices:
            current, peak = tracemalloc.get_traced_memory()
            samples.append({"step_index": index, "status": status,
                            "current_traced_bytes": current, "peak_traced_bytes": peak})

    def sleeper(seconds):
        mt5.now += seconds

    def run():
        with patch.object(runtime.evidence, "verify", counted):
            return runtime.run_foreground(
                root, raw, sha, pr, cr, mt5, expected_server="synthetic",
                expected_login=123, clock_reference="BTCUSD", clock=lambda: mt5.now,
                sleep=sleeper, on_progress=progress)

    # Trace the loop only, not initialization or the independent final replay.
    outcome, current, peak = trace_loop(run)
    with runtime.locked(root):
        entries, total = runtime.recover(root, plan, sha, mt5.now)
        replay = campaign.reconcile(raw, sha, pr, cr, entries, mt5.now)
    expected_calls = slots*(slots+3)//2
    expected_bytes = sum(len(entry[1])*(slots-entry[0]+2) for entry in entries)
    if (statuses != ["WAITING"]+["SLOT_RETAINED"]*slots+["CAMPAIGN_ELAPSED"]
            or outcome["status"] != "CAMPAIGN_ELAPSED"
            or calls != expected_calls or verified_bytes != expected_bytes
            or len(mt5.calls) != 7*slots or len(entries) != slots
            or replay["counts"]["COMPLETE_ARTIFACT"] != slots
            or tf.encoded(replay) != tf.encoded(outcome["reconciliation"])):
        raise ValueError("memory benchmark coverage or replay parity failed")
    if ([row["step_index"] for row in samples] != sorted(indices)
            or not 0 <= current <= peak
            or any(not 0 <= row["current_traced_bytes"] <= row["peak_traced_bytes"] <= peak
                   for row in samples)
            or any(a["peak_traced_bytes"] > b["peak_traced_bytes"]
                   for a, b in zip(samples, samples[1:]))):
        raise ValueError("memory sample coverage or peak mismatch")
    return {"schema": 1, "model": "GTX_NATIVE_SYNTHETIC_FOREGROUND_MEMORY_V1",
            "slots": slots, "artifact_bytes": total, "verify_calls": calls,
            "expected_verify_calls": expected_calls,
            "verified_artifact_input_bytes": verified_bytes,
            "expected_verified_artifact_input_bytes": expected_bytes,
            "native_frame_reads": len(mt5.calls), "counts": replay["counts"],
            "report_sha256": replay["report_sha256"], "report_parity": True,
            "python_current_traced_bytes": current, "python_peak_traced_bytes": peak,
            "samples": samples, "trace_includes_synthetic_harness": True,
            "timing_measured": False, "rss_measured": False, "real_mt5_measured": False,
            "synthetic_only": True, "operational_acceptance_verified": False,
            "acquisition_authorized": False, "training_authorized": False,
            "new_order_authorized": False}


@pytest.mark.parametrize("slots", [1, 3])
def test_foreground_memory_small(tmp_path, slots):
    result = measure_memory(tmp_path/"runtime", slots)
    assert result["report_parity"] is True
    assert result["verify_calls"] == slots*(slots+3)//2
    assert result["native_frame_reads"] == 7*slots
    assert result["counts"]["COMPLETE_ARTIFACT"] == slots
    assert result["python_peak_traced_bytes"] > 0
    assert result["verified_artifact_input_bytes"] == result["expected_verified_artifact_input_bytes"]
    assert [row["step_index"] for row in result["samples"]] == sorted(sample_indices(slots))
    assert not tracemalloc.is_tracing()
    assert not any(result[k] for k in ("timing_measured", "rss_measured", "real_mt5_measured",
                                       "operational_acceptance_verified", "acquisition_authorized",
                                       "training_authorized", "new_order_authorized"))


def test_trace_preserves_external_tracer(tmp_path):
    tracemalloc.start()
    try:
        with pytest.raises(RuntimeError, match="isolated tracing"):
            trace_loop(lambda: None)
        with pytest.raises(RuntimeError, match="isolated tracing"):
            measure_memory(tmp_path/"runtime", 1)
        assert not (tmp_path/"runtime").exists()
        assert tracemalloc.is_tracing()
    finally:
        tracemalloc.stop()


def test_trace_stops_on_failure():
    def fail():
        raise ValueError("synthetic failure")

    with pytest.raises(ValueError, match="synthetic failure"):
        trace_loop(fail)
    assert not tracemalloc.is_tracing()


def compare_memory(base, head):
    """Compare same-runner traced passes, never infer RSS or enforce savings."""
    parity = ("schema", "model", "slots", "artifact_bytes", "verify_calls",
              "expected_verify_calls", "verified_artifact_input_bytes",
              "expected_verified_artifact_input_bytes", "native_frame_reads",
              "counts", "report_sha256")
    for report in (base, head):
        if (type(report["schema"]) is not int or report["schema"] != 1
                or report["model"] != "GTX_NATIVE_SYNTHETIC_FOREGROUND_MEMORY_V1"
                or any(report[k] is not True for k in (
                    "report_parity", "synthetic_only", "trace_includes_synthetic_harness"))
                or any(report[k] is not False for k in (
                    "timing_measured", "rss_measured", "real_mt5_measured",
                    "operational_acceptance_verified", "acquisition_authorized",
                    "training_authorized", "new_order_authorized"))):
            raise ValueError("invalid memory scope")
        n = report["slots"]
        if (type(n) is not int or n not in SCALES
                or report["verify_calls"] != n*(n+3)//2
                or report["verify_calls"] != report["expected_verify_calls"]
                or report["native_frame_reads"] != 7*n
                or report["verified_artifact_input_bytes"] != report["expected_verified_artifact_input_bytes"]
                or report["counts"] != {"COMPLETE_ARTIFACT": n, "PARTIAL_ARTIFACT": 0,
                                        "MISSING_EVIDENCE": 0, "OPEN_WINDOW": 0, "NOT_DUE": 0}):
            raise ValueError("memory coverage mismatch")
        current, peak = (report[k] for k in (
            "python_current_traced_bytes", "python_peak_traced_bytes"))
        if type(current) is not int or type(peak) is not int or not 0 <= current <= peak or not peak:
            raise ValueError("invalid traced memory totals")
        samples = report["samples"]
        if [row["step_index"] for row in samples] != sorted(sample_indices(n)):
            raise ValueError("invalid sample coverage")
        previous_peak = 0
        for row in samples:
            i = row["step_index"]
            status = ("WAITING" if i == 0 else
                      "CAMPAIGN_ELAPSED" if i == n+1 else "SLOT_RETAINED")
            c, p = row["current_traced_bytes"], row["peak_traced_bytes"]
            if (row["status"] != status or type(c) is not int or type(p) is not int
                    or not 0 <= c <= p <= peak or p < previous_peak):
                raise ValueError("invalid memory sample")
            previous_peak = p
    for key in parity:
        if base[key] != head[key]:
            raise ValueError("paired memory parity mismatch: " + key)
    return {"schema": 1, "slots": head["slots"], "report_sha256": head["report_sha256"],
            "paired_memory_parity": True,
            "base_peak_traced_bytes": base["python_peak_traced_bytes"],
            "head_peak_traced_bytes": head["python_peak_traced_bytes"],
            "peak_delta_bytes": head["python_peak_traced_bytes"]-base["python_peak_traced_bytes"],
            "base_current_traced_bytes": base["python_current_traced_bytes"],
            "head_current_traced_bytes": head["python_current_traced_bytes"],
            "current_delta_bytes": head["python_current_traced_bytes"]-base["python_current_traced_bytes"],
            "same_runner_sequential_single_pair": True,
            "rss_measured": False, "operational_performance_verified": False}


def test_memory_pair_rejects_invalid_evidence(tmp_path):
    from copy import deepcopy

    base = measure_memory(tmp_path/"runtime", 1)
    assert compare_memory(base, base)["peak_delta_bytes"] == 0
    for key, value in (
        ("report_sha256", "0"*64), ("rss_measured", True), ("verify_calls", 0),
        ("python_peak_traced_bytes", -1), ("trace_includes_synthetic_harness", False),
        ("samples", []), ("artifact_bytes", base["artifact_bytes"]+1),
    ):
        changed = deepcopy(base)
        changed[key] = value
        with pytest.raises(ValueError):
            compare_memory(base, changed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slots", required=True, type=int, choices=SCALES)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="gtx-foreground-memory-") as folder:
        report = measure_memory(Path(folder)/"runtime", args.slots)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

"""Opt-in synthetic end-to-end foreground benchmark; no terminal or credentials."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

import pytest

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_runtime as runtime
from scripts import agent_timeframe_registry as tf
from tests.test_agent_native_mtf_capture import setup as terminal_setup

SCALES = (1, 30, 60, 150, 300)


def measure(root, slots):
    tf.integer(slots, 1, campaign.MAX_SLOTS)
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
    statuses = []
    verified_bytes = 0
    phases = {}

    def instrument(stack, module, attribute, name):
        original = getattr(module, attribute)
        stats = {"calls": 0, "wall_ns": 0, "cpu_ns": 0,
                 "max_wall_ns": 0, "max_cpu_ns": 0}
        phases[name] = stats

        def timed(*args, **kwargs):
            nonlocal verified_bytes
            if name == "evidence_verify":
                verified_bytes += len(args[0] if args else kwargs["raw"])
            start_wall = time.perf_counter_ns()
            start_cpu = time.process_time_ns()
            result = original(*args, **kwargs)
            cpu = time.process_time_ns()-start_cpu
            wall = time.perf_counter_ns()-start_wall
            stats["calls"] += 1
            stats["wall_ns"] += wall
            stats["cpu_ns"] += cpu
            stats["max_wall_ns"] = max(stats["max_wall_ns"], wall)
            stats["max_cpu_ns"] = max(stats["max_cpu_ns"], cpu)
            return result

        stack.enter_context(patch.object(module, attribute, timed))

    def sleeper(seconds):
        mt5.now += seconds

    # These are inclusive nested timings, not additive partitions.
    with ExitStack() as stack:
        for module, attribute, name in (
            (runtime, "step", "foreground_step"),
            (runtime, "_recover", "recover"),
            (runtime, "read", "runtime_read"),
            (runtime.evidence, "verify", "evidence_verify"),
            (campaign, "_report_from_verified_slots", "reconcile"),
            (runtime.capture, "capture_to_file", "capture"),
            (runtime.publication, "publish_bytes", "publication"),
        ):
            instrument(stack, module, attribute, name)
        wall = time.perf_counter_ns()
        cpu = time.process_time_ns()
        outcome = runtime.run_foreground(
            root, raw, sha, pr, cr, mt5,
            expected_server="synthetic", expected_login=123,
            clock_reference="BTCUSD", clock=lambda: mt5.now,
            sleep=sleeper, on_progress=lambda x: statuses.append(x["status"]))
        cpu = time.process_time_ns()-cpu
        wall = time.perf_counter_ns()-wall

    # Independent full original-byte replay, excluded from timed measurement.
    with runtime.locked(root):
        entries, total = runtime.recover(root, plan, sha, mt5.now)
        replay = campaign.reconcile(raw, sha, pr, cr, entries, mt5.now)
    expected_calls = slots*(slots+3)//2
    verify_calls = phases["evidence_verify"]["calls"]
    expected_bytes = sum(
        len(entry[1])*(slots-entry[0]+2) for entry in entries
    )
    expected_phase_calls = {
        "foreground_step": slots+2, "recover": slots+2,
        "evidence_verify": expected_calls, "reconcile": slots+2,
        "capture": slots,
    }
    if (verified_bytes != expected_bytes
            or any(phases[name]["calls"] != count
                   for name, count in expected_phase_calls.items())
            or any(not 0 <= row["max_wall_ns"] <= row["wall_ns"] <= wall
                   or not 0 <= row["max_cpu_ns"] <= row["cpu_ns"] <= cpu
                   or row["calls"] <= 0 for row in phases.values())):
        raise ValueError("foreground instrumentation coverage or timing mismatch")
    if (statuses != ["WAITING"]+["SLOT_RETAINED"]*slots+["CAMPAIGN_ELAPSED"]
            or outcome["status"] != "CAMPAIGN_ELAPSED"
            or verify_calls != expected_calls
            or len(mt5.calls) != 7*slots
            or len(entries) != slots
            or replay["counts"]["COMPLETE_ARTIFACT"] != slots
            or tf.encoded(replay) != tf.encoded(outcome["reconciliation"])):
        raise ValueError("foreground coverage, verification count or replay parity failed")
    return {"schema": 1, "model": "GTX_NATIVE_SYNTHETIC_FOREGROUND_BENCHMARK_V1",
            "slots": slots, "wall_ns": wall, "cpu_ns": cpu,
            "artifact_bytes": total, "verify_calls": verify_calls,
            "expected_verify_calls": expected_calls,
            "instrumentation_schema": 1,
            "phase_timing_mode": "INCLUSIVE_NESTED_NOT_ADDITIVE",
            "instrumentation_overhead_included": True,
            "verified_artifact_input_bytes": verified_bytes,
            "expected_verified_artifact_input_bytes": expected_bytes,
            "phase_metrics": phases,
            "synthetic_slot_wall_budget_ns": campaign.CADENCE*10**9,
            "max_step_within_synthetic_slot_wall_budget": (
                phases["foreground_step"]["max_wall_ns"] <= campaign.CADENCE*10**9),
            "operational_wall_budget_verified": False,
            "native_frame_reads": len(mt5.calls),
            "simulated_elapsed_seconds": slots*campaign.CADENCE+1,
            "report_sha256": replay["report_sha256"], "counts": replay["counts"],
            "report_parity": True, "synthetic_only": True,
            "real_mt5_measured": False, "rss_measured": False,
            "operational_acceptance_verified": False,
            "acquisition_authorized": False, "training_authorized": False,
            "new_order_authorized": False}


@pytest.mark.parametrize("slots", [1, 3])
def test_foreground_benchmark_small(tmp_path, slots):
    result = measure(tmp_path/"runtime", slots)
    assert result["report_parity"] is True
    assert result["verify_calls"] == slots*(slots+3)//2
    assert result["native_frame_reads"] == 7*slots
    assert result["counts"]["COMPLETE_ARTIFACT"] == slots
    assert result["new_order_authorized"] is False
    assert result["phase_timing_mode"] == "INCLUSIVE_NESTED_NOT_ADDITIVE"
    assert result["instrumentation_overhead_included"] is True
    assert result["verified_artifact_input_bytes"] == (
        result["expected_verified_artifact_input_bytes"])
    phases = result["phase_metrics"]
    assert phases["foreground_step"]["calls"] == slots+2
    assert phases["recover"]["calls"] == slots+2
    assert phases["reconcile"]["calls"] == slots+2
    assert phases["capture"]["calls"] == slots
    assert phases["evidence_verify"]["calls"] == result["verify_calls"]
    assert result["synthetic_slot_wall_budget_ns"] == 60*10**9
    assert result["max_step_within_synthetic_slot_wall_budget"] == (
        phases["foreground_step"]["max_wall_ns"] <= 60*10**9)
    assert result["operational_wall_budget_verified"] is False
    assert result["rss_measured"] is False
    assert not any(result[key] for key in (
        "real_mt5_measured", "operational_acceptance_verified",
        "acquisition_authorized", "training_authorized"))
    for phase in phases.values():
        assert 0 <= phase["max_wall_ns"] <= phase["wall_ns"] <= result["wall_ns"]
        assert 0 <= phase["max_cpu_ns"] <= phase["cpu_ns"] <= result["cpu_ns"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slots", type=int, choices=SCALES, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="gtx-foreground-benchmark-") as folder:
        report = measure(Path(folder)/"runtime", args.slots)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

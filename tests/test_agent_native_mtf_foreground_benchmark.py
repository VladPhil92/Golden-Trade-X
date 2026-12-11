"""Opt-in synthetic end-to-end foreground benchmark; no terminal or credentials."""
import argparse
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
    verify_calls = 0
    original = runtime.evidence.verify

    def counted(*args, **kwargs):
        nonlocal verify_calls
        verify_calls += 1
        return original(*args, **kwargs)

    def sleeper(seconds):
        mt5.now += seconds

    with patch.object(runtime.evidence, "verify", counted):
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slots", type=int, choices=SCALES, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="gtx-foreground-benchmark-") as folder:
        report = measure(Path(folder)/"runtime", args.slots)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

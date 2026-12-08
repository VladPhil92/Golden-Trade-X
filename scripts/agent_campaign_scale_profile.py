"""Linux resource profiling of the opt-in synthetic signed campaign test.

Scratch usage is sampled, not an exact peak. RSS is not aggregate process-tree RSS.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time


def scratch_sample(root):
    """Count regular file bytes without following links; tolerate deletion races."""
    logical = allocated = files = vanished = errors = 0
    seen = set()

    def walk_error(exc):
        nonlocal vanished, errors
        if isinstance(exc, FileNotFoundError):
            vanished += 1
        else:
            errors += 1

    for directory, _, names in os.walk(root, followlinks=False, onerror=walk_error):
        for name in names:
            try:
                entry = (Path(directory)/name).stat(follow_symlinks=False)
            except OSError as exc:
                walk_error(exc)
                continue
            if not stat.S_ISREG(entry.st_mode):
                continue
            files += 1
            logical += entry.st_size
            identity = (entry.st_dev, entry.st_ino)
            if identity not in seen:
                seen.add(identity)
                allocated += entry.st_blocks*512
    return {"logical_bytes": logical, "allocated_regular_file_bytes": allocated,
            "regular_file_paths": files, "vanished_paths": vanished, "sampling_errors": errors}


def profile(command, root, env, interval=1.0):
    """Run one child in an isolated scratch tree and retain its exit status."""
    if sys.platform != "linux":
        raise ValueError("Linux resource accounting required")
    if not 0 < interval <= 60:
        raise ValueError("invalid sampling interval")
    import resource

    peak_logical = peak_allocated = peak_files = samples = vanished = errors = 0

    def sample():
        nonlocal peak_logical, peak_allocated, peak_files, samples, vanished, errors
        row = scratch_sample(root)
        samples += 1
        peak_logical = max(peak_logical, row["logical_bytes"])
        peak_allocated = max(peak_allocated, row["allocated_regular_file_bytes"])
        peak_files = max(peak_files, row["regular_file_paths"])
        vanished += row["vanished_paths"]
        errors += row["sampling_errors"]

    sample()
    start = time.monotonic()
    child = subprocess.Popen(command, env=env)
    try:
        while True:
            try:
                code = child.wait(timeout=interval)
            except subprocess.TimeoutExpired:
                sample()
                continue
            sample()
            break
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {"child_exit_code": code, "elapsed_seconds": time.monotonic()-start,
            "child_peak_rss_kib": usage.ru_maxrss,
            "sampled_peak_scratch_logical_bytes": peak_logical,
            "sampled_peak_scratch_allocated_regular_file_bytes": peak_allocated,
            "sampled_peak_regular_file_paths": peak_files,
            "scratch_samples": samples, "sampling_interval_seconds": interval,
            "vanished_paths": vanished, "sampling_errors": errors,
            "scratch_observation_has_no_reported_io_errors": errors == 0,
            "scratch_peak_exact": False, "rss_is_aggregate_process_tree": False}


def main():
    scale = os.environ.get("GTX_SIGNED_CAMPAIGN_SCALE")
    if scale not in ("4", "100"):
        raise SystemExit("explicit synthetic scale 4 or 100 required")
    with tempfile.TemporaryDirectory(prefix="gtx-scale-profile-",
                                     dir=os.environ.get("RUNNER_TEMP")) as folder:
        root = Path(folder).resolve()
        scratch = root/"scratch"
        scratch.mkdir()
        env = dict(os.environ, TMPDIR=str(scratch), TEMP=str(scratch), TMP=str(scratch))
        command = [sys.executable, "-m", "pytest", "tests/test_agent_integrated_campaign_scale.py",
                   "-v", "-s", "--tb=short", "--basetemp", str(root/"pytest")]
        result = profile(command, root, env)
        result.update(schema=1, model="GTX_SYNTHETIC_CAMPAIGN_RESOURCE_PROFILE_V1",
                      synthetic_origins=int(scale), synthetic_only=True,
                      checkout_sha=os.environ.get("GITHUB_SHA"),
                      github_run_id=os.environ.get("GITHUB_RUN_ID"),
                      github_run_attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
                      new_order_authorized=False)
        print("GTX_SCALE_RESOURCE_PROFILE "+json.dumps(result, sort_keys=True), flush=True)
    code = result["child_exit_code"]
    if code:
        raise SystemExit(code if code > 0 else 128-code)
    if result["sampling_errors"]:
        raise SystemExit("scratch resource observation reported I/O errors")


if __name__ == "__main__":
    main()

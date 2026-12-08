"""Linux resource profiling of the opt-in synthetic signed campaign test.

Scratch usage is sampled, not an exact peak. RSS is not aggregate process-tree RSS.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time

from scripts import agent_report_publication as publication

MAX_JUNIT_BYTES = 1024**2
MAX_PROFILE_BYTES = 32768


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


def retain_evidence(destination, result, junit_path):
    """Retain only bounded synthetic test evidence; no fixtures or journals."""
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("scale evidence directory already exists")
    destination.mkdir()
    junit_path = Path(junit_path)
    raw = None
    issue = None
    if junit_path.is_symlink() or not junit_path.is_file():
        issue = "JUNIT_MISSING_OR_NOT_ORDINARY"
    else:
        with junit_path.open("rb") as stream:
            raw = stream.read(MAX_JUNIT_BYTES+1)
        if not 0 < len(raw) <= MAX_JUNIT_BYTES:
            issue = "JUNIT_SIZE_OUTSIDE_BUDGET"
            raw = None
    if raw is not None:
        publication.publish_bytes(destination/"pytest.xml", raw, MAX_JUNIT_BYTES)
    record = {"schema": 1, "model": "GTX_SYNTHETIC_SCALE_EVIDENCE_V1",
              "resource_profile": result,
              "junit_sha256": hashlib.sha256(raw).hexdigest() if raw is not None else None,
              "junit_bytes": len(raw) if raw is not None else None,
              "evidence_issue": issue,
              "synthetic_only": True, "acceptance_certified": False,
              "new_order_authorized": False}
    publication.publish_bytes(destination/"resource-profile.json",
                              json.dumps(record, sort_keys=True, allow_nan=False).encode("utf-8"),
                              MAX_PROFILE_BYTES)
    return issue


def main(*, economic=False):
    # An explicit mode selects one fixed test target and a distinct profile
    # identity. Never infer economic mode from the presence of an env var.
    scale_env = "GTX_SIGNED_ECONOMIC_SCALE" if economic else "GTX_SIGNED_CAMPAIGN_SCALE"
    test_path = ("tests/test_agent_signed_campaign_economic_scale.py" if economic
                 else "tests/test_agent_integrated_campaign_scale.py")
    profile_model = ("GTX_SYNTHETIC_ECONOMIC_CAMPAIGN_RESOURCE_PROFILE_V1" if economic
                     else "GTX_SYNTHETIC_CAMPAIGN_RESOURCE_PROFILE_V1")
    scale = os.environ.get(scale_env)
    if scale not in ("4", "100"):
        raise SystemExit("explicit synthetic scale 4 or 100 required")
    with tempfile.TemporaryDirectory(prefix="gtx-scale-profile-",
                                     dir=os.environ.get("RUNNER_TEMP")) as folder:
        root = Path(folder).resolve()
        scratch = root/"scratch"
        scratch.mkdir()
        env = dict(os.environ, TMPDIR=str(scratch), TEMP=str(scratch), TMP=str(scratch))
        command = [sys.executable, "-m", "pytest", test_path,
                   "-v", "-s", "--tb=short", "--basetemp", str(root/"pytest")]
        evidence_dir = os.environ.get("GTX_SCALE_EVIDENCE_DIR")
        junit_path = root/"pytest.xml"
        if evidence_dir:
            # xunit1 supports per-test record_property without xunit2 warnings.
            command += ["-o", "junit_family=xunit1", "--junitxml", str(junit_path)]
        result = profile(command, root, env)
        result.update(schema=1, model=profile_model,
                      synthetic_origins=int(scale), synthetic_only=True,
                      checkout_sha=os.environ.get("GITHUB_SHA"),
                      github_run_id=os.environ.get("GITHUB_RUN_ID"),
                      github_run_attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
                      new_order_authorized=False)
        print("GTX_SCALE_RESOURCE_PROFILE "+json.dumps(result, sort_keys=True), flush=True)
        evidence_issue = retain_evidence(evidence_dir, result, junit_path) if evidence_dir else None
    code = result["child_exit_code"]
    if code:
        raise SystemExit(code if code > 0 else 128-code)
    if result["sampling_errors"]:
        raise SystemExit("scratch resource observation reported I/O errors")
    if evidence_issue:
        raise SystemExit("scale evidence incomplete: "+evidence_issue)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--economic", action="store_true",
                        help="profile the separate synthetic V2 economic scale test")
    main(economic=parser.parse_args().economic)

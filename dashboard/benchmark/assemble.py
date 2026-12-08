"""Assemble local UI-02 resource samples into an operator-recorded benchmark.

No measurement, process launch, broker access, framework selection or approval.
"""
import argparse
import copy
import json
import math
from pathlib import Path

from dashboard.benchmark.evidence import (
    CANDIDATES, EvidenceError, evaluate, read_record,
)

SLOTS = tuple((candidate, mode) for candidate in CANDIDATES for mode in ("idle", "refresh"))


NATIVE_FIELDS = {
    "status", "protocol", "backend", "scope", "candidate", "mode",
    "sample_count", "logical_processors", "samples", "timings", "acceptance_eligible",
}
TIMING_FIELDS = {
    "sample_index", "elapsed_s", "target_s", "jitter_s", "interval_s",
    "read_duration_s", "child_check_s", "memory_read_s", "working_set_mb", "private_commit_mb",
}


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _native_samples(value, candidate, mode, logical_processors):
    """Check full native envelope and slot identity; raw file remains local."""
    if (set(value) != NATIVE_FIELDS or value["status"] != "RESOURCE_RUN_COMPLETE"
            or value["protocol"] != "bounded-jitter-v2"
            or value["backend"] != "win32-ex2-toolhelp"
            or value["scope"] != "gui-process-only"
            or value["candidate"] != candidate or value["mode"] != mode
            or type(value["sample_count"]) is not int or value["sample_count"] != 120
            or type(value["logical_processors"]) is not int
            or value["logical_processors"] != logical_processors
            or value["acceptance_eligible"] is not False):
        raise EvidenceError("Native resource envelope identity or status mismatch")
    samples, timings = value["samples"], value["timings"]
    if not isinstance(samples, list) or not isinstance(timings, list) or len(samples) != 120 or len(timings) != 120:
        raise EvidenceError("Native resource run must contain 120 samples and timings")
    previous = 0
    for i, (sample, timing) in enumerate(zip(samples, timings), 1):
        if (not isinstance(sample, dict) or set(sample) != {"elapsed_s", "cpu_pct", "private_ws_mb"}
                or not all(_finite(v) for v in sample.values())
                or not isinstance(timing, dict) or set(timing) != TIMING_FIELDS
                or not all(_finite(v) for v in timing.values())):
            raise EvidenceError("Invalid native sample or timing fields")
        elapsed = sample["elapsed_s"]
        if (type(timing["sample_index"]) is not int or timing["sample_index"] != i
                or timing["target_s"] != i * 5
                or not math.isclose(timing["elapsed_s"], elapsed, rel_tol=0, abs_tol=1e-6)
                or not math.isclose(timing["jitter_s"], elapsed - i * 5, rel_tol=0, abs_tol=1e-6)
                or not math.isclose(timing["interval_s"], elapsed - previous, rel_tol=0, abs_tol=1e-6)
                or not 0 <= timing["read_duration_s"] <= timing["interval_s"]
                or min(timing["child_check_s"], timing["memory_read_s"]) < 0
                or timing["child_check_s"] + timing["memory_read_s"] > timing["read_duration_s"] + 1e-6
                or not 0 < sample["private_ws_mb"] <= timing["working_set_mb"]
                or timing["private_commit_mb"] <= 0):
            raise EvidenceError("Inconsistent native timing or memory reading")
        previous = elapsed
    return samples


def assemble(metadata, sample_paths):
    """Join four distinct local files to operator-entered metadata and timings."""
    if not isinstance(metadata, dict) or metadata.get("status") != "NOT_MEASURED":
        raise EvidenceError("Use a NOT_MEASURED working record with metadata and timings")
    if set(sample_paths) != set(SLOTS):
        raise EvidenceError("Exactly four named candidate/mode inputs required")
    paths = {slot: Path(value).resolve(strict=True) for slot, value in sample_paths.items()}
    for index, path in enumerate(paths.values()):
        if not path.is_file() or any(path.samefile(other) for other in list(paths.values())[:index]):
            raise EvidenceError("Use four distinct regular sample files")
    record = copy.deepcopy(metadata)
    candidates = record.get("candidates")
    if not isinstance(candidates, dict) or set(candidates) != set(CANDIDATES):
        raise EvidenceError("Both candidates required")
    formats = set()
    for candidate, mode in SLOTS:
        run = candidates[candidate]
        if not isinstance(run, dict) or run.get(mode + "_samples") != []:
            raise EvidenceError("Resource sample fields must be empty before assembly")
        samples = read_record(paths[candidate, mode])
        if isinstance(samples, dict):
            environment = record.get("environment")
            if not isinstance(environment, dict):
                raise EvidenceError("Environment required")
            samples = _native_samples(samples, candidate, mode, environment.get("logical_processors"))
            formats.add("native")
        elif isinstance(samples, list):
            formats.add("legacy")
        else:
            raise EvidenceError("Collector output must be a full native envelope or legacy array")
        run[mode + "_samples"] = samples
    if len(formats) != 1:
        raise EvidenceError("Do not mix native and legacy resource protocols")
    record["status"] = "OPERATOR_RECORDED"
    report = evaluate(record)
    # Distinct filenames do not establish distinct observations. Compare the
    # validated numeric arrays, independent of JSON formatting or key order.
    observed = []
    for candidate, mode in SLOTS:
        samples = candidates[candidate][mode + "_samples"]
        if any(samples == previous for previous in observed):
            raise EvidenceError("Identical resource observations across candidate/mode slots; recollect and review provenance")
        observed.append(samples)
    return record, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    for candidate, mode in SLOTS:
        parser.add_argument("--" + candidate + "-" + mode, type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        paths = {(candidate, mode): getattr(args, candidate + "_" + mode)
                 for candidate, mode in SLOTS}
        record, report = assemble(read_record(args.metadata), paths)
        serialized = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(serialized + "\n")
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"Assembly rejected: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

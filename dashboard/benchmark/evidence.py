"""Validate operator-recorded Windows toolkit evidence; never authorize deployment."""
import argparse
import json
import math
import re
from pathlib import Path
from statistics import median

from dashboard.benchmark.fixture import digest

CANDIDATES = ("tkinter", "pyside6")
TARGETS = {"cold_start_median_ms": 5000, "navigation_p95_ms": 200,
           "idle_cpu_mean_pct": 3, "idle_private_ws_median_mb": 250}
ENV_FIELDS = ("windows_build", "python_version", "cpu_model", "logical_processors",
              "ram_mb", "resolution", "dpi_pct", "power_plan", "measurement_method",
              "timing_resolution_ms", "operator_reference", "run_date_utc")
RUN_FIELDS = ("toolkit_version", "python_version", "fixture_sha256", "cold_start_ms",
              "navigation_ms", "idle_samples", "refresh_samples")
SAMPLE_FIELDS = ("elapsed_s", "cpu_pct", "private_ws_mb")
MAX_BYTES = 256 * 1024


class EvidenceError(ValueError):
    """Incomplete, inconsistent or unsupported measurement evidence."""


def template():
    return {
        "schema_version": 1, "status": "NOT_MEASURED", "fixture_sha256": digest(),
        "environment": dict.fromkeys(ENV_FIELDS),
        "candidates": {name: {
            "toolkit_version": None, "python_version": None, "fixture_sha256": digest(),
            "cold_start_ms": [], "navigation_ms": [], "idle_samples": [], "refresh_samples": [],
        } for name in CANDIDATES},
    }


def _keys(value, expected, label):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise EvidenceError(f"{label}: unexpected or missing fields")


def _number(value, low, high, label):
    if type(value) not in (int, float) or not low <= value <= high or not math.isfinite(value):
        raise EvidenceError(f"{label}: out of range or not a finite number")
    return value


def _text(value, label):
    if not isinstance(value, str) or not value.strip() or len(value) > 240:
        raise EvidenceError(f"{label}: nonempty text required")
    return value


def _durations(values, count, label):
    if not isinstance(values, list) or len(values) != count:
        raise EvidenceError(f"{label}: exactly {count} observations required")
    return [_number(value, 0.001, 600000, label) for value in values]


def _samples(values, label):
    if not isinstance(values, list) or len(values) != 120:
        raise EvidenceError(f"{label}: 120 samples at five-second intervals required")
    cpu, memory, intervals, jitter = [], [], [], []
    previous = 0.0
    for i, sample in enumerate(values, 1):
        _keys(sample, SAMPLE_FIELDS, label)
        elapsed = _number(sample["elapsed_s"], i * 5 - 3, i * 5 + 3, label + ".elapsed_s")
        interval = _number(elapsed - previous, 2, 8, label + ".interval_s")
        intervals.append(interval)
        jitter.append(abs(elapsed - i * 5))
        cpu.append(_number(sample["cpu_pct"], 0, 100, label + ".cpu_pct"))
        memory.append(_number(sample["private_ws_mb"], 0.001, 10000000, label + ".private_ws_mb"))
        previous = elapsed
    return {"cpu_mean_pct": math.fsum(c * dt for c, dt in zip(cpu, intervals)) / math.fsum(intervals),
            "private_ws_median_mb": median(memory), "private_ws_peak_mb": max(memory),
            "timing": {"protocol": "bounded-jitter-v2", "elapsed_s": previous,
                       "max_abs_jitter_s": max(jitter), "min_interval_s": min(intervals),
                       "max_interval_s": max(intervals)}}


def evaluate(record):
    _keys(record, ("schema_version", "status", "fixture_sha256", "environment", "candidates"), "record")
    if type(record["schema_version"]) is not int or record["schema_version"] != 1:
        raise EvidenceError("Unsupported schema_version")
    if record["fixture_sha256"] != digest():
        raise EvidenceError("Fixture digest mismatch")
    if record["status"] == "NOT_MEASURED":
        if record != template():
            raise EvidenceError("NOT_MEASURED must retain the empty template; complete both runs before evaluation")
        return {"status": "NOT_MEASURED", "candidates": {}, "framework_selected": None,
                "ui02_accepted": False, "operational_authority": False}
    if record["status"] != "OPERATOR_RECORDED":
        raise EvidenceError("Unsupported evidence status")
    env = record["environment"]
    _keys(env, ENV_FIELDS, "environment")
    for field in ENV_FIELDS:
        if field not in ("logical_processors", "ram_mb", "dpi_pct", "timing_resolution_ms"):
            _text(env[field], field)
    processors = _number(env["logical_processors"], 1, 4096, "logical_processors")
    if type(processors) is not int:
        raise EvidenceError("logical_processors must be an integer")
    _number(env["ram_mb"], 1, 10000000, "ram_mb")
    _number(env["dpi_pct"], 50, 500, "dpi_pct")
    _number(env["timing_resolution_ms"], 0.001, 1000, "timing_resolution_ms")
    if re.fullmatch(r"3\.12\.(?:0|[1-9][0-9]*)", env["python_version"]) is None:
        raise EvidenceError("Record the exact Python 3.12 patch version")
    _keys(record["candidates"], CANDIDATES, "candidates")
    reports = {}
    for name in CANDIDATES:
        run = record["candidates"][name]
        _keys(run, RUN_FIELDS, name)
        _text(run["toolkit_version"], name + ".toolkit_version")
        if run["python_version"] != env["python_version"] or run["fixture_sha256"] != digest():
            raise EvidenceError(name + ": Python or fixture mismatch")
        starts = _durations(run["cold_start_ms"], 5, name + ".cold_start_ms")
        nav = sorted(_durations(run["navigation_ms"], 30, name + ".navigation_ms"))
        idle = _samples(run["idle_samples"], name + ".idle_samples")
        refresh = _samples(run["refresh_samples"], name + ".refresh_samples")
        metrics = {"cold_start_median_ms": median(starts), "navigation_p95_ms": nav[math.ceil(.95 * len(nav)) - 1],
                   "idle_cpu_mean_pct": idle["cpu_mean_pct"], "idle_private_ws_median_mb": idle["private_ws_median_mb"]}
        thresholds = {key: {"value": value, "target": TARGETS[key], "meets_target": value <= TARGETS[key]}
                      for key, value in metrics.items()}
        reports[name] = {"thresholds": thresholds, "idle": idle, "refresh": refresh,
                         "all_four_numeric_targets_met": all(item["meets_target"] for item in thresholds.values())}
    return {"status": "OPERATOR_RECORDED_NOT_INDEPENDENTLY_VERIFIED", "candidates": reports,
            "framework_selected": None, "ui02_accepted": False, "operational_authority": False}


def _unique_pairs(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise EvidenceError("Duplicate JSON key: " + key)
        value[key] = item
    return value


def _nonfinite(value):
    raise EvidenceError("Invalid JSON number: " + value)


def read_record(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise EvidenceError("Evidence exceeds size limit")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs, parse_constant=_nonfinite)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("template", help="Create an empty record, never overwrite")
    create.add_argument("path", type=Path)
    check = sub.add_parser("evaluate", help="Validate a complete record; print diagnostics")
    check.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "template":
            with args.path.open("x", encoding="utf-8") as handle:
                json.dump(template(), handle, ensure_ascii=False, indent=2, allow_nan=False)
                handle.write("\n")
        else:
            print(json.dumps(evaluate(read_record(args.path)), indent=2, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Evidence rejected: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

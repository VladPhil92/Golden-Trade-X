"""Assemble local UI-02 resource samples into an operator-recorded benchmark.

No measurement, process launch, broker access, framework selection or approval.
"""
import argparse
import copy
import json
from pathlib import Path

from dashboard.benchmark.evidence import (
    CANDIDATES, EvidenceError, evaluate, read_record,
)

SLOTS = tuple((candidate, mode) for candidate in CANDIDATES for mode in ("idle", "refresh"))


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
    for candidate, mode in SLOTS:
        run = candidates[candidate]
        if not isinstance(run, dict) or run.get(mode + "_samples") != []:
            raise EvidenceError("Resource sample fields must be empty before assembly")
        samples = read_record(paths[candidate, mode])
        if not isinstance(samples, list):
            raise EvidenceError("Collector output must be an array")
        run[mode + "_samples"] = samples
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

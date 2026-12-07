"""Offline audit and conservative consolidation of existing broker tick exports.

No MT5 connection, inferred ticks, historical clock attestation or order authority.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path

try:
    from scripts.agent_broker_ticks import (RAW_HEADER, CHUNK, MAX_WINDOW, MAX_ROWS, MAX_LOOKBACK,
                                          EXTENDED_LOOKBACK, EXTENDED_CLOCK_POLICY, csv_bytes)
    from scripts.strategy_shadow_replay import TICK_HEADER, parse_ticks, integer, number
    from scripts.agent_memory import strict_json
except ModuleNotFoundError:
    from agent_broker_ticks import (RAW_HEADER, CHUNK, MAX_WINDOW, MAX_ROWS, MAX_LOOKBACK,
                                  EXTENDED_LOOKBACK, EXTENDED_CLOCK_POLICY, csv_bytes)
    from strategy_shadow_replay import TICK_HEADER, parse_ticks, integer, number
    from agent_memory import strict_json

MODEL = "QRL_HISTORICAL_QUOTE_AUDIT_V1"
MAX_BUNDLES = 24
MAX_TOTAL_ROWS = 500000
MAX_BYTES = 32*1024**2
MAX_MANIFEST = 65536
DEFAULT_GAP_MS = 60000


def read(path, limit):
    with Path(path).open("rb") as f:
        raw = f.read(limit+1)
    if len(raw) > limit:
        raise ValueError("historical input byte budget exceeded")
    return raw


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def int_field(value, lo=0, hi=2**53-1):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError("invalid manifest integer")
    return value


def require_equal(m, key, value):
    # JSON comparison also rejects booleans substituted for integer counts.
    if json.dumps(m[key], sort_keys=True) != json.dumps(value, sort_keys=True):
        raise ValueError("manifest mismatch: "+key)


def clock_check(check, offset):
    reference = check.get("reference")
    if (not isinstance(reference, str) or not reference.strip()
            or len(reference) > 64):
        raise ValueError("invalid clock reference")
    raw, host, corrected, age = (int_field(check[k]) for k in (
        "raw_tick_time", "host_utc", "corrected_tick_utc", "corrected_tick_age_seconds"))
    if min(raw, host, corrected) <= 0 or raw-offset != corrected or host-corrected != age or age > 60:
        raise ValueError("invalid captured clock check")
    return host


def audit_bundle(directory):
    directory = Path(directory)
    manifest_raw = read(directory/"tick-manifest.json", MAX_MANIFEST)
    m = strict_json(manifest_raw.decode("utf-8"))
    schema = int_field(m["schema"], 1, 2)
    extended_fields = {"historical_acquisition_mode", "maximum_lookback_seconds", "historical_clock_policy"}
    lookback = MAX_LOOKBACK
    if schema == 2:
        require_equal(m, "historical_acquisition_mode", "EXTENDED_RETROSPECTIVE")
        require_equal(m, "maximum_lookback_seconds", EXTENDED_LOOKBACK)
        require_equal(m, "historical_clock_policy", EXTENDED_CLOCK_POLICY)
        lookback = EXTENDED_LOOKBACK
    elif extended_fields.intersection(m):
        raise ValueError("legacy manifest cannot declare extended acquisition fields")
    require_equal(m, "source", "MT5_DEMO_COPY_TICKS_ALL")
    require_equal(m, "clock_id", "MT5_RAW_SERVER_EPOCH_MILLISECONDS")
    for key in ("historical_offsets_verified", "historical_receipt_times_verified",
                "tick_completeness_verified", "broker_clock_alignment_verified",
                "source_authentication_verified", "new_order_authorized",
                "resource_acquisition_authorized"):
        if m[key] is not False:
            raise ValueError("unsupported manifest assertion: "+key)
    server, symbol = m["server"], m["symbol"]
    if any(not isinstance(v, str) or not v.strip() or len(v) > 128 for v in (server, symbol)):
        raise ValueError("invalid source identity")
    build = int_field(m["terminal_build"], 1)
    offset = int_field(m["server_offset_seconds"], -50400, 50400)
    if offset % 900:
        raise ValueError("unsupported offset")
    start = int_field(m["requested_start_utc_candidate"], 1)
    end = int_field(m["requested_end_utc_candidate"], 1)
    if not 0 < end-start <= MAX_WINDOW or start+offset <= 0:
        raise ValueError("invalid requested window")
    before = clock_check(m["clock_check_before"], offset)
    after = clock_check(m["clock_check_after"], offset)
    if m["clock_check_before"]["reference"] != m["clock_check_after"]["reference"]:
        raise ValueError("clock reference changed during capture")
    if not end <= before-60 or start < before-lookback or after < before:
        raise ValueError("invalid capture chronology")

    raw = read(directory/"raw-quote-projection.csv", MAX_BYTES)
    require_equal(m, "raw_sha256", sha(raw))
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
    if reader.fieldnames != RAW_HEADER:
        raise ValueError("unexpected raw quote schema")
    rows, prices = [], []
    issues = set()
    duplicates = ambiguous = invalid = 0
    counts = [0]*math.ceil((end-start)/CHUNK)
    prev = None
    for r in reader:
        if len(rows) >= MAX_ROWS or None in r or None in r.values():
            raise ValueError("malformed raw quote or row limit")
        if r["Server"] != server or r["Symbol"] != symbol:
            raise ValueError("mixed raw quote identity")
        ms = integer(r["TimeMsc"])
        candidate = integer(r["TimeUtcCandidateMsc"])
        bid, ask = number(r["Bid"]), number(r["Ask"])
        flags = integer(r["Flags"])
        if flags < 0 or ms-offset*1000 != candidate or not start*1000 <= candidate < end*1000:
            raise ValueError("quote outside declared clock window")
        if prev is not None:
            if ms < prev[0]:
                raise ValueError("nonchronological raw quotes")
            if ms == prev[0]:
                if (bid, ask) == prev[1:]:
                    duplicates += 1
                else:
                    ambiguous += 1
                    issues.add("AMBIGUOUS_SAME_MILLISECOND_QUOTES")
        if not 0 < bid <= ask:
            invalid += 1
            issues.add("INVALID_BID_ASK")
        counts[(candidate-start*1000)//(CHUNK*1000)] += 1
        rows.append(tuple(r[k] for k in TICK_HEADER))
        prices.append((ms, bid, ask))
        prev = prices[-1]
    if not rows:
        issues.add("NO_TICKS")
    if 0 in counts:
        issues.add("EMPTY_CHUNK")
    chunks = m["chunks"]
    if not isinstance(chunks, list) or len(chunks) != len(counts):
        raise ValueError("chunk accounting mismatch")
    last_received = before
    for i, (c, count) in enumerate(zip(chunks, counts, strict=True)):
        a, b = start+i*CHUNK, min(start+(i+1)*CHUNK, end)
        for key, value in (("start_utc_candidate", a), ("end_utc_candidate", b),
                           ("query_start_raw", a+offset), ("query_end_raw", b+offset),
                           ("retained_rows", count)):
            require_equal(c, key, value)
        received = int_field(c["received_at_utc"], before, after)
        if received < last_received:
            raise ValueError("regressed chunk receipt")
        last_received = received
        int_field(c["excluded_end_boundary_rows"])
    first = prices[0][0] if prices else None
    last = prices[-1][0] if prices else None
    gaps = [b[0]-a[0] for a, b in zip(prices, prices[1:])]
    start_gap = first-(start+offset)*1000 if first is not None else None
    end_gap = (end+offset)*1000-last if last is not None else None
    for k, v in (("raw_rows", len(rows)), ("same_millisecond_same_quote_rows", duplicates),
                 ("ambiguous_same_millisecond_rows", ambiguous), ("invalid_quote_rows", invalid),
                 ("first_raw_time_msc", first), ("last_raw_time_msc", last),
                 ("start_gap_ms", start_gap), ("end_gap_ms", end_gap),
                 ("max_internal_gap_ms", max(gaps, default=None)), ("issues", sorted(issues))):
        require_equal(m, k, v)
    projected = None
    if not issues:
        projected = csv_bytes(TICK_HEADER, rows)
        actual = read(directory/"ticks.csv", MAX_BYTES)
        if actual != projected:
            raise ValueError("replay projection mismatch")
        require_equal(m, "replay_sha256", sha(actual))
        require_equal(m, "status", "REPLAY_SCHEMA_COMPATIBLE_UNVERIFIED")
        parse_ticks(actual, server)
    else:
        require_equal(m, "replay_sha256", None)
        require_equal(m, "status", "DIAGNOSTIC_ONLY")
        if (directory/"ticks.csv").exists():
            raise ValueError("unexpected replay file for diagnostic bundle")
    summary = {"server": server, "symbol": symbol, "terminal_build": build, "offset": offset,
               "start_utc_candidate": start, "end_utc_candidate": end,
               "raw_rows": len(rows), "identical_same_ms_rows": duplicates,
               "first_raw_time_msc": first, "last_raw_time_msc": last,
               "start_gap_ms": start_gap, "end_gap_ms": end_gap,
               "max_internal_gap_ms": max(gaps, default=None), "issues": sorted(issues),
               "manifest_sha256": sha(manifest_raw), "raw_sha256": sha(raw),
               "replay_sha256": sha(projected) if projected is not None else None}
    if schema == 2:
        summary.update(acquisition_manifest_schema=2,
                       historical_acquisition_mode=m["historical_acquisition_mode"],
                       maximum_lookback_seconds=lookback,
                       historical_clock_policy=m["historical_clock_policy"])
    return summary, rows, prices


def distribution(values):
    ordered = sorted(values)
    def percentile(p):
        return ordered[max(0, math.ceil(p*len(ordered))-1)] if ordered else None
    return {"count": len(ordered), "minimum": ordered[0] if ordered else None,
            "p50": percentile(.5), "p95": percentile(.95),
            "maximum": ordered[-1] if ordered else None}


def analyze(directories, max_gap_ms=DEFAULT_GAP_MS):
    int_field(max_gap_ms, 1, 3600000)
    if not 1 <= len(directories) <= MAX_BUNDLES:
        raise ValueError("select between one and 24 historical bundles")
    parts, total = [], 0
    for folder in directories:
        part = audit_bundle(folder)
        total += len(part[1])
        if total > MAX_TOTAL_ROWS:
            raise ValueError("combined historical row budget exceeded")
        parts.append(part)
    parts.sort(key=lambda p: p[0]["start_utc_candidate"])
    summaries = [p[0] for p in parts]
    keys = {(m["server"], m["symbol"], m["offset"], m["terminal_build"]) for m in summaries}
    if len(keys) != 1:
        raise ValueError("mixed server, symbol, offset or terminal build")
    server, symbol, offset, build = next(iter(keys))
    flags, uncovered, cross_gaps = set(), [], []
    for a, b in zip(summaries, summaries[1:]):
        start, end = a["end_utc_candidate"], b["start_utc_candidate"]
        if end < start:
            raise ValueError("overlapping historical windows; no implicit reconciliation")
        if end > start:
            uncovered.append({"start_utc_candidate": start, "end_utc_candidate": end,
                              "seconds": end-start})
        if a["last_raw_time_msc"] is not None and b["first_raw_time_msc"] is not None:
            cross_gaps.append(b["first_raw_time_msc"]-a["last_raw_time_msc"])
    if uncovered:
        flags.add("UNCOVERED_REQUEST_WINDOWS")
    for m in summaries:
        flags.update(m["issues"])
    if any(g > max_gap_ms for g in cross_gaps) or any(
            m[k] is not None and m[k] > max_gap_ms for m in summaries
            for k in ("start_gap_ms", "end_gap_ms", "max_internal_gap_ms")):
        flags.add("QUOTE_GAP_ABOVE_REVIEW_THRESHOLD")
    # One quote per unambiguous millisecond, no weighting by duplicate rows.
    # Diagnostic bundles are not used for spread metrics.
    spreads = []
    for m, _, prices in parts:
        if m["issues"]:
            continue
        prev = None
        for ms, bid, ask in prices:
            if ms != prev:
                spread = (ask-bid)/((bid/2)+(ask/2))*10000
                if not math.isfinite(spread):
                    raise ValueError("nonfinite spread")
                spreads.append(spread)
            prev = ms
    merged = None
    if not flags:
        merged = csv_bytes(TICK_HEADER, (r for _, rows, _ in parts for r in rows))
        if len(merged) > MAX_BYTES:
            raise ValueError("combined replay byte budget exceeded")
        parse_ticks(merged, server)
    result = {"schema": 1, "model": MODEL, "status": "REVIEW_REQUIRED" if flags else "CANDIDATE_REPLAY_ONLY",
              "server": server, "symbol": symbol, "terminal_build": build, "offset": offset,
              "bundles": summaries, "raw_rows": total, "uncovered_windows": uncovered,
              "requested_seconds": sum(m["end_utc_candidate"]-m["start_utc_candidate"] for m in summaries),
              "cross_window_gaps_ms": cross_gaps, "quote_gap_review_threshold_ms": max_gap_ms,
              "spread_bps_unique_ms_clean_bundles": distribution(spreads),
              "review_flags": sorted(flags), "candidate_replay_sha256": sha(merged) if merged else None,
              "historical_offsets_verified": False, "historical_receipt_times_verified": False,
              "tick_completeness_verified": False, "source_authentication_verified": False,
              "broker_clock_alignment_verified": False, "official_oos": False,
              "profitability_verified": False, "new_order_authorized": False,
              "resource_acquisition_authorized": False,
              "limitations": ["Raw quote projections and local manifests, not authenticated broker data.",
                              "Requested window coverage is not tick completeness or market uptime.",
                              "Gap threshold is descriptive; no interpolation or inferred session calendar.",
                              "Spread percentiles weight observed unique milliseconds, not elapsed time.",
                              "Replay candidate still needs genuine decision telemetry and provenance."]}
    return result, merged


def publish(directories, destination, max_gap_ms=DEFAULT_GAP_MS):
    result, merged = analyze(directories, max_gap_ms)
    raw = (json.dumps(result, indent=2, allow_nan=False)+"\n").encode("utf-8")
    destination = Path(destination)
    destination.mkdir(mode=0o700, exist_ok=False)
    # Manifest/report written last; no automatic replacement or cleanup.
    for name, data in (("ticks.csv", merged), ("historical-audit.json", raw)):
        if data is not None:
            with (destination/name).open("xb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", action="append", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--max-gap-ms", type=int, default=DEFAULT_GAP_MS)
    args = p.parse_args()
    try:
        print(json.dumps(publish(args.bundle, args.output_dir, args.max_gap_ms), indent=2, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError, csv.Error) as exc:
        p.exit(2, "Historical audit rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

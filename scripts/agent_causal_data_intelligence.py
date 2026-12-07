"""GTX 14.2: offline, cutoff-bound closed-bar evidence from preserved campaigns."""
from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_historical_data_expansion as historical
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_scenario_cohort as cohort
from scripts.agent_memory import Journal
from scripts.agent_semantic_memory import archived_observations

MODEL = "GTX_CAUSAL_DATA_INTELLIGENCE_V1"
MAX_REQUEST = 32768
MAX_BUNDLES = 32
MAX_BYTES = 256 * 1024**2
MAX_EVENTS = 10000
MAX_BAR_WITNESSES = 500000
MAX_OUTPUT = 64 * 1024**2
VALUES = ("open", "high", "low", "close", "tick_volume")


def request(raw):
    req = forward.parse(raw, MAX_REQUEST)
    if (not isinstance(req, dict) or set(req) != {
            "schema", "source", "cutoff_utc", "preservation_manifest_sha256",
            "historical_expansion_sha256"} or type(req["schema"]) is not int
            or req["schema"] != 1):
        raise ValueError("invalid causal data request")
    prob.source_contract(req["source"])
    if type(req["cutoff_utc"]) is not int or not 0 < req["cutoff_utc"] < 2**40:
        raise ValueError("invalid cutoff")
    pins = req["preservation_manifest_sha256"]
    if (not isinstance(pins, list) or not 1 <= len(pins) <= MAX_BUNDLES
            or any(not isinstance(p, str) or not gateway.HASH.fullmatch(p) for p in pins)
            or pins != sorted(set(pins))):
        raise ValueError("sorted unique preservation pins required")
    pin = req["historical_expansion_sha256"]
    if pin is not None and (not isinstance(pin, str) or not gateway.HASH.fullmatch(pin)):
        raise ValueError("invalid historical expansion pin")
    return req


def private_bundle(directory, private, budget):
    directory = Path(directory)
    if (directory.is_symlink() or not directory.is_dir()
            or {p.name for p in directory.iterdir()} != set(preserve.FILES)):
        raise ValueError("ordinary complete preservation bundle required")
    private.mkdir()
    total = 0
    for name in preserve.FILES:
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("ordinary preservation file required")
        if name == preserve.DB:
            if not 0 < path.stat().st_size <= min(budget-total, backup.MAX_DB_BYTES):
                raise ValueError("aggregate input byte budget exceeded")
            backup.copy_bounded(path, private/name)
            total += (private/name).stat().st_size
        else:
            limit = (preserve.audit.MAX_OUTPUT if name == preserve.AUDIT else
                     preserve.MAX_MANIFEST if name == preserve.MANIFEST else preserve.MAX_REQUEST)
            data = preserve.read(path, min(limit, budget-total))
            (private/name).write_bytes(data)
            total += len(data)
        if total > budget:
            raise ValueError("aggregate input byte budget exceeded")
    pin = preserve.digest(preserve.read(private/preserve.MANIFEST, preserve.MAX_MANIFEST))
    return pin, total


def collect(directories, req):
    if len(directories) != len(req["preservation_manifest_sha256"]):
        raise ValueError("bundle count differs from retained pins")
    source = req["source"]
    cutoff = req["cutoff_utc"]
    seen, events, summaries = set(), {}, []
    bytes_used = event_count = 0
    with tempfile.TemporaryDirectory(prefix="gtx-causal-data-") as folder:
        for i, directory in enumerate(directories):
            private = Path(folder)/str(i)
            pin, size = private_bundle(directory, private, MAX_BYTES-bytes_used)
            bytes_used += size
            if pin in seen or pin not in req["preservation_manifest_sha256"]:
                raise ValueError("unexpected or duplicate preservation pin")
            seen.add(pin)
            manifest = preserve.verify(private, pin)
            if manifest["source"] != source:
                raise ValueError("preservation source mismatch")
            history = Journal(private/preserve.DB).history()
            last = history[-1]
            if manifest["snapshot"]["checkpoint"] != {
                    "seq": last["seq"], "event_hash": last["event_hash"]}:
                raise ValueError("preserved checkpoint mismatch")
            event_count += len(history)
            if event_count > MAX_EVENTS:
                raise ValueError("aggregate event budget exceeded")
            included = 0
            for event in history:
                if (event["event_time"] > cutoff or event["kind"] != "CYCLE"
                        or event["output"].get("reason") != "MARKET_OBSERVATION_ARCHIVED"):
                    continue
                inputs = event["input"]
                capture = inputs.get("capture_manifest", {})
                if not isinstance(capture, dict):
                    raise ValueError("invalid archive manifest")
                if capture.get("server") != source["server"]:
                    continue
                rows, rejected = archived_observations([event])
                if rejected or not rows:
                    raise ValueError("invalid same-server archive")
                if capture["server_offset_seconds"] != source["offset_seconds"]:
                    continue
                matching = [r for r in rows if r["symbol"] == source["symbol"]]
                if not matching:
                    continue
                if len(matching) != 1:
                    raise ValueError("ambiguous archived symbol")
                gateway.require_no_authority(event["output"])
                gateway.require_no_authority(inputs["original_report"])
                bundle = inputs["perception"]
                if bundle["clock_id"] != "UTC_UNIX_SECONDS":
                    raise ValueError("unsupported observation clock")
                identity = event["event_hash"]
                if identity not in events:
                    events[identity] = (event, set())
                elif events[identity][0] != event:
                    raise ValueError("conflicting event identity")
                events[identity][1].add(pin)
                included += 1
            summaries.append({"manifest_sha256": pin, "checkpoint": manifest["snapshot"]["checkpoint"],
                              "preservation_status": manifest["status"],
                              "included_archive_events": included})
    return events, sorted(summaries, key=lambda r: r["manifest_sha256"])


def bars_as_of(events, source, cutoff):
    # Keep the earliest actually archived witness per value, not the earliest
    # candle timestamp. A later differing value is never substituted silently.
    indexed = {}
    witnesses = 0
    for event, pins in sorted(events.values(), key=lambda item: (
            item[0]["event_time"], item[0]["event_hash"])):
        observed = event["input"]["original_report"]["as_of"]
        for series in event["input"]["perception"]["series"]:
            if series["symbol"] != source["symbol"]:
                continue
            for bar in series["bars"]:
                witnesses += 1
                if witnesses > MAX_BAR_WITNESSES:
                    raise ValueError("bar witness budget exceeded")
                if not bar["end"] <= bar["received_at"] <= observed <= event["event_time"] <= cutoff:
                    raise ValueError("bar was not available at the archived cutoff")
                key = gateway.bar_key(series, bar)
                values = gateway.bar_value(bar)
                variants = indexed.setdefault(key, {})
                if values not in variants:
                    variants[values] = {
                        "values": dict(zip(VALUES, values)),
                        "first_received_at_utc": bar["received_at"],
                        "first_observed_at_utc": observed,
                        "first_archived_at_utc": event["event_time"],
                        "event_hash": event["event_hash"],
                        "origin_seq": event["seq"],
                        "preservation_manifest_sha256": sorted(pins),
                        "witness_count": 0}
                variants[values]["witness_count"] += 1
    clean, quarantine = [], []
    for (symbol, timeframe, start, end), variants in sorted(indexed.items()):
        identity = {"symbol": symbol, "timeframe": timeframe, "start_utc": start, "end_utc": end}
        ordered = sorted(variants.values(), key=lambda r: (r["first_archived_at_utc"], r["event_hash"]))
        if len(ordered) == 1:
            clean.append({**identity, **ordered[0]})
        else:
            quarantine.append({**identity, "reason": "CONFLICTING_CLOSED_BAR_VALUES",
                               "conflict_known_at_utc": ordered[1]["first_archived_at_utc"],
                               "variants": ordered})
    return clean, quarantine, witnesses


def historical_reference(directory, pin, source, cutoff):
    if (directory is None) != (pin is None):
        raise ValueError("historical directory and retained digest must be paired")
    if directory is None:
        return None
    report = historical.verify(directory, pin)
    if report["source"] != source or report["study_window"]["end_utc_candidate"] > cutoff:
        raise ValueError("historical reference source or window mismatch")
    # 11.3 verifies published bytes only. Never promote a retrospective
    # segment to an observed-at decision, or synthesize receipt timestamps.
    return {"manifest_sha256": pin, "source": source,
            "study_window": report["study_window"], "coverage": report["coverage"],
            "segment_sha256": [s["sha256"] for s in report["segments"]],
            "evidence_type": "RETROSPECTIVE_REFERENCE_ONLY",
            "receipt_times_verified": False, "original_bundles_reconstructed": False}


def build(directories, raw, historical_directory=None):
    req = request(raw)
    events, summaries = collect(directories, req)
    clean, quarantine, count = bars_as_of(events, req["source"], req["cutoff_utc"])
    result = {
        "schema": 1, "model": MODEL, "request_sha256": preserve.digest(raw),
        "source": req["source"], "cutoff_utc": req["cutoff_utc"],
        "status": ("REVIEW_REQUIRED" if quarantine else "CAUSAL_BAR_SNAPSHOT_AVAILABLE"
                   if clean else "INSUFFICIENT"),
        "preserved_campaign_inputs": summaries,
        "archive_event_count": len(events), "bar_witness_count": count,
        "observed_closed_bars": clean, "quarantined_bars": quarantine,
        "historical_reference": historical_reference(
            historical_directory, req["historical_expansion_sha256"], req["source"], req["cutoff_utc"]),
        "snapshot_scope": "OFFLINE_AS_OF_CUTOFF_NOT_TRAINING_OR_PROSPECTIVE_COMMITMENT",
        "labels_generated": False, "training_authorized": False,
        "source_authentication_verified": False, "independent_timestamp_verified": False,
        "profitability_verified": False, "official_oos": False,
        "new_order_authorized": False, "resource_acquisition_authorized": False}
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("causal snapshot output budget exceeded")
    return result



def scenario_dataset(directories, raw, historical_directory=None):
    """Derive an offline origin cohort across verified independent session chains."""
    req = request(raw)
    source, cutoff = req["source"], req["cutoff_utc"]
    events, summaries = collect(directories, req)
    clean, quarantine, witnesses = bars_as_of(events, source, cutoff)

    def key(row):
        return (row["symbol"], row["timeframe"], row["start_utc"], row["end_utc"])

    clean_by_key = {key(row): row for row in clean}
    conflicts = {key(row): row["conflict_known_at_utc"] for row in quarantine}
    time_counts = Counter(e["event_time"] for e, _ in events.values())
    exclusions = Counter()
    features, labels = [], []
    reserved_until = 0
    for event, pins in sorted(events.values(), key=lambda item: (
            item[0]["event_time"], item[0]["event_hash"])):
        decision = event["event_time"]
        # Independent local journals cannot establish ordering inside the same
        # timestamp. Exclude all ambiguous origins, not a hash-selected winner.
        if time_counts[decision] != 1:
            exclusions["AMBIGUOUS_ORIGIN_TIME"] += 1
            continue
        origin_keys = {gateway.bar_key(series, bar)
                       for series in event["input"]["perception"]["series"]
                       if series["symbol"] == source["symbol"] for bar in series["bars"]}
        if any(conflicts.get(k, cutoff+1) <= decision for k in origin_keys):
            exclusions["CONFLICT_KNOWN_AT_ORIGIN"] += 1
            continue
        # Reuse the existing origin feature and scenario rules on this verified
        # archive alone; its journal-local sequence is never a global sequence.
        single = cohort.collect([event], source)
        exclusions.update(single["exclusions"])
        if not single["rows"]:
            continue
        origin = single["rows"][0]
        contract = origin["contract"]
        start, end = contract["horizon"]["start_utc"], contract["horizon"]["end_utc"]
        if start < reserved_until:
            exclusions["OVERLAPPING_HORIZON"] += 1
            continue
        # Selection must not depend on eventual labels, missing bars or later
        # conflicts. Retain the origin and reserve the complete horizon.
        reserved_until = end
        feature = dataset.feature_row(origin)
        feature["origin_manifest_sha256"] = sorted(pins)
        features.append(feature)
        label = {"row_id": feature["row_id"], "status": "UNRESOLVED",
                 "primary_class": None, "volatility_expansion": None,
                 "label_available_at_utc": None, "outcome_evidence": []}
        labels.append(label)
        if any(k in conflicts for k in origin_keys):
            label["status"] = "ORIGIN_CONFLICT_DISCOVERED_LATER"
            continue
        horizon_keys = [(source["symbol"], "M15", t, t+scenario.PERIOD)
                        for t in range(start, end, scenario.PERIOD)]
        if any(k in conflicts for k in horizon_keys):
            label["status"] = "CONFLICTING_OUTCOME"
            continue
        path = [clean_by_key.get(k) for k in horizon_keys]
        if end > cutoff or any(row is None or row["first_archived_at_utc"] <= decision for row in path):
            continue
        raw_bars = [{"start": row["start_utc"], "end": row["end_utc"],
                     "received_at": row["first_received_at_utc"], **row["values"]} for row in path]
        available = max(row["first_archived_at_utc"] for row in path)
        classified = scenario.classify_complete_path(contract, raw_bars, available)
        label.update(status="RESOLVED", primary_class=classified["primary_outcome"],
                     volatility_expansion=classified["volatility_expansion"],
                     label_available_at_utc=available,
                     outcome_evidence=[{"event_hash": row["event_hash"],
                                        "origin_seq": row["origin_seq"],
                                        "preservation_manifest_sha256": row["preservation_manifest_sha256"],
                                        "archived_at_utc": row["first_archived_at_utc"],
                                        "bar_sha256": scenario.sha(bar)}
                                       for row, bar in zip(path, raw_bars)])
    counts = Counter(row["status"] for row in labels)
    result = {"schema": 1, "model": "GTX_MULTI_CAMPAIGN_SCENARIO_DATASET_V1",
              "status": "REVIEW_REQUIRED" if quarantine else
                        "RESEARCH_COHORT_AVAILABLE" if counts["RESOLVED"] else "INSUFFICIENT",
              "request_sha256": preserve.digest(raw), "source": source, "cutoff_utc": cutoff,
              "preserved_campaign_inputs": summaries, "archive_event_count": len(events),
              "bar_witness_count": witnesses, "quarantined_bar_count": len(quarantine),
              "feature_schema": list(dataset.FEATURES), "features": features, "labels": labels,
              "features_sha256": scenario.sha(features), "labels_sha256": scenario.sha(labels),
              "exclusions": dict(sorted(exclusions.items())), "label_counts": dict(sorted(counts.items())),
              "historical_reference": historical_reference(
                  historical_directory, req["historical_expansion_sha256"], source, cutoff),
              "partitioned": False, "training_authorized": False, "training_performed": False,
              "source_authentication_verified": False, "independent_timestamp_verified": False,
              "prospective_commitment_verified": False, "economic_labels_available": False,
              "profitability_verified": False, "official_oos": False, "new_order_authorized": False,
              "resource_acquisition_authorized": False,
              "limitations": ["Journal sequence numbers are local, never merged.",
                              "Same-time origins are excluded; future conflicts invalidate labels, not selection.",
                              "Retrospective quote references never supply features or labels.",
                              "No train/evaluation split, sufficiency claim, model promotion or trading authority."]}
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("causal dataset output budget exceeded")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", action="append", required=True, type=Path)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--historical-expansion", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--scenario-dataset", action="store_true")
    args = parser.parse_args()
    try:
        out = args.output.resolve()
        inputs = [*args.bundle, args.request]
        if args.historical_expansion is not None:
            inputs.append(args.historical_expansion)
        if any(Path(p).resolve() == out or Path(p).resolve() in out.parents for p in inputs):
            raise ValueError("output must be outside retained evidence")
        derive = scenario_dataset if args.scenario_dataset else build
        result = derive(args.bundle, preserve.read(args.request, MAX_REQUEST), args.historical_expansion)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Causal data intelligence rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

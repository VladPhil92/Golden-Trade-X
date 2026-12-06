"""Read-only semantic evidence report from archived GTX market observations.

Directional outcome labels are research observations, not trade fills, P&L,
calibration, model promotion or authorization. No network or broker access.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

try:
    from scripts.agent_memory import Journal
    from scripts.agent_perception import build_world, TIMEFRAMES
except ModuleNotFoundError:
    from agent_memory import Journal
    from agent_perception import build_world, TIMEFRAMES

PERIOD = TIMEFRAMES["M15"]
VERSION = "SEMANTIC_EVIDENCE_V1"


def archived_observations(events):
    observations, rejected = [], []
    for event in events:
        if event["kind"] != "CYCLE" or event["output"].get("reason") != "MARKET_OBSERVATION_ARCHIVED":
            continue
        try:
            inputs = event["input"]
            bundle, manifest, report = (inputs[k] for k in
                                        ("perception", "capture_manifest", "original_report"))
            now = report["as_of"]
            if (type(now) is not int or not 0 < now <= event["event_time"]
                    or manifest["captured_at"] != now
                    or manifest["status"] != "COMPLETE_DESCRIPTIVE_CAPTURE"
                    or manifest["source"] != "MT5"
                    or manifest["capture_errors"] != []
                    or manifest["missing_or_rejected_series"] != []
                    or manifest["new_order_authorized"] is not False
                    or event["output"]["state"] != "RESEARCH"
                    or event["output"]["world_model"] != report
                    or report["status"] != "DESCRIPTIVE_ONLY"
                    or report["rejected"] != []
                    or manifest["bundle_sha256"] != report["input_sha256"]):
                raise ValueError("archive metadata mismatch or incomplete capture")
            if build_world(bundle, now) != report:
                raise ValueError("world report not reproducible")
            offset = manifest["server_offset_seconds"]
            if type(offset) is not int or abs(offset) > 50400 or offset % 900:
                raise ValueError("unsupported clock offset")
            server = manifest["server"]
            if not isinstance(server, str) or not server:
                raise ValueError("missing server")
            for check in ("clock_check_before", "clock_check_after"):
                c = manifest[check]
                if (any(type(c[k]) is not int for k in ("raw_tick_time", "host_utc",
                        "corrected_tick_utc", "corrected_tick_age_seconds"))
                        or c["raw_tick_time"] - offset != c["corrected_tick_utc"]
                        or c["host_utc"] - c["corrected_tick_utc"] != c["corrected_tick_age_seconds"]
                        or not 0 <= c["corrected_tick_age_seconds"] <= 60
                        or not 0 <= now-c["host_utc"] <= 60):
                    raise ValueError("clock evidence mismatch")
            if any(s["source"] != "MT5:"+server for s in bundle["series"]):
                raise ValueError("source label does not match manifest")
            # Only full M15/H1/H4 observations with a consistent M15 candle grid.
            local = []
            for symbol in report["symbols"]:
                if set(symbol["frames"]) != set(TIMEFRAMES):
                    continue
                frame = symbol["frames"]["M15"]
                if frame.get("candle_grid_phase_seconds") != 0:
                    continue
                bars = next(s["bars"] for s in bundle["series"]
                            if s["symbol"] == symbol["symbol"] and s["timeframe"] == "M15")
                supported = [h["hypothesis"] for h in symbol["hypotheses"] if h["support"] is True]
                if len(supported) != 1:
                    raise ValueError("ambiguous supported hypothesis")
                local.append({"event_id": event["event_id"], "seq": event["seq"],
                              "event_hash": event["event_hash"], "as_of": now,
                              "archived_at": event["event_time"], "server": server,
                              "offset": offset, "symbol": symbol["symbol"], "bars": bars,
                              "frame": frame, "hypothesis": supported[0],
                              "regimes": {tf: f["regime"] for tf, f in symbol["frames"].items()}})
            if not local:
                raise ValueError("no complete supported symbol")
            observations.extend(local)
        except (ValueError, TypeError, KeyError, StopIteration, OverflowError) as exc:
            rejected.append({"event_id": event["event_id"], "reason": str(exc)})
    return observations, rejected


def eligible_outcome_bars(observation, target_start, target_end, candidates):
    """Shared temporal eligibility contract for scoring and explanation."""
    return [(later, bar) for later, bar in candidates
            if later["seq"] > observation["seq"] and later["as_of"] >= target_end
            and bar["start"] == target_start and bar["end"] == target_end
            and target_end <= bar["received_at"] <= later["as_of"]
            and all(later[k] == observation[k] for k in ("server", "symbol", "offset"))]


def evidence_report(journal: Journal, checkpoint=None):
    events = journal.history(checkpoint)
    observations, rejected = archived_observations(events)
    observations.sort(key=lambda o: (o["as_of"], o["seq"], o["symbol"]))
    # Deduplicate prediction opportunities by source, symbol, offset and
    # latest closed M15 candle, keeping the earliest recorded observation.
    unique = {}
    bar_index = defaultdict(list)
    for o in observations:
        key = (o["server"], o["symbol"], o["offset"])
        unique.setdefault((*key, o["frame"]["last_closed_at"]), o)
        for b in o["bars"]:
            bar_index[(*key, b["start"])].append((o, b))
    rows = []
    for o in unique.values():
        # First full 15-minute bar beginning strictly after original observation.
        start = (o["as_of"] // PERIOD + 1) * PERIOD
        end = start + PERIOD
        h = o["hypothesis"]
        expected = 1 if h == "CONTINUATION_UP" else -1 if h == "CONTINUATION_DOWN" else 0
        row = {k: o[k] for k in ("event_id", "event_hash", "symbol", "server", "as_of",
                                  "archived_at", "offset", "hypothesis", "regimes")}
        row.update(target_start=start, target_end=end, expected_direction=expected or None,
                   status="PENDING", observed_direction=None, outcome_event_id=None,
                   outcome_available_at=None, target_bar_return=None, directional_hit=None)
        if not expected:
            row["status"] = "NON_DIRECTIONAL_NOT_SCORED"
        elif o["archived_at"] >= start:
            # Retrospective imports cannot become prospective forecasts.
            row["status"] = "ARCHIVED_TOO_LATE"
        else:
            candidates = eligible_outcome_bars(
                o, start, end, bar_index[(o["server"], o["symbol"], o["offset"], start)])
            distinct = {(b["open"], b["high"], b["low"], b["close"]) for _, b in candidates}
            if len(distinct) > 1:
                row["status"] = "CONFLICTING_OUTCOME"
            elif candidates:
                later, b = min(candidates, key=lambda pair: (pair[0]["as_of"], pair[0]["seq"]))
                change = (b["close"]-b["open"])/b["open"]
                direction = (change > 0) - (change < 0)
                row.update(status="RESOLVED" if direction else "FLAT_OUTCOME",
                           observed_direction=direction, outcome_event_id=later["event_id"],
                           outcome_available_at=later["archived_at"], target_bar_return=change,
                           directional_hit=(direction == expected) if direction else None)
        rows.append(row)
    groups = defaultdict(list)
    for row in rows:
        groups[(row["server"], row["symbol"], row["offset"], row["hypothesis"])].append(row)
    metrics = []
    for (server, symbol, offset, hypothesis), group in sorted(groups.items()):
        resolved = [r for r in group if r["status"] == "RESOLVED"]
        hits = sum(r["directional_hit"] for r in resolved)
        metrics.append({"server": server, "symbol": symbol, "server_offset_seconds": offset, "hypothesis": hypothesis,
                        "observations": len(group), "resolved_nonflat": len(resolved),
                        "hits": hits, "directional_accuracy_descriptive": hits/len(resolved) if resolved else None,
                        "sample_sufficient_for_calibration": False})
    counts = defaultdict(int)
    for row in rows:
        counts[row["status"]] += 1
    last = events[-1]
    return {"schema": 1, "model": VERSION, "scope": "OFFLINE_DIRECTIONAL_EVIDENCE_ONLY",
            "journal_checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
            "current_state": last["output"]["state"],
            "accepted_symbol_observations": len(observations), "unique_observations": len(rows),
            "duplicates_excluded": len(observations)-len(rows), "rejected_archives": rejected,
            "status_counts": dict(sorted(counts.items())), "groups": metrics, "outcomes": rows,
            "source_authentication_verified": False, "calibration_verified": False,
            "profitability_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = evidence_report(Journal(args.db))
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write("\n")
        print(json.dumps({k: report[k] for k in ("current_state", "unique_observations",
                         "duplicates_excluded", "status_counts", "groups")}, indent=2))
    except (ValueError, TypeError, OSError, sqlite3.Error) as exc:
        parser.exit(2, "GTX semantic report rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

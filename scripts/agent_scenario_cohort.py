"""Reconstruct causal scenario cohorts from pinned, locally verified journals."""
from __future__ import annotations

from collections import defaultdict

from scripts import agent_dynamic_world as dynamic
from scripts import agent_evidence_gateway as gateway
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_perception import TIMEFRAMES, build_world, parse_series
from scripts.agent_semantic_memory import archived_observations

MAX_EVENTS = 10000


def collect(events, source):
    """Internal adapter: events must be a hash-verified, immutable prefix."""
    if not events or len(events) > MAX_EVENTS:
        raise ValueError("scenario cohort prefix outside supported size")
    origins, candidates = [], defaultdict(list)
    bar_values = {}
    exclusions = defaultdict(int)
    cutoff = events[-1]["event_time"]
    for event in events:
        if event["kind"] != "CYCLE" or event["output"].get("reason") != "MARKET_OBSERVATION_ARCHIVED":
            continue
        manifest = event["input"].get("capture_manifest", {})
        if not isinstance(manifest, dict):
            raise ValueError("malformed capture manifest")
        if manifest.get("server") != source["server"]:
            continue
        observations, rejected = archived_observations([event])
        if rejected or not observations:
            raise ValueError("invalid same-server archive in cohort")
        gateway.require_no_authority(event["output"])
        if manifest["server_offset_seconds"] != source["offset_seconds"]:
            continue
        bundle = event["input"]["perception"]
        original = event["input"]["original_report"]
        gateway.require_no_authority(original)
        matching = [o for o in observations if o["symbol"] == source["symbol"]]
        if not matching:
            continue
        if len(matching) != 1:
            raise ValueError("ambiguous scenario observation")
        observation = matching[0]
        archive_at = event["event_time"]
        as_of = observation["as_of"]
        # Validate all repeated values for this symbol/clock within the prefix.
        # A later revision is not silently substituted for the original value.
        for series in bundle["series"]:
            if series["symbol"] != source["symbol"]:
                continue
            for bar in series["bars"]:
                key = gateway.bar_key(series, bar)
                value = gateway.bar_value(bar)
                if key in bar_values and bar_values[key] != value:
                    raise ValueError("conflicting closed bars in scenario cohort")
                bar_values[key] = value
        for bar in observation["bars"]:
            candidates[bar["start"]].append((event["seq"], as_of, archive_at,
                                             event["event_hash"], bar))
        if archive_at - as_of > gateway.MAX_ARCHIVE_AGE:
            exclusions["LATE_ARCHIVE"] += 1
            continue
        world = build_world(bundle, archive_at)
        if world["status"] != "DESCRIPTIVE_ONLY" or world["rejected"]:
            exclusions["STALE_AT_ARCHIVE"] += 1
            continue
        frames = next(s["frames"] for s in world["symbols"] if s["symbol"] == source["symbol"])
        parsed = {}
        for series in bundle["series"]:
            if series["symbol"] != source["symbol"]:
                continue
            _, tf, _, bars = parse_series(series, archive_at, bundle["schema"] == 2)
            parsed[tf] = dynamic.frame_features(bars, frames[tf], archive_at)
        if set(parsed) != set(TIMEFRAMES):
            raise ValueError("incomplete scenario timeframe set")
        row = scenario.build_symbol({"symbol": source["symbol"], "frames": parsed,
                                     "alignment": dynamic.aligned_momentum(parsed)}, archive_at)
        if row["status"] != "SCENARIO_CONTRACT_AVAILABLE":
            exclusions[row["status"]] += 1
            continue
        origins.append({"seq": event["seq"], "event_hash": event["event_hash"],
                        "observed_at": as_of, "decision_at": archive_at, "contract": row})
    result = []
    reserved_until = 0
    for origin in sorted(origins, key=lambda o: (o["decision_at"], o["seq"])):
        row = origin["contract"]
        start, end = row["horizon"]["start_utc"], row["horizon"]["end_utc"]
        # Selection uses only origin information; even an unresolved horizon
        # reserves its entire interval, preventing outcome-dependent sampling.
        if start < reserved_until:
            exclusions["OVERLAPPING_HORIZON"] += 1
            continue
        reserved_until = end
        chosen = []
        for t in range(start, end, scenario.PERIOD):
            eligible = [entry for entry in candidates[t]
                        if entry[0] > origin["seq"] and t + scenario.PERIOD <= entry[1]
                        <= entry[2] <= cutoff and t + scenario.PERIOD <= entry[4]["received_at"] <= entry[1]]
            if not eligible:
                break
            chosen.append(min(eligible, key=lambda e: (e[2], e[0])))
        item = dict(origin, status="UNRESOLVED", label=None, volatility_expansion=None,
                    outcome_available_at=None, outcome_evidence=[])
        if len(chosen) == scenario.HORIZON_BARS and end <= cutoff:
            available = max(e[2] for e in chosen)
            label = scenario.classify_complete_path(row, [e[4] for e in chosen], available)
            item.update(status="RESOLVED", label=label["primary_outcome"],
                        volatility_expansion=label["volatility_expansion"],
                        outcome_available_at=available,
                        outcome_evidence=[{"seq": e[0], "event_hash": e[3],
                                           "bar_sha256": scenario.sha(e[4])} for e in chosen])
        result.append(item)
    return {"rows": result, "exclusions": dict(sorted(exclusions.items())), "cutoff": cutoff,
            "source": source, "prospective_commitment_verified": False,
            "source_authentication_verified": False, "economic_outcome_verified": False}

"""GTX 14.3: matched retrospective economic replay of frozen integrated hypotheses.

This is an offline comparison, not an execution adapter or a live signal.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from pathlib import Path

from scripts import agent_causal_data_intelligence as causal
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_report_publication as publication
from scripts import agent_evidence_gateway as gateway
from scripts import agent_integrated_decision_engine as decision
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as selection
from scripts.agent_comparative_backtesting import MAX_BYTES, MAX_OBSERVATIONS, MAX_TICKS, MAX_WORK, opportunity_value
from scripts.strategy_shadow_replay import STRATEGIES, prepare_replay, replay

MODEL = "GTX_INTEGRATED_ECONOMIC_REPLAY_V1"
INPUTS = ("observations", "ticks", "policy", "provenance")
ARMS = ("CONDITIONAL", "MARGINAL", "MOMENTUM_BASELINE", "ABSTENTION_BASELINE",
        "FIXED_LONG", "FIXED_SHORT", *STRATEGIES)
SIDES = {"LONG": 1, "SHORT": -1, "NO_TRADE": 0}
MAX_OUTPUT = 16 * 1024**2
MAX_ORIGINS = 2000


def request(raw, expected):
    if not isinstance(raw, bytes) or preserve.digest(raw) != expected:
        raise ValueError("retained economic request digest mismatch")
    obj = forward.parse(raw, causal.MAX_REQUEST)
    if (not isinstance(obj, dict) or set(obj) != {
            "schema", "source", "training_cutoff_utc", "evaluation_start_utc",
            "evaluation_end_utc", "preservation_manifest_sha256", "clock_id", "replay_sha256"}
            or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid integrated economic request")
    prob.source_contract(obj["source"])
    train, start, end = (obj[k] for k in ("training_cutoff_utc", "evaluation_start_utc", "evaluation_end_utc"))
    if (any(type(t) is not int for t in (train, start, end))
            or not 0 < train < start < end < 2**40
            or start < train+prob.EMBARGO or end-start > 90*86400):
        raise ValueError("invalid evaluation window or embargo")
    clock = obj["clock_id"]
    if not isinstance(clock, str) or not 0 < len(clock) <= 128 or clock != clock.strip():
        raise ValueError("invalid replay clock identity")
    pins = obj["replay_sha256"]
    if (not isinstance(pins, dict) or set(pins) != set(INPUTS)
            or any(not isinstance(v, str) or not gateway.HASH.fullmatch(v) for v in pins.values())):
        raise ValueError("exact retained replay digests required")
    causal.request(decision.cohort_request(obj, train))
    return obj


def replay_inputs(req, inputs):
    if set(inputs) != set(INPUTS):
        raise ValueError("incomplete replay inputs")
    for name in INPUTS:
        raw = inputs[name]
        if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
            raise ValueError("replay input byte budget exceeded")
        if preserve.digest(raw) != req["replay_sha256"][name]:
            raise ValueError("retained replay digest mismatch: "+name)
    provenance, policy, observations, duplicates, ticks = prepare_replay(*(inputs[k] for k in INPUTS))
    source = req["source"]
    offset = source["offset_seconds"]
    if (provenance["source_type"] not in ("demo", "synthetic")
            or provenance["server"] != source["server"]
            or provenance["clock_id"] != req["clock_id"]
            or {o.symbol for o in observations} != {source["symbol"]}
            or set(ticks) != {source["symbol"]}):
        raise ValueError("replay source or clock mismatch")
    if len(observations) > MAX_OBSERVATIONS or len(ticks[source["symbol"]]) > MAX_TICKS:
        raise ValueError("replay row budget exceeded")
    if (policy.window_start != req["evaluation_start_utc"]+offset
            or policy.window_end != req["evaluation_end_utc"]+offset):
        raise ValueError("replay window must exactly match evaluation window")
    if (any(not policy.window_start <= o.decision <= o.observed < policy.window_end for o in observations)
            or any(not policy.window_start*1000 <= t.time_ms < policy.window_end*1000
                   for t in ticks[source["symbol"]])):
        raise ValueError("replay evidence outside evaluation window")
    groups = defaultdict(dict)
    for obs in observations:
        groups[obs.decision][obs.strategy] = obs
    return provenance, policy, groups, ticks[source["symbol"]], duplicates


def freeze_opportunities(data, fitted, start, end):
    """No label, execution observation or tick enters candidate generation."""
    rows = []
    for feature in data["features"]:
        if not start <= feature["decision_at_utc"] < end:
            continue
        if feature["horizon_end_utc"] > end:
            continue
        alternatives = decision.candidates(feature, fitted)
        directions = {a["name"]: SIDES[a["hypothesis"]] for a in alternatives["alternatives"]}
        directions.update(FIXED_LONG=1, FIXED_SHORT=-1)
        rows.append({"row_id": feature["row_id"], "decision_at_utc": feature["decision_at_utc"],
                     "horizon_start_utc": feature["horizon_start_utc"],
                     "horizon_end_utc": feature["horizon_end_utc"],
                     "origin_contract_sha256": feature["origin_contract_sha256"],
                     "candidate_analysis_sha256": scenario.sha(alternatives),
                     "directions": directions})
    if len(rows) > MAX_ORIGINS:
        raise ValueError("economic opportunity budget exceeded")
    return rows


def signal_index(snapshot, source):
    """Index only unquarantined retained M15 bars for this exact source."""
    if snapshot["source"] != source or snapshot["status"] == "REVIEW_REQUIRED":
        raise ValueError("reference price snapshot source or conflict")
    indexed = {}
    for bar in snapshot["observed_closed_bars"]:
        if bar["symbol"] != source["symbol"] or bar["timeframe"] != "M15":
            continue
        key = bar["start_utc"]
        if key in indexed:
            raise ValueError("duplicate reference price bar")
        indexed[key] = bar
    return indexed


def boundary_inventory(rows, groups, offset):
    """Account for all parsed replay groups without treating extra scans as trades.

    Inputs come from the frozen opportunity generator and validated replay
    parser. The boundary key is in broker clock seconds; expose UTC separately.
    """
    expected = {}
    for row in rows:
        boundary = row["horizon_start_utc"]+offset
        if boundary in expected:
            raise ValueError("multiple frozen origins share a replay boundary")
        expected[boundary] = row["row_id"]
    matched = sorted(set(expected) & set(groups))
    missing = sorted(set(expected)-set(groups))
    unused = sorted(set(groups)-set(expected))

    def identity(boundary):
        return {"boundary_utc": boundary-offset,
                "replay_group_sha256": scenario.sha(
                    {arm: asdict(obs) for arm, obs in sorted(groups[boundary].items())})}

    result = {"schema": 1, "model": "GTX_ECONOMIC_REPLAY_BOUNDARY_INVENTORY_V1",
              "eligible_origins": len(expected), "retained_replay_groups": len(groups),
              "matched_groups": len(matched), "missing_groups": len(missing),
              "unused_groups": len(unused),
              "matched": [dict(identity(b), origin_event_sha256=expected[b]) for b in matched],
              "missing": [{"boundary_utc": b-offset, "origin_event_sha256": expected[b]} for b in missing],
              "unused": [identity(b) for b in unused],
              "match_fraction": len(matched)/len(expected) if expected else None,
              "market_completeness_verified": False, "economic_parity_verified": False,
              "new_order_authorized": False,
              "limitations": ["Boundary correspondence only; not quote quality, outcome or execution validation.",
                              "Unused groups may be legitimate scans outside selected nonoverlapping horizons.",
                              "No inference of unobserved market opportunities."]}
    result["report_sha256"] = scenario.sha(result)
    return result


def evaluate(rows, groups, ticks, policy, offset, references):
    """One next-boundary shared snapshot, identical cost policy for all arms."""
    if 2*len(rows)*len(ticks) > MAX_WORK:
        raise ValueError("economic replay work budget exceeded")
    times = [t.time_ms for t in ticks]
    ledger = []
    for frozen in rows:
        start = frozen["horizon_start_utc"]+offset
        end = frozen["horizon_end_utc"]+offset
        group = groups.get(start)
        directions = dict(frozen["directions"])
        values = dict.fromkeys(ARMS)
        statuses = dict.fromkeys(ARMS, "MISSING_SHADOW_BOUNDARY")
        outcomes = {}
        snapshot_sha = None
        reference = None
        if group is not None:
            if set(group) != set(STRATEGIES):
                raise ValueError("incomplete shadow opportunity")
            original = group[STRATEGIES[0]]
            snapshot_sha = scenario.sha(asdict(original))
            directions.update({arm: group[arm].direction for arm in STRATEGIES})
            expiry = original.observed+1+policy.entry_timeout_seconds+policy.hold_seconds+policy.max_tick_gap_seconds
            bar = references.get(original.signal-offset)
            if not frozen["decision_at_utc"]+offset < start <= original.observed < end or expiry >= end:
                statuses = dict.fromkeys(ARMS, "REPLAY_OUTSIDE_SCENARIO")
            elif not original.data_valid or not original.quote_valid:
                statuses = dict.fromkeys(ARMS, "INVALID_SHARED_SNAPSHOT")
            elif bar is None:
                statuses = dict.fromkeys(ARMS, "REFERENCE_PRICE_NOT_OBSERVED")
            else:
                reference = {"bar_sha256": scenario.sha(bar),
                             "start_utc": bar["start_utc"], "end_utc": bar["end_utc"],
                             "first_archived_at_utc": bar["first_archived_at_utc"],
                             "event_hash": bar["event_hash"],
                             "preserved_close": bar["values"]["close"],
                             "shadow_signal_close": original.context[0]}
                # Retrospective consistency check only. No inference of earlier
                # availability: the matching witness may be archived later.
                if (bar["end_utc"] != frozen["horizon_start_utc"]
                        or bar["values"]["close"] != original.context[0]):
                    statuses = dict.fromkeys(ARMS, "REFERENCE_PRICE_MISMATCH")
                else:
                    cache = {}
                    for arm in ARMS:
                        side = directions[arm]
                        if side not in cache:
                            candidate = replace(original, direction=side)
                            outcome = asdict(replay(candidate, ticks, times, policy))
                            value, status = opportunity_value(candidate, outcome, policy)
                            cache[side] = (value, status, outcome)
                        values[arm], statuses[arm], outcomes[arm] = cache[side]
        ledger.append({"row_id": frozen["row_id"], "decision_at_utc": frozen["decision_at_utc"],
                       "directions": directions, "snapshot_sha256": snapshot_sha,
                       "reference_price": reference, "net_r": values, "statuses": statuses, "outcomes": outcomes})
    return ledger


def summarize(ledger, cohort):
    common = [row for row in ledger if all(row["net_r"][a] is not None for a in ARMS)]
    resolved = {r["event_hash"]: r for r in decision.training_rows(cohort)}
    labeled = [resolved[row["row_id"]] for row in common if row["row_id"] in resolved]
    stats = prob.summary(labeled, prob.MIN_TEST, prob.MIN_TEST_CLASS)
    coverage = len(common)/len(ledger) if ledger else 0.
    trades = sum(r["statuses"]["CONDITIONAL"] == "RESOLVED_TRADE" for r in common)
    flags = []
    if not stats["passes_minimum"]:
        flags.append("INSUFFICIENT_MATCHED_HOLDOUT_SAMPLE")
    if coverage < selection.MIN_COVERAGE:
        flags.append("LOW_COMMON_REPLAY_COVERAGE")
    if trades < selection.MIN_TRADES:
        flags.append("INSUFFICIENT_CONDITIONAL_TRADES")
    metrics = {arm: {**selection.path_metrics([r["net_r"][arm] for r in common]),
                     "resolved_trades": sum(r["statuses"][arm] == "RESOLVED_TRADE" for r in common)}
               for arm in ARMS}
    means = {arm: metrics[arm]["mean_net_r"] for arm in ARMS}
    contrasts = {arm: means["CONDITIONAL"]-means[arm] if common else None
                 for arm in ARMS if arm != "CONDITIONAL"}
    return {"eligible": len(ledger), "common_complete": len(common), "coverage": coverage,
            "matched_labeled_sample": stats, "conditional_resolved_trades": trades,
            "review_flags": flags, "descriptive_metrics": metrics,
            "conditional_minus_reference_mean_r": contrasts,
            "status_counts": {arm: dict(sorted(Counter(r["statuses"][arm] for r in ledger).items()))
                              for arm in ARMS}}


def build(directories, raw, expected, inputs, *, include_boundary_inventory=False):
    req = request(raw, expected)
    provenance, policy, groups, ticks, duplicates = replay_inputs(req, inputs)
    train = causal.scenario_dataset(directories, decision.cohort_request(req, req["training_cutoff_utc"]))
    later = causal.scenario_dataset(directories, decision.cohort_request(req, req["evaluation_end_utc"]))
    frozen = decision.freeze_training(train, req)
    flags = decision.reconciliation_flags(train, later)
    if train["status"] == "REVIEW_REQUIRED" or later["status"] == "REVIEW_REQUIRED":
        flags.append("EVIDENCE_CONFLICT_REQUIRES_REVIEW")
    if frozen["fit"] is None:
        flags.append("INSUFFICIENT_FROZEN_TRAINING")
    opportunities = None
    ledger = None
    metrics = None
    snapshot = None
    if not flags:
        opportunities = freeze_opportunities(later, frozen["fit"], req["evaluation_start_utc"],
                                             req["evaluation_end_utc"])
        # Freeze the origin-only hypothesis ledger before any quote outcomes.
        snapshot = causal.build(directories, decision.cohort_request(req, req["evaluation_end_utc"]))
        if (snapshot["preserved_campaign_inputs"] != later["preserved_campaign_inputs"]
                or snapshot["archive_event_count"] != later["archive_event_count"]
                or snapshot["bar_witness_count"] != later["bar_witness_count"]):
            raise ValueError("reference snapshot and evaluation cohort mismatch")
        references = signal_index(snapshot, req["source"])
        ledger = evaluate(opportunities, groups, ticks, policy, req["source"]["offset_seconds"], references)
        metrics = summarize(ledger, later)
        flags.extend(metrics["review_flags"])
    result = {"schema": 1, "model": MODEL, "request_sha256": expected, "source": req["source"],
              "status": "DESCRIPTIVE_MATCHED_ECONOMIC_REPLAY" if not flags else "RESEARCH_REVIEW_REQUIRED",
              "review_flags": sorted(set(flags)), "frozen_model": frozen,
              "frozen_model_sha256": scenario.sha(frozen), "hypothesis_policy": decision.POLICY,
              "hypothesis_policy_sha256": scenario.sha(decision.POLICY),
              "training_cohort_sha256": train["report_sha256"], "evaluation_cohort_sha256": later["report_sha256"],
              "evaluation_start_utc": req["evaluation_start_utc"], "evaluation_end_utc": req["evaluation_end_utc"],
              "reference_snapshot_sha256": snapshot["report_sha256"] if snapshot is not None else None,
              "replay_input_sha256": req["replay_sha256"], "replay_policy": asdict(policy),
              "replay_provenance": provenance, "exact_duplicate_observations": duplicates,
              "execution_convention": "NEXT_M15_BOUNDARY_SHARED_SNAPSHOT_THEN_COST_AWARE_TICK_REPLAY",
              "frozen_hypotheses": opportunities, "frozen_hypotheses_sha256": scenario.sha(opportunities),
              "ledger": ledger, "ledger_sha256": scenario.sha(ledger), "comparison": metrics,
              "synthetic_source": provenance["source_type"] == "synthetic",
              "shadow_action": "NO_TRADE", "strategy_selected": None,
              "actual_account_pnl": None, "execution_evidence_verified": False,
              **forward.authority(),
              "limitations": ["Retrospective reconstruction, not a prospective commitment or formal holdout.",
                              "Bid/ask replay uses declared slippage, commission and financing assumptions; not fills.",
                              "Common-complete opportunity comparison can be subject to missing-data bias.",
                              "Exact signal-close consistency only; ATR, quote path and availability remain unattested.",
                              "Imported shadow arms are not the official EA OOS baseline.",
                              "No independent clock/source attestation, strategy promotion, orders or profitability claim."]}
    if include_boundary_inventory:
        result["boundary_inventory"] = (
            boundary_inventory(opportunities, groups, req["source"]["offset_seconds"])
            if opportunities is not None else None)
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("economic replay report exceeds output budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", action="append", required=True, type=Path)
    parser.add_argument("--expected-request-sha256", required=True)
    for key in ("request", "output", *INPUTS):
        parser.add_argument("--"+key, type=Path, required=True)
    parser.add_argument("--include-boundary-inventory", action="store_true",
                        help="include explicit matched, missing and unused replay boundaries")
    args = parser.parse_args()
    try:
        output = publication.output_path(
            args.output, [*args.bundle, args.request, *(getattr(args, k) for k in INPUTS)])
        raw = preserve.read(args.request, causal.MAX_REQUEST)
        inputs = {k: preserve.read(getattr(args, k), MAX_BYTES) for k in INPUTS}
        if args.include_boundary_inventory:
            result = build(args.bundle, raw, args.expected_request_sha256, inputs,
                           include_boundary_inventory=True)
        else:
            result = build(args.bundle, raw, args.expected_request_sha256, inputs)
        publication.publish_bytes(output, preserve.encoded(result), MAX_OUTPUT)
        print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Integrated economic replay rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

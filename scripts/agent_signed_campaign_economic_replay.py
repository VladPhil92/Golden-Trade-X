"""Bounded offline economic replay of signed observed campaign decisions.

A separately signed pre-window cost contract binds the exact replay policy.
No broker connection, actual P&L, independent timestamps or trading authority.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from scripts import agent_causal_data_intelligence as causal
from scripts import agent_campaign_capture_coverage as coverage
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_capture_session as session
from scripts import agent_independent_evidence_attestation as attest
from scripts import agent_integrated_campaign_reconciliation as reconcile
from scripts import agent_integrated_campaign_registration as campaign
from scripts import agent_integrated_decision_engine as decision
from scripts import agent_integrated_economic_replay as econ
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_report_publication as publication
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_SIGNED_CAMPAIGN_ECONOMIC_REPLAY_V1"
CONVENTION = "NEXT_M15_BOUNDARY_SHARED_SNAPSHOT_THEN_COST_AWARE_TICK_REPLAY"
MAX_CONTRACT = 16384
MAX_OUTPUT = 16*1024**2


def contract(raw, expected, req, campaign_sha, registration_raw):
    if not isinstance(raw, bytes) or preserve.digest(raw) != reconcile.digest(expected):
        raise ValueError("economic contract digest mismatch")
    obj = forward.parse(raw, MAX_CONTRACT)
    fields = {"schema", "campaign_request_sha256", "registration_sha256",
              "policy_sha256", "clock_id", "git_sha", "preset_sha256", "execution_convention"}
    if not isinstance(obj, dict) or type(obj.get("schema")) is not int or obj["schema"] not in (1, 2):
        raise ValueError("invalid economic contract binding")
    if obj["schema"] == 2:
        fields |= {"account_binding", "observation_magic"}
    if (set(obj) != fields
            or obj["campaign_request_sha256"] != campaign_sha
            or obj["registration_sha256"] != preserve.digest(registration_raw)
            or obj["execution_convention"] != CONVENTION):
        raise ValueError("invalid economic contract binding")
    for field in ("policy_sha256", "preset_sha256"):
        if not any(c != "0" for c in reconcile.digest(obj[field])):
            raise ValueError("placeholder economic digest")
    git = obj["git_sha"]
    clock = obj["clock_id"]
    if (not isinstance(git, str) or len(git) != 40
            or any(c not in "0123456789abcdef" for c in git) or git == "0"*40
            or not isinstance(clock, str) or not 0 < len(clock) <= 128 or clock != clock.strip()):
        raise ValueError("invalid economic build or clock identity")
    if obj["schema"] == 2:
        if not any(c != "0" for c in reconcile.digest(obj["account_binding"])):
            raise ValueError("placeholder account binding")
        magic = obj["observation_magic"]
        if type(magic) is not int or not 1 <= magic < 2**63:
            raise ValueError("invalid observation magic")
    # Reuse campaign window and source semantics; the registration bytes
    # themselves are reconstructed by reconcile.report, never trusted alone.
    if req["declared_source_type"] not in ("SYNTHETIC", "DEMO_SHADOW"):
        raise ValueError("unsupported campaign source type")
    return obj


def bind_replay(req, eval_req, declared, replay_raw, replay_sha, inputs):
    replay_req = econ.request(replay_raw, replay_sha)
    if (replay_req["source"] != req["source"]
            or replay_req["training_cutoff_utc"] != req["training_cutoff_utc"]
            or replay_req["evaluation_start_utc"] != req["window_start_utc"]
            or replay_req["evaluation_end_utc"] != req["window_end_utc"]
            or replay_req["preservation_manifest_sha256"] != eval_req["preservation_manifest_sha256"]
            or replay_req["clock_id"] != declared["clock_id"]
            or replay_req["replay_sha256"]["policy"] != declared["policy_sha256"]):
        raise ValueError("replay differs from registered economic scope")
    provenance, policy, groups, ticks, duplicates = econ.replay_inputs(replay_req, inputs)
    if (provenance["source_type"] != {"SYNTHETIC": "synthetic", "DEMO_SHADOW": "demo"}[req["declared_source_type"]]
            or provenance["git_sha"] != declared["git_sha"]
            or provenance["preset_sha256"] != declared["preset_sha256"]):
        raise ValueError("economic replay provenance differs from signed contract")
    if declared["schema"] == 2:
        for group in groups.values():
            for observation in group.values():
                if (session.binding(observation.server, observation.account) != declared["account_binding"]
                        or observation.magic != declared["observation_magic"]):
                    raise ValueError("economic observation identity differs from signed contract")
    return provenance, policy, groups, ticks, duplicates


def bound_opportunities(cohort, fit, req, ledger):
    """Internal join: each frozen candidate must match the reconstructed signed ledger."""
    rows = econ.freeze_opportunities(cohort, fit, req["window_start_utc"], req["window_end_utc"])
    if len(rows) != len(ledger):
        raise ValueError("economic opportunity denominator differs from observed cohort")
    for frozen, signed in zip(rows, ledger, strict=True):
        if (signed["origin_event_sha256"] != frozen["row_id"]
                or any(signed[k] != frozen[k] for k in
                       ("decision_at_utc", "horizon_start_utc", "horizon_end_utc", "origin_contract_sha256"))
                or signed["commitment_status"] != "SIGNED_REGISTERED_DECISION_SCREEN_PASS"
                or signed["candidate_parity"] is not True
                or signed["shadow_action"] != "NO_TRADE"
                or econ.SIDES.get(signed["research_hypothesis"]) != frozen["directions"]["CONDITIONAL"]):
            raise ValueError("economic opportunity differs from signed decision")
    return rows


def report(catalog, root, campaign_raw, campaign_sha, registration_raw, trust_raw,
           registration_receipts, evaluation_raw, evaluation_sha, index_raw,
           contract_raw, contract_sha, contract_receipts, replay_raw, replay_sha, inputs,
           *, schedule_evidence=None, include_boundary_inventory=False):
    req = campaign.request(campaign_raw, campaign_sha)
    eval_req = reconcile.evaluation_request(evaluation_raw, evaluation_sha, req,
                                             campaign_sha, registration_raw, index_raw)
    declared = contract(contract_raw, contract_sha, req, campaign_sha, registration_raw)
    schedule = preflight = None
    if schedule_evidence is not None:
        if declared["schema"] != 2:
            raise ValueError("schedule-linked economics requires contract schema 2")
        if not isinstance(schedule_evidence, tuple) or len(schedule_evidence) != 5:
            raise ValueError("complete original schedule evidence required")
        schedule_raw, schedule_sha, schedule_receipts, schedule_index, schedule_index_sha = schedule_evidence
        plan = coverage.plan(schedule_raw, schedule_sha, req, campaign_sha)
        if plan["account_binding"] != declared["account_binding"]:
            raise ValueError("signed schedule and economic account binding differ")
        preflight = coverage.preflight_schedule(campaign_raw, campaign_sha, schedule_raw, schedule_sha)
        schedule = coverage.report(catalog, campaign_raw, campaign_sha, schedule_raw, schedule_sha,
                                   trust_raw, schedule_receipts, schedule_index, schedule_index_sha)
    provenance, policy, groups, ticks, duplicates = bind_replay(req, eval_req, declared,
                                                               replay_raw, replay_sha, inputs)
    predictive = reconcile.report(catalog, root, campaign_raw, campaign_sha, registration_raw, trust_raw,
                                  registration_receipts, evaluation_raw, evaluation_sha, index_raw)
    reg = forward.parse(registration_raw, campaign.MAX_OUTPUT)
    receipts = campaign.signed_window(contract_raw, trust_raw, req["trust_policy_sha256"],
                                      contract_receipts, reg["claimed_not_before_utc"], req["window_start_utc"])
    flags = list(predictive["summary"]["review_flags"])
    if not receipts["declared_quorum_met"]:
        flags.append("PRE_WINDOW_ECONOMIC_POLICY_SIGNATURE_QUORUM_MISSING")
    if not predictive["summary"]["predictive_screen_scored"]:
        flags.append("PREDICTIVE_CAMPAIGN_SCREEN_BLOCKED")
    lineage = None
    if schedule is not None:
        lineage = coverage._linked_from_verified(catalog, req, eval_req, campaign_sha, evaluation_sha,
                                                 schedule, predictive)
        flags.extend(preflight["review_flags"])
        flags.extend(lineage["review_flags"])
        if lineage["status"] != "DECLARED_SCHEDULE_ORIGIN_SCREEN_PASS" or preflight["review_flags"]:
            flags.append("DECLARED_SCHEDULE_ECONOMIC_SCREEN_BLOCKED")
    observed = predictive["ledger"]
    opportunities = None
    comparison = None
    snapshot = None
    ledger = [{"row_id": r["origin_event_sha256"], "decision_at_utc": r["decision_at_utc"],
               "commitment_status": r["commitment_status"], "research_hypothesis": r["research_hypothesis"],
               "net_r": dict.fromkeys(econ.ARMS),
               "statuses": dict.fromkeys(econ.ARMS, "CAMPAIGN_OR_POLICY_SCREEN_BLOCKED")} for r in observed]
    if not flags:
        # Same pins and fixed cutoff, not a fresh fit on evaluation data.
        dirs = [reconcile.bundle(catalog, pin) for pin in eval_req["preservation_manifest_sha256"]]
        raw = decision.cohort_request(eval_req, req["window_end_utc"])
        cohort = causal.scenario_dataset(dirs, raw)
        if cohort["report_sha256"] != predictive["evaluation_cohort_sha256"]:
            raise ValueError("economic cohort differs from reconstructed campaign")
        opportunities = bound_opportunities(cohort, reg["frozen_model"]["fit"], req, observed)
        snapshot = causal.build(dirs, raw)
        if (snapshot["preserved_campaign_inputs"] != cohort["preserved_campaign_inputs"]
                or snapshot["archive_event_count"] != cohort["archive_event_count"]
                or snapshot["bar_witness_count"] != cohort["bar_witness_count"]):
            raise ValueError("economic reference snapshot differs from campaign cohort")
        ledger = econ.evaluate(opportunities, groups, ticks, policy, req["source"]["offset_seconds"],
                               econ.signal_index(snapshot, req["source"]))
        for row, signed in zip(ledger, observed, strict=True):
            row.update(commitment_status=signed["commitment_status"],
                       research_hypothesis=signed["research_hypothesis"],
                       envelope_sha256=signed["envelope_sha256"])
        diagnostics = econ.summarize(ledger, cohort)
        flags.extend(diagnostics["review_flags"])
        # Do not expose an apparently favorable aggregate on a blocked screen.
        comparison = diagnostics if not flags else {
            k: v for k, v in diagnostics.items()
            if k not in ("descriptive_metrics", "conditional_minus_reference_mean_r")}
    result = {"schema": 1, "model": MODEL, "source": req["source"],
              "status": "SIGNED_OBSERVED_ECONOMIC_SCREEN_SCORED" if not flags else "ECONOMIC_CAMPAIGN_REVIEW_REQUIRED",
              "campaign_request_sha256": campaign_sha,
              "registration_sha256": preserve.digest(registration_raw),
              "economic_contract_sha256": contract_sha,
              "economic_policy_signature_screen": receipts,
              "evaluation_request_sha256": evaluation_sha, "replay_request_sha256": replay_sha,
              "predictive_report_sha256": predictive["report_sha256"],
              "frozen_model_sha256": predictive["frozen_model_sha256"],
              "decision_policy_sha256": predictive["decision_policy_sha256"],
              "evaluation_cohort_sha256": predictive["evaluation_cohort_sha256"],
              "reference_snapshot_sha256": snapshot["report_sha256"] if snapshot is not None else None,
              "replay_provenance": provenance, "exact_duplicate_observations": duplicates,
              "execution_convention": CONVENTION, "observed_eligible_origins": len(observed),
              "signed_commitments": predictive["summary"]["signed_commitments"],
              "ledger": ledger, "ledger_sha256": scenario.sha(ledger),
              "frozen_hypotheses_sha256": scenario.sha(opportunities),
              "comparison": comparison, "review_flags": sorted(set(flags)),
              "economic_parity_verified": False, "preregistration_verified": False,
              "campaign_completeness_verified": False, "witness_independence_verified": False,
              "capture_schedule_reconciled": False, "official_ea_baseline_verified": False,
              "actual_account_pnl": None, "shadow_action": "NO_TRADE", "campaign_start_authorized": False,
              **forward.authority(),
              "limitations": ["Signed pre-window policy claims do not establish trusted time or independent witness identity.",
                              "Retained replay has hypothetical costs, not broker fills or account P&L.",
                              "Only observed nonoverlapping opportunities; declared capture coverage remains separate.",
                              "Common-complete comparison is susceptible to missing-data bias; no official EA baseline.",
                              "No financial approval, G2 promotion or order authorization."]}
    # V1 remains unchanged; V2 identity matching is not authentication.
    if declared["schema"] == 2:
        result["economic_contract_schema"] = 2
        result["observation_identity"] = {
            "account_binding": declared["account_binding"],
            "magic": declared["observation_magic"],
            "declared_identity_matched": True,
            "account_authentication_verified": False}
    if lineage is not None:
        # Keep compact digest-bound diagnostics; the full slot ledger can
        # be reproduced by the existing linked coverage command.
        result["declared_schedule_screen"] = {
            "schedule_sha256": schedule["schedule_sha256"],
            "schedule_index_sha256": schedule["index_sha256"],
            "coverage_report_sha256": schedule["report_sha256"],
            "lineage_report_sha256": lineage["report_sha256"],
            "preflight_report_sha256": preflight["report_sha256"],
            "account_binding": declared["account_binding"], "declared_account_identity_matched": True,
            "declared_schedule_signature_quorum_met": schedule["signature_screen"]["declared_quorum_met"],
            "status": lineage["status"],
            "planned_slots": lineage["planned_slots"],
            "recorded_capture_slots": lineage["recorded_capture_slots"],
            "matched_observed_origins": lineage["matched_observed_origins"],
            "maximum_nonoverlapping_scheduled_origins": preflight["maximum_nonoverlapping_scheduled_origins"],
            "unscheduled_archive_count": len(lineage["unscheduled_archive_sha256"]),
            "unscheduled_observed_origin_count": len(lineage["unscheduled_observed_origin_sha256"]),
            "review_flags": sorted(set(lineage["review_flags"] + preflight["review_flags"])),
            "joint_schedule_economic_contract_attested": False,
            "complete_market_coverage_verified": False}
        result["limitations"][2] = ("Declared schedule and observed origins reconciled locally; "
                                    "no full market coverage or independent account authentication.")
    if include_boundary_inventory:
        # Account for every observed eligible origin even if predictive,
        # schedule or economic gates prevent evaluating returns. The inventory
        # is correspondence only, never an assertion of trade eligibility.
        boundary_rows = [{"row_id": row["origin_event_sha256"],
                          "horizon_start_utc": row["horizon_start_utc"]} for row in observed]
        result["boundary_inventory"] = econ.boundary_inventory(
            boundary_rows, groups, req["source"]["offset_seconds"])
        # Inventory the original-evidence reconstructed observed denominator,
        # even if commitments or policy screens block any economic scoring.
        # Reuse the existing deterministic replay inventory; no new selection.
        boundaries = [{"row_id": row["origin_event_sha256"],
                       "horizon_start_utc": row["horizon_start_utc"]}
                      for row in observed]
        inventory = econ.boundary_inventory(boundaries, groups, req["source"]["offset_seconds"])
        result["observed_boundary_inventory"] = {
            "predictive_report_sha256": predictive["report_sha256"],
            "replay_request_sha256": replay_sha,
            "economic_scoring_blocked": bool(flags),
            "inventory": inventory,
            "quote_quality_verified": False,
            "new_order_authorized": False,
        }
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("signed economic report exceeds output budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    names = ("bundle-root", "commitment-root", "campaign", "registration", "trust-policy",
             "registration-receipts", "evaluation", "index", "economic-contract", "economic-receipts",
             "replay-request", *econ.INPUTS, "output")
    for name in names:
        parser.add_argument("--"+name, type=Path, required=True)
    for name in ("campaign", "evaluation", "economic-contract", "replay-request"):
        parser.add_argument("--expected-"+name+"-sha256", required=True)
    schedule_names = ("schedule", "schedule-receipts", "schedule-index")
    for name in schedule_names:
        parser.add_argument("--"+name, type=Path)
    parser.add_argument("--expected-schedule-sha256")
    parser.add_argument("--expected-schedule-index-sha256")
    parser.add_argument("--include-boundary-inventory", action="store_true",
                        help="account for matched, missing and unused replay boundaries")
                        help="account for observed campaign boundaries even when scoring is blocked")
    args = parser.parse_args()
    try:
        optional = [getattr(args, n.replace("-", "_")) for n in schedule_names]
        supplied = [*optional, args.expected_schedule_sha256, args.expected_schedule_index_sha256]
        enabled = any(value is not None for value in supplied)
        if enabled and any(value is None for value in supplied):
            raise ValueError("all schedule evidence arguments required together")
        out = publication.output_path(args.output, [
            *[getattr(args, n.replace("-", "_")) for n in names if n != "output"],
            *[p for p in optional if p is not None]])
        schedule_evidence = None
        if enabled:
            schedule_evidence = (preserve.read(args.schedule, coverage.MAX_PLAN),
                                 args.expected_schedule_sha256,
                                 preserve.read(args.schedule_receipts, attest.MAX_RECEIPTS),
                                 preserve.read(args.schedule_index, coverage.MAX_INDEX),
                                 args.expected_schedule_index_sha256)
        result = report(reconcile.DirectoryCatalog(args.bundle_root), args.commitment_root,
                        preserve.read(args.campaign, causal.MAX_REQUEST), args.expected_campaign_sha256,
                        preserve.read(args.registration, campaign.MAX_OUTPUT),
                        preserve.read(args.trust_policy, attest.MAX_POLICY),
                        preserve.read(args.registration_receipts, attest.MAX_RECEIPTS),
                        preserve.read(args.evaluation, causal.MAX_REQUEST), args.expected_evaluation_sha256,
                        preserve.read(args.index, reconcile.MAX_INDEX),
                        preserve.read(args.economic_contract, MAX_CONTRACT), args.expected_economic_contract_sha256,
                        preserve.read(args.economic_receipts, attest.MAX_RECEIPTS),
                        preserve.read(args.replay_request, causal.MAX_REQUEST), args.expected_replay_request_sha256,
                        {k: preserve.read(getattr(args, k), econ.MAX_BYTES) for k in econ.INPUTS},
                        schedule_evidence=schedule_evidence,
                        include_boundary_inventory=args.include_boundary_inventory)
        publication.publish_bytes(out, preserve.encoded(result), MAX_OUTPUT)
        print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Signed economic campaign rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

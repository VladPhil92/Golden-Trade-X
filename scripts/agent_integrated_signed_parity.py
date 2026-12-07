"""Offline exact decision reconstruction and signed pre-horizon receipt parity.

No creation of signatures, scheduling, trading, or independent clock attestation.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_independent_evidence_attestation as attest
from scripts import agent_integrated_decision_engine as decision
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_INTEGRATED_SIGNED_DECISION_PARITY_V1"
MAX_OUTPUT = 512 * 1024


def manifest_times(directories, req):
    """Pins are verified again by the decision engine from original bundles."""
    if len(directories) != len(req["preservation_manifest_sha256"]):
        raise ValueError("bundle count differs from retained pins")
    seen = set()
    rows = []
    for directory in directories:
        raw = preserve.read(Path(directory)/preserve.MANIFEST, preserve.MAX_MANIFEST)
        pin = preserve.digest(raw)
        if pin in seen or pin not in req["preservation_manifest_sha256"]:
            raise ValueError("unexpected or duplicate preservation pin")
        seen.add(pin)
        obj = forward.parse(raw, preserve.MAX_MANIFEST)
        cutoff = attest.timestamp(obj["summary"]["cutoff_utc"])
        created = attest.timestamp(obj["created_at_utc_local_clock"])
        if not cutoff <= created:
            raise ValueError("preservation creation precedes checkpoint")
        if cutoff > req["decision_at_utc"]:
            raise ValueError("future checkpoint in claimed decision inputs")
        rows.append({"manifest_sha256": pin, "checkpoint_utc": cutoff,
                     "claimed_created_at_utc": created})
    return sorted(rows, key=lambda row: row["manifest_sha256"])


def report(directories, request_raw, expected_request, artifact, policy_raw, expected_policy, receipts_raw):
    req = decision.request(request_raw, expected_request)
    if not isinstance(artifact, bytes) or not 0 < len(artifact) <= decision.MAX_OUTPUT:
        raise ValueError("decision artifact outside byte budget")
    times = manifest_times(directories, req)
    rebuilt = decision.build(directories, request_raw, expected_request)
    if artifact != preserve.encoded(rebuilt):
        raise ValueError("integrated decision artifact does not reproduce exact bytes")
    if any(rebuilt.get(key) is not False for key in forward.authority()):
        raise ValueError("unexpected decision authority")
    origin = rebuilt["origin"]
    if origin is None:
        raise ValueError("no exact eligible origin for pre-horizon receipt interval")
    decision_at = attest.timestamp(rebuilt["decision_at_utc"])
    horizon_start = attest.timestamp(origin["horizon_start_utc"])
    if not decision_at < horizon_start < attest.timestamp(origin["horizon_end_utc"]):
        raise ValueError("invalid integrated decision horizon")
    not_before = max(decision_at, *(r["claimed_created_at_utc"] for r in times))
    signed = attest.report(artifact, "GENERIC_ARTIFACT", policy_raw, expected_policy, receipts_raw)
    witnesses = []
    for witness in signed["witnesses"]:
        flags = list(witness["review_flags"])
        if not not_before <= witness["claimed_received_at_utc"] < horizon_start:
            flags.append("CLAIMED_TIME_OUTSIDE_INTEGRATED_DECISION_INTERVAL")
        witnesses.append(dict(witness, review_flags=flags, eligible_for_declared_quorum=not flags))
    count = sum(w["eligible_for_declared_quorum"] for w in witnesses)
    quorum = count >= signed["required_witnesses"]
    flags = []
    if not_before >= horizon_start:
        flags.append("NO_PRE_HORIZON_PUBLICATION_INTERVAL")
    if not quorum:
        flags.append("INSUFFICIENT_PRE_HORIZON_SIGNATURE_QUORUM")
    if rebuilt["status"] != "RESEARCH_HYPOTHESIS_AVAILABLE":
        flags.append("RECONSTRUCTED_RESEARCH_ABSTENTION")
    result = {"schema": 1, "model": MODEL,
              "status": "RECONSTRUCTED_SIGNED_DECISION_PARITY" if quorum else "REVIEW_REQUIRED",
              "request_sha256": expected_request, "decision_artifact_sha256": preserve.digest(artifact),
              "decision_report_sha256": rebuilt["report_sha256"], "source": req["source"],
              "frozen_model_sha256": rebuilt["frozen_model_sha256"],
              "decision_policy_sha256": rebuilt["policy_sha256"],
              "origin_event_sha256": origin["row_id"],
              "decision_at_utc": decision_at, "horizon_start_utc": horizon_start,
              "horizon_end_utc": origin["horizon_end_utc"],
              "claimed_not_before_utc": not_before,
              "preservation_time_claims": times,
              "research_hypothesis": rebuilt["research_hypothesis"],
              "shadow_action": "NO_TRADE", "decision_reason_codes": rebuilt["reason_codes"],
              "exact_decision_reproduction_verified": True,
              "trust_policy_sha256": expected_policy,
              "receipt_verification_sha256": signed["report_sha256"],
              "receipt_list_sha256": signed["receipt_list_sha256"],
              "required_witnesses": signed["required_witnesses"],
              "eligible_witnesses": count, "declared_pre_horizon_signature_quorum_met": quorum,
              "witnesses": witnesses, "review_flags": flags,
              "witness_independence_verified": False, "campaign_completeness_verified": False,
              "preregistration_verified": False, "economic_parity_verified": False,
              **forward.authority(),
              "limitations": ["Exact-byte reconstruction of one decision, not a registered campaign.",
                              "Receipt times and preservation creation times are assertions, not trusted timestamps.",
                              "Generic signed receipts are checked against the reconstructed horizon locally.",
                              "No evidence of independent key control, source authenticity, execution or profitability.",
                              "Research hypothesis and abstention do not authorize a shadow or broker order."]}
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("parity report exceeds byte budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, action="append", required=True)
    for name in ("request", "decision", "trust-policy", "receipts", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--expected-request-sha256", required=True)
    parser.add_argument("--expected-policy-sha256", required=True)
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        if any(p.resolve() == output or p.resolve() in output.parents
               for p in [*args.bundle, args.request, args.decision, args.trust_policy, args.receipts]):
            raise ValueError("output must be outside retained inputs")
        result = report(args.bundle, preserve.read(args.request, decision.MAX_REQUEST),
                        args.expected_request_sha256, preserve.read(args.decision, decision.MAX_OUTPUT),
                        preserve.read(args.trust_policy, attest.MAX_POLICY), args.expected_policy_sha256,
                        preserve.read(args.receipts, attest.MAX_RECEIPTS))
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Integrated signed parity rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

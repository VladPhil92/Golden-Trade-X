"""GTX 14.3: fixed-model campaign registration and signed decision envelope.

Offline reconstruction and signature verification only. No campaign activation.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from scripts import agent_causal_data_intelligence as causal
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_report_publication as publication
from scripts import agent_evidence_gateway as gateway
from scripts import agent_independent_evidence_attestation as attest
from scripts import agent_integrated_decision_engine as decision
from scripts import agent_integrated_signed_parity as parity
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_INTEGRATED_CAMPAIGN_REGISTRATION_V1"
ENVELOPE = "GTX_INTEGRATED_CAMPAIGN_DECISION_V1"
MAX_OUTPUT = 2*1024**2
DAY = 86400


def request(raw, expected):
    if not isinstance(raw, bytes) or preserve.digest(raw) != expected:
        raise ValueError("retained campaign request digest mismatch")
    obj = forward.parse(raw, causal.MAX_REQUEST)
    if (not isinstance(obj, dict) or set(obj) != {
            "schema", "source", "declared_source_type", "training_cutoff_utc",
            "window_start_utc", "window_end_utc", "preservation_manifest_sha256",
            "trust_policy_sha256"} or type(obj["schema"]) is not int or obj["schema"] != 1
            or obj["declared_source_type"] not in ("DEMO_SHADOW", "SYNTHETIC")):
        raise ValueError("invalid integrated campaign request")
    prob.source_contract(obj["source"])
    train, start, end = (attest.timestamp(obj[k]) for k in
                         ("training_cutoff_utc", "window_start_utc", "window_end_utc"))
    if start < train+prob.EMBARGO or not 7*DAY <= end-start <= 90*DAY:
        raise ValueError("invalid campaign window or embargo")
    pin = obj["trust_policy_sha256"]
    if not isinstance(pin, str) or not gateway.HASH.fullmatch(pin):
        raise ValueError("invalid trust policy digest")
    causal.request(decision.cohort_request(obj, train))
    return obj


def window_feasibility(req):
    """Necessary time geometry only, not a guarantee of sample sufficiency."""
    start, end = req["window_start_utc"], req["window_end_utc"]
    horizon = scenario.HORIZON_BARS * scenario.PERIOD
    # The horizon begins at the next strict quarter-hour boundary.
    latest = ((end-horizon)//scenario.PERIOD)*scenario.PERIOD-1
    span = max(0, latest-start)
    return {"window_seconds": end-start, "latest_possible_decision_utc": latest,
            "maximum_possible_decision_span_seconds": span,
            "required_decision_span_seconds": prob.MIN_SPAN,
            "minimum_span_feasible": latest >= start+prob.MIN_SPAN,
            "sample_sufficiency_guaranteed": False}


def preflight_window(raw, expected):
    """Evaluate a digest-bound proposal without reading market evidence."""
    req = request(raw, expected)
    geometry = window_feasibility(req)
    earliest_end = ((req["window_start_utc"]+prob.MIN_SPAN)//scenario.PERIOD+1)*scenario.PERIOD
    earliest_end += scenario.HORIZON_BARS*scenario.PERIOD
    feasible = geometry["minimum_span_feasible"]
    result = {"schema": 1, "model": "GTX_CAMPAIGN_WINDOW_PREFLIGHT_V1",
              "request_sha256": expected,
              "status": "WINDOW_GEOMETRY_FEASIBLE" if feasible else "WINDOW_GEOMETRY_BLOCKED",
              "window_feasibility": geometry,
              "earliest_feasible_window_end_utc": earliest_end,
              "additional_window_seconds_required": max(0, earliest_end-req["window_end_utc"]),
              "minimum_test_observations": prob.MIN_TEST,
              "minimum_test_per_class": prob.MIN_TEST_CLASS,
              "campaign_start_authorized": False, **forward.authority()}
    result["report_sha256"] = scenario.sha(result)
    return result


def registration(directories, raw, expected):
    req = request(raw, expected)
    cutoff = req["training_cutoff_utc"]
    times = parity.manifest_times(directories, dict(req, decision_at_utc=cutoff))
    not_before = max(cutoff, *(r["claimed_created_at_utc"] for r in times))
    if not_before >= req["window_start_utc"]:
        raise ValueError("no pre-window registration interval")
    train = causal.scenario_dataset(directories, decision.cohort_request(req, cutoff))
    frozen = decision.freeze_training(train, req)
    result = {"schema": 1, "model": MODEL, "request": req, "request_sha256": expected,
              "status": "LOCAL_INTEGRATED_MODEL_FROZEN" if frozen["fit"] is not None
              else "INSUFFICIENT_OR_CONFLICTING_TRAINING",
              "claimed_not_before_utc": not_before, "preservation_time_claims": times,
              "training_cohort_sha256": train["report_sha256"], "frozen_model": frozen,
              "frozen_model_sha256": scenario.sha(frozen),
              "decision_policy_sha256": scenario.sha(decision.POLICY),
              "campaign_policy": {"eligibility": "ALL_NONOVERLAPPING_OBSERVED_ORIGINS_FULLY_INSIDE_WINDOW",
                                  "require_all_observed_commitments": True,
                                  "require_all_labels_resolved": True,
                                  "sample_floor": prob.policy(),
                                  "economic_policy_approved": False},
              "campaign_start_authorized": False, **forward.authority()}
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("registration output exceeds budget")
    return result


def signed_window(artifact, policy_raw, policy_sha, receipt_raw, start, end):
    signed = attest.report(artifact, "GENERIC_ARTIFACT", policy_raw, policy_sha, receipt_raw)
    witnesses = []
    for witness in signed["witnesses"]:
        flags = list(witness["review_flags"])
        if not start <= witness["claimed_received_at_utc"] < end:
            flags.append("CLAIMED_TIME_OUTSIDE_CAMPAIGN_INTERVAL")
        witnesses.append(dict(witness, review_flags=flags, eligible_for_declared_quorum=not flags))
    count = sum(w["eligible_for_declared_quorum"] for w in witnesses)
    return {"receipt_verification_sha256": signed["report_sha256"],
            "receipt_list_sha256": signed["receipt_list_sha256"], "witnesses": witnesses,
            "eligible_witnesses": count, "required_witnesses": signed["required_witnesses"],
            "declared_quorum_met": count >= signed["required_witnesses"]}


def verify_registration(directories, raw, expected, artifact, policy_raw, receipts_raw):
    reg = registration(directories, raw, expected)
    if artifact != preserve.encoded(reg):
        raise ValueError("registration artifact does not reproduce")
    req = reg["request"]
    signed = signed_window(artifact, policy_raw, req["trust_policy_sha256"], receipts_raw,
                           reg["claimed_not_before_utc"], req["window_start_utc"])
    eligible = reg["status"] == "LOCAL_INTEGRATED_MODEL_FROZEN" and signed["declared_quorum_met"]
    result = {"schema": 1, "model": MODEL, "registration_sha256": preserve.digest(artifact),
              "status": "REGISTERED_MODEL_SIGNATURE_SCREEN_PASS" if eligible else "REGISTRATION_BLOCKED",
              "frozen_model_sha256": reg["frozen_model_sha256"],
              "decision_policy_sha256": reg["decision_policy_sha256"], "signature_screen": signed,
              "preregistration_verified": False, "witness_independence_verified": False,
              "campaign_start_authorized": False, **forward.authority()}
    result["report_sha256"] = scenario.sha(result)
    return result


def project_registered_training(train, req):
    """Remove only redundant snapshot memberships, never change an event or label.

    Every retained origin and outcome witness must still have an original
    registered manifest pin. All other fields and row order are preserved.
    """
    registered = set(req["preservation_manifest_sha256"])

    def retained(pins):
        original = sorted(registered.intersection(pins))
        if not original:
            raise ValueError("training witness absent from registered preservation")
        return original

    features = [dict(row, origin_manifest_sha256=retained(row["origin_manifest_sha256"]))
                for row in train["features"]]
    labels = [dict(row, outcome_evidence=[
        dict(witness, preservation_manifest_sha256=retained(witness["preservation_manifest_sha256"]))
        for witness in row["outcome_evidence"]]) for row in train["labels"]]
    return dict(train, features=features, labels=labels,
                features_sha256=scenario.sha(features), labels_sha256=scenario.sha(labels))


def bind_registered_model(screen, req, decision_dirs, decision_req, artifact, rebuilt):
    if rebuilt["decision_policy_sha256"] != screen["decision_policy_sha256"]:
        raise ValueError("registered decision policy identity changed")
    if rebuilt["frozen_model_sha256"] == screen["frozen_model_sha256"]:
        return "EXACT_MODEL_DIGEST"
    # New snapshots may repeat the exact earlier journal prefix. Reconstruct
    # the actual training cut; compare its byte-bound model to the decision
    # and then restrict only witness membership to the registered pins.
    report = forward.parse(artifact, decision.MAX_OUTPUT)
    train = causal.scenario_dataset(
        decision_dirs, decision.cohort_request(decision_req, req["training_cutoff_utc"]))
    if (train["report_sha256"] != report["training_cohort_sha256"]
            or scenario.sha(decision.freeze_training(train, decision_req)) != rebuilt["frozen_model_sha256"]):
        raise ValueError("decision training evidence changed during reconstruction")
    projected = project_registered_training(train, req)
    if scenario.sha(decision.freeze_training(projected, req)) != screen["frozen_model_sha256"]:
        raise ValueError("registered model identity changed")
    return "REGISTERED_PINS_PROJECTED"


class _VerifiedRegistration:
    """One invocation's verified, byte-bound registration.

    No persistent cache or caller-supplied PASS artifact. Construction
    always reconstructs the original registered training and checks its
    receipts. Each commitment independently reconstructs its exact
    decision inputs and validates its envelope and signatures.
    """
    def __init__(self, training_dirs, campaign_raw, campaign_sha, registration_raw, policy_raw,
                 registration_receipts):
        self._screen = verify_registration(training_dirs, campaign_raw, campaign_sha, registration_raw,
                                           policy_raw, registration_receipts)
        self._req = request(campaign_raw, campaign_sha)
        self._campaign_sha = campaign_sha
        self._policy_raw = policy_raw

    @property
    def registration_report(self):
        # The report is returned by value, so a caller cannot mutate the
        # context's internally verified registration state.
        return forward.parse(preserve.encoded(self._screen), MAX_OUTPUT)

    def commitment(self, decision_dirs, decision_raw, decision_sha, artifact):
        screen, req = self._screen, self._req
        campaign_sha, policy_raw = self._campaign_sha, self._policy_raw
        if screen["status"] != "REGISTERED_MODEL_SIGNATURE_SCREEN_PASS":
            raise ValueError("registered model signature screen blocked")
        decision_req = decision.request(decision_raw, decision_sha)
        if (decision_req["source"] != req["source"]
                or decision_req["training_cutoff_utc"] != req["training_cutoff_utc"]
                or not set(req["preservation_manifest_sha256"]) <= set(decision_req["preservation_manifest_sha256"])):
            raise ValueError("decision source, cutoff or training pins differ from registration")
        # Reuse exact-byte reconstruction and publication bounds. No signatures on
        # the naked decision are required here: the separately signed envelope
        # binds the exact decision digest and registration digest together.
        rebuilt = parity.report(decision_dirs, decision_raw, decision_sha, artifact, policy_raw,
                                req["trust_policy_sha256"], b"[]")
        binding = bind_registered_model(screen, req, decision_dirs, decision_req, artifact, rebuilt)
        if not (req["window_start_utc"] <= rebuilt["decision_at_utc"]
                < rebuilt["horizon_start_utc"] < rebuilt["horizon_end_utc"] <= req["window_end_utc"]):
            raise ValueError("decision outside registered campaign window")
        if rebuilt["claimed_not_before_utc"] >= rebuilt["horizon_start_utc"]:
            raise ValueError("no pre-horizon commitment interval")
        result = {"schema": 1, "model": ENVELOPE, "registration_sha256": screen["registration_sha256"],
                  "campaign_request_sha256": campaign_sha, "decision_artifact_sha256": preserve.digest(artifact),
                  "decision_request_sha256": decision_sha, "decision_report_sha256": rebuilt["decision_report_sha256"],
                  "source": dict(req["source"]), "frozen_model_sha256": screen["frozen_model_sha256"],
                  "decision_frozen_model_sha256": rebuilt["frozen_model_sha256"], "training_model_binding": binding,
                  "decision_policy_sha256": rebuilt["decision_policy_sha256"],
                  "origin_event_sha256": rebuilt["origin_event_sha256"],
                  "decision_at_utc": rebuilt["decision_at_utc"], "horizon_start_utc": rebuilt["horizon_start_utc"],
                  "horizon_end_utc": rebuilt["horizon_end_utc"], "claimed_not_before_utc": rebuilt["claimed_not_before_utc"],
                  "research_hypothesis": rebuilt["research_hypothesis"], "decision_reason_codes": rebuilt["decision_reason_codes"],
                  "shadow_action": "NO_TRADE", "campaign_start_authorized": False, **forward.authority()}
        return result

    def verify(self, decision_dirs, decision_raw, decision_sha, artifact, envelope_raw, envelope_receipts):
        envelope = self.commitment(decision_dirs, decision_raw, decision_sha, artifact)
        req, policy_raw = self._req, self._policy_raw
        if envelope_raw != preserve.encoded(envelope):
            raise ValueError("campaign decision envelope does not reproduce")
        signed = signed_window(envelope_raw, policy_raw, req["trust_policy_sha256"], envelope_receipts,
                               envelope["claimed_not_before_utc"], envelope["horizon_start_utc"])
        result = {"schema": 1, "model": ENVELOPE, "status": "SIGNED_REGISTERED_DECISION_SCREEN_PASS"
                  if signed["declared_quorum_met"] else "COMMITMENT_BLOCKED",
                  "envelope_sha256": preserve.digest(envelope_raw), "envelope": envelope,
                  "signature_screen": signed, "exact_registered_model_reproduced": True,
                  "preregistration_verified": False, "witness_independence_verified": False,
                  "campaign_completeness_verified": False, "economic_parity_verified": False,
                  "campaign_start_authorized": False, **forward.authority()}
        result["report_sha256"] = scenario.sha(result)
        if len(preserve.encoded(result)) > MAX_OUTPUT:
            raise ValueError("commitment verification output exceeds budget")
        return result


def commitment(training_dirs, campaign_raw, campaign_sha, registration_raw, policy_raw,
               registration_receipts, decision_dirs, decision_raw, decision_sha, artifact):
    """Rebuild an unsigned envelope bound to the registered model and exact decision."""
    context = _VerifiedRegistration(training_dirs, campaign_raw, campaign_sha, registration_raw,
                                    policy_raw, registration_receipts)
    return context.commitment(decision_dirs, decision_raw, decision_sha, artifact)


def verify_commitment(training_dirs, campaign_raw, campaign_sha, registration_raw, policy_raw,
                      registration_receipts, decision_dirs, decision_raw, decision_sha, artifact,
                      envelope_raw, envelope_receipts):
    context = _VerifiedRegistration(training_dirs, campaign_raw, campaign_sha, registration_raw,
                                    policy_raw, registration_receipts)
    return context.verify(decision_dirs, decision_raw, decision_sha, artifact,
                          envelope_raw, envelope_receipts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check-window", "register", "verify-registration", "prepare-commitment", "verify-commitment"))
    parser.add_argument("--training-bundle", type=Path, action="append")
    parser.add_argument("--decision-bundle", type=Path, action="append")
    parser.add_argument("--expected-campaign-sha256", required=True)
    parser.add_argument("--expected-decision-sha256")
    for name in ("campaign", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    for name in ("registration", "trust-policy", "registration-receipts", "decision-request",
                 "decision", "envelope", "envelope-receipts"):
        parser.add_argument("--"+name, type=Path)
    args = parser.parse_args()
    if args.action != "check-window" and not args.training_bundle:
        parser.error("--training-bundle is required for this action")
    try:
        optional = [args.registration, args.trust_policy, args.registration_receipts, args.decision_request,
                    args.decision, args.envelope, args.envelope_receipts]
        output = publication.output_path(
            args.output, [*(args.training_bundle or []), *(args.decision_bundle or []),
                          args.campaign, *(p for p in optional if p is not None)])
        raw = preserve.read(args.campaign, causal.MAX_REQUEST)
        common = [args.training_bundle, raw, args.expected_campaign_sha256]
        def read_required(path, limit):
            if path is None:
                raise ValueError("required action input missing")
            return preserve.read(path, limit)
        if args.action == "check-window":
            result = preflight_window(raw, args.expected_campaign_sha256)
        elif args.action == "register":
            screen = preflight_window(raw, args.expected_campaign_sha256)
            if not screen["window_feasibility"]["minimum_span_feasible"]:
                raise ValueError("campaign window cannot meet minimum sample span; "
                                 "run check-window for the earliest feasible end")
            result = registration(*common)
        else:
            common.extend([read_required(args.registration, MAX_OUTPUT),
                           read_required(args.trust_policy, attest.MAX_POLICY),
                           read_required(args.registration_receipts, attest.MAX_RECEIPTS)])
            if args.action == "verify-registration":
                result = verify_registration(*common)
            else:
                if not args.decision_bundle or not args.expected_decision_sha256:
                    raise ValueError("decision bundles and retained request digest required")
                common.extend([args.decision_bundle, read_required(args.decision_request, decision.MAX_REQUEST),
                               args.expected_decision_sha256, read_required(args.decision, decision.MAX_OUTPUT)])
                if args.action == "prepare-commitment":
                    result = commitment(*common)
                else:
                    result = verify_commitment(*common, read_required(args.envelope, MAX_OUTPUT),
                                               read_required(args.envelope_receipts, attest.MAX_RECEIPTS))
        publication.publish_bytes(output, preserve.encoded(result), MAX_OUTPUT)
        if args.action == "check-window":
            print(json.dumps(result))
            if result["status"] == "WINDOW_GEOMETRY_BLOCKED":
                raise SystemExit(2)
        else:
            print(json.dumps({"model": result["model"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Integrated campaign rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

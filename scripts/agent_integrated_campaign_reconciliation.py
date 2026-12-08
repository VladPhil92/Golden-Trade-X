"""Offline, complete observed-origin accounting for a registered GTX 14.3 campaign.

Reconstruct every submitted commitment from original bytes. Do not infer
unobserved opportunities, execution returns, independent timestamps or orders.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

from scripts import agent_causal_data_intelligence as causal
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_independent_evidence_attestation as attest
from scripts import agent_integrated_campaign_registration as campaign
from scripts import agent_integrated_decision_engine as decision
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_INTEGRATED_CAMPAIGN_RECONCILIATION_V1"
MAX_INDEX = 8 * 1024**2
MAX_OUTPUT = 16 * 1024**2
MAX_ORIGINS = forward.MAX_RECEIPTS
MAX_ARTIFACT_BYTES = 64 * 1024**2
# Conservative preflight bound on repeated original-evidence verification.
MAX_REVALIDATION_BYTES = 32 * 1024**3
FILES = {"decision_request_sha256": ("decision-request.json", decision.MAX_REQUEST),
         "decision_artifact_sha256": ("decision.json", decision.MAX_OUTPUT),
         "envelope_sha256": ("envelope.json", campaign.MAX_OUTPUT),
         "receipts_sha256": ("receipts.json", attest.MAX_RECEIPTS)}


def digest(value):
    if not isinstance(value, str) or not gateway.HASH.fullmatch(value):
        raise ValueError("invalid retained SHA-256")
    return value


def evaluation_request(raw, expected, req, campaign_sha, registration_raw, index_raw):
    if not isinstance(raw, bytes) or preserve.digest(raw) != digest(expected):
        raise ValueError("evaluation request digest mismatch")
    obj = forward.parse(raw, causal.MAX_REQUEST)
    if (not isinstance(obj, dict) or set(obj) != {
            "schema", "campaign_request_sha256", "registration_sha256", "commitment_index_sha256",
            "preservation_manifest_sha256"} or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid campaign evaluation request")
    if (obj["campaign_request_sha256"] != campaign_sha
            or obj["registration_sha256"] != preserve.digest(registration_raw)
            or obj["commitment_index_sha256"] != preserve.digest(index_raw)):
        raise ValueError("evaluation component digest mismatch")
    eval_req = dict(req, preservation_manifest_sha256=obj["preservation_manifest_sha256"])
    causal.request(decision.cohort_request(eval_req, req["window_end_utc"]))
    if not set(req["preservation_manifest_sha256"]) <= set(obj["preservation_manifest_sha256"]):
        raise ValueError("evaluation omits registered training pins")
    return eval_req


def index(raw):
    obj = forward.parse(raw, MAX_INDEX)
    if not isinstance(obj, list) or len(obj) > MAX_ORIGINS:
        raise ValueError("invalid commitment index size")
    result = {}
    previous = ""
    for row in obj:
        if not isinstance(row, dict) or set(row) != {"origin_event_sha256", *FILES}:
            raise ValueError("invalid commitment index entry")
        origin = digest(row["origin_event_sha256"])
        if origin <= previous:
            raise ValueError("sorted unique commitment origins required")
        previous = origin
        for key in FILES:
            digest(row[key])
        result[origin] = row
    return result


def ordinary_directory(path):
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("ordinary evidence directory required")
    return path


def bundle(catalog, pin):
    path = ordinary_directory(catalog[digest(pin)])
    if {p.name for p in path.iterdir()} != set(preserve.FILES):
        raise ValueError("unexpected preservation inventory")
    if any(p.is_symlink() or not p.is_file() for p in path.iterdir()):
        raise ValueError("ordinary preservation files required")
    if preserve.digest(preserve.read(path/preserve.MANIFEST, preserve.MAX_MANIFEST)) != pin:
        raise ValueError("catalog manifest digest mismatch")
    return path


def bundle_size(paths):
    return sum(p.stat().st_size for path in paths for p in path.iterdir())


def load_entries(root, entries, catalog, training_dirs, initial_work):
    root = ordinary_directory(root)
    loaded = {}
    used = 0
    work = initial_work
    train_bytes = bundle_size(training_dirs)
    for origin, entry in entries.items():
        directory = ordinary_directory(root/origin)
        if {p.name for p in directory.iterdir()} != {name for name, _ in FILES.values()}:
            raise ValueError("unexpected commitment artifact inventory")
        blobs = {}
        for key, (name, limit) in FILES.items():
            path = directory/name
            if path.is_symlink() or not path.is_file():
                raise ValueError("ordinary commitment artifact required")
            raw = preserve.read(path, min(limit, MAX_ARTIFACT_BYTES-used))
            used += len(raw)
            if preserve.digest(raw) != entry[key]:
                raise ValueError("commitment artifact digest mismatch")
            blobs[key] = raw
        req = decision.request(blobs["decision_request_sha256"], entry["decision_request_sha256"])
        if req["origin_event_sha256"] != origin:
            raise ValueError("indexed decision origin mismatch")
        dirs = [bundle(catalog, pin) for pin in req["preservation_manifest_sha256"]]
        # Registration once, decision reconstruction twice, optional model
        # projection once. Charge a conservative multiple of all bytes.
        work += 4*(train_bytes+bundle_size(dirs))
        if work > MAX_REVALIDATION_BYTES:
            raise ValueError("campaign revalidation work budget exceeded")
        loaded[origin] = (dirs, blobs)
    return loaded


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


def eligible(data, req):
    features = [f for f in data["features"] if
                req["window_start_utc"] <= f["decision_at_utc"]
                < f["horizon_start_utc"] < f["horizon_end_utc"] <= req["window_end_utc"]]
    labels = {r["row_id"]: r for r in data["labels"]}
    if (len(features) > MAX_ORIGINS or len(labels) != len(data["labels"])
            or len({f["row_id"] for f in features}) != len(features)
            or any(f["row_id"] not in labels for f in features)):
        raise ValueError("invalid or excessive observed-origin cohort")
    return features, labels


def feature_identity(feature):
    # Redundant preservation memberships may change on a later prefix.
    return {k: v for k, v in feature.items() if k != "origin_manifest_sha256"}


def ledger_row(feature, label, verified, artifact, fitted):
    result = {"origin_event_sha256": feature["row_id"],
              "decision_at_utc": feature["decision_at_utc"],
              "horizon_start_utc": feature["horizon_start_utc"],
              "horizon_end_utc": feature["horizon_end_utc"],
              "origin_contract_sha256": feature["origin_contract_sha256"],
              "label": label, "commitment_status": "MISSING_COMMITMENT",
              "envelope_sha256": None, "verification_sha256": None,
              "research_hypothesis": None, "decision_reason_codes": None,
              "candidate_parity": False, "shadow_action": "NO_TRADE", "net_r": None}
    if verified is None:
        return result
    envelope = verified["envelope"]
    if (envelope["origin_event_sha256"] != feature["row_id"]
            or any(envelope[k] != feature[k] for k in
                   ("decision_at_utc", "horizon_start_utc", "horizon_end_utc"))
            or feature_identity(artifact["origin"]) != feature_identity(feature)):
        raise ValueError("committed origin differs from evaluation evidence")
    expected = decision.candidates(feature, fitted) if fitted is not None else None
    parity = (expected is not None and artifact["candidate_analysis"] == expected
              and envelope["research_hypothesis"] == expected["research_hypothesis"])
    return dict(result, commitment_status=verified["status"],
                envelope_sha256=verified["envelope_sha256"], verification_sha256=verified["report_sha256"],
                research_hypothesis=envelope["research_hypothesis"],
                decision_reason_codes=envelope["decision_reason_codes"], candidate_parity=parity)


def summarize(ledger, data, fitted, flags):
    resolved = {row["event_hash"]: row for row in decision.training_rows(data)}
    sample = [resolved[r["origin_event_sha256"]] for r in ledger
              if r["origin_event_sha256"] in resolved]
    stats = prob.summary(sample, prob.MIN_TEST, prob.MIN_TEST_CLASS)
    counts = Counter(r["commitment_status"] for r in ledger)
    signed = [r for r in ledger if r["commitment_status"] == "SIGNED_REGISTERED_DECISION_SCREEN_PASS"]
    flags = list(flags)
    if len(signed) != len(ledger):
        flags.append("MISSING_OR_INELIGIBLE_COMMITMENTS")
    if any(not row["candidate_parity"] for row in signed):
        flags.append("COMMITTED_CANDIDATE_PARITY_MISMATCH")
    if len(sample) != len(ledger):
        flags.append("UNRESOLVED_OBSERVED_OUTCOMES")
    if not stats["passes_minimum"]:
        flags.append("INSUFFICIENT_OBSERVED_HOLDOUT_SAMPLE")
    if fitted is None:
        flags.append("NO_FROZEN_MODEL")
    scored = not flags
    directional = [r for r in signed if r["research_hypothesis"] in ("LONG", "SHORT")]
    directional_hits = sum(
        r["label"]["primary_class"] == {"LONG": "UP_BREAKOUT", "SHORT": "DOWN_BREAKOUT"}[r["research_hypothesis"]]
        for r in directional) if scored else None
    return {"observed_eligible_origins": len(ledger), "resolved_outcomes": len(sample),
            "signed_commitments": len(signed), "commitment_status_counts": dict(sorted(counts.items())),
            "signed_hypothesis_counts": dict(sorted(Counter(r["research_hypothesis"] for r in signed).items())),
            "sample": stats, "review_flags": sorted(set(flags)),
            "conditional": prob.metrics(sample, fitted, True) if scored else None,
            "marginal": prob.metrics(sample, fitted, False) if scored else None,
            "directional_breakout_matches": directional_hits,
            "directional_hypotheses": len(directional),
            "directional_breakout_match_rate": directional_hits/len(directional)
            if scored and directional else None,
            "predictive_screen_scored": scored}


def report(catalog, root, campaign_raw, campaign_sha, registration_raw, policy_raw,
           registration_receipts, evaluation_raw, evaluation_sha, index_raw):
    req = campaign.request(campaign_raw, campaign_sha)
    eval_req = evaluation_request(evaluation_raw, evaluation_sha, req, campaign_sha, registration_raw, index_raw)
    entries = index(index_raw)
    training_dirs = [bundle(catalog, pin) for pin in req["preservation_manifest_sha256"]]
    eval_dirs = [bundle(catalog, pin) for pin in eval_req["preservation_manifest_sha256"]]
    work = 4*(bundle_size(training_dirs)+bundle_size(eval_dirs))
    if work > MAX_REVALIDATION_BYTES:
        raise ValueError("campaign revalidation work budget exceeded")
    loaded = load_entries(root, entries, catalog, training_dirs, work)
    screen = campaign.verify_registration(training_dirs, campaign_raw, campaign_sha,
                                          registration_raw, policy_raw, registration_receipts)
    reg = forward.parse(registration_raw, campaign.MAX_OUTPUT)
    fitted = reg["frozen_model"]["fit"]
    if entries and screen["status"] != "REGISTERED_MODEL_SIGNATURE_SCREEN_PASS":
        raise ValueError("blocked registration cannot carry commitments")
    end = req["window_end_utc"]
    train = causal.scenario_dataset(eval_dirs, decision.cohort_request(eval_req, req["training_cutoff_utc"]))
    data = causal.scenario_dataset(eval_dirs, decision.cohort_request(eval_req, end))
    flags = decision.reconciliation_flags(train, data)
    geometry = window_feasibility(req)
    if not geometry["minimum_span_feasible"]:
        flags.append("REGISTERED_WINDOW_CANNOT_MEET_MINIMUM_SAMPLE_SPAN")
    if train["status"] == "REVIEW_REQUIRED" or data["status"] == "REVIEW_REQUIRED":
        flags.append("EVALUATION_EVIDENCE_CONFLICT")
    try:
        projected = campaign.project_registered_training(train, req)
        if scenario.sha(decision.freeze_training(projected, req)) != reg["frozen_model_sha256"]:
            flags.append("REGISTERED_TRAINING_IDENTITY_CHANGED")
    except ValueError:
        flags.append("REGISTERED_TRAINING_WITNESS_MISSING_OR_CHANGED")
    if screen["status"] != "REGISTERED_MODEL_SIGNATURE_SCREEN_PASS":
        flags.append("REGISTRATION_SIGNATURE_OR_TRAINING_BLOCKED")
    # Cohort reconstruction verifies all pinned original manifests. Check the
    # exact same pins again for the local terminal checkpoint time claim.
    checkpoints = []
    for path, pin in zip(eval_dirs, eval_req["preservation_manifest_sha256"]):
        raw = preserve.read(path/preserve.MANIFEST, preserve.MAX_MANIFEST)
        if preserve.digest(raw) != pin:
            raise ValueError("evaluation manifest changed")
        obj = forward.parse(raw, preserve.MAX_MANIFEST)
        cutoff = attest.timestamp(obj["summary"]["cutoff_utc"])
        if attest.timestamp(obj["created_at_utc_local_clock"]) < cutoff:
            raise ValueError("evaluation preservation precedes checkpoint")
        checkpoints.append(cutoff)
    if max(checkpoints) < end:
        flags.append("NO_RETAINED_CHECKPOINT_AT_OR_AFTER_WINDOW_END")
    features, labels = eligible(data, req)
    if set(entries)-{f["row_id"] for f in features}:
        raise ValueError("commitment outside reconstructed observed cohort")
    ledger = []
    for feature in features:
        origin = feature["row_id"]
        verified = artifact = None
        if origin in loaded:
            dirs, blobs = loaded[origin]
            verified = campaign.verify_commitment(
                training_dirs, campaign_raw, campaign_sha, registration_raw, policy_raw,
                registration_receipts, dirs, blobs["decision_request_sha256"],
                entries[origin]["decision_request_sha256"], blobs["decision_artifact_sha256"],
                blobs["envelope_sha256"], blobs["receipts_sha256"])
            artifact = forward.parse(blobs["decision_artifact_sha256"], decision.MAX_OUTPUT)
        ledger.append(ledger_row(feature, labels[origin], verified, artifact, fitted))
    summary = summarize(ledger, data, fitted, flags)
    result = {"schema": 1, "model": MODEL,
              "status": "OBSERVED_CAMPAIGN_PREDICTIVE_SCREEN_SCORED"
              if summary["predictive_screen_scored"] else "CAMPAIGN_REVIEW_REQUIRED",
              "source": req["source"], "declared_source_type": req["declared_source_type"],
              "campaign_request_sha256": campaign_sha, "registration_sha256": preserve.digest(registration_raw),
              "registration_verification_sha256": screen["report_sha256"],
              "evaluation_request_sha256": evaluation_sha, "commitment_index_sha256": preserve.digest(index_raw),
              "evaluation_cutoff_utc": end, "latest_retained_checkpoint_utc": max(checkpoints),
              "window_feasibility": geometry,
              "evaluation_cohort_sha256": data["report_sha256"], "evaluation_exclusions": data["exclusions"],
              "frozen_model_sha256": reg["frozen_model_sha256"], "decision_policy_sha256": reg["decision_policy_sha256"],
              "ledger": ledger, "ledger_sha256": scenario.sha(ledger), "summary": summary,
              "unobserved_opportunities": None, "actual_account_pnl": None,
              "economic_metrics": None, "economic_parity_verified": False,
              "campaign_completeness_verified": False, "preregistration_verified": False,
              "witness_independence_verified": False, "campaign_start_authorized": False,
              **forward.authority(),
              "limitations": ["Only eligible observed nonoverlapping origins; missing market observations are unknown.",
                              "Fixed label cutoff is registered window end; no late outcomes are added.",
                              "Exact reconstruction and signed time claims do not certify independent time or keys.",
                              "Predictive metrics are not financial returns, actual execution or official EA OOS.",
                              "No gate promotion, trading or campaign activation."]}
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("campaign report exceeds output budget")
    return result


class DirectoryCatalog:
    """Resolve exact digest-named directories only, without scanning the root."""
    def __init__(self, root):
        self.root = ordinary_directory(root)

    def __getitem__(self, pin):
        return self.root/digest(pin)


def publish_report(output, result):
    """Publish complete bytes without overwriting an existing destination.

    The temporary file lives on the destination filesystem. A hard-link
    publication is atomic and exclusive on supported filesystems. If the
    filesystem cannot provide that operation, fail closed; never fall back
    to a partial final-path write or a replacing rename.
    """
    output = Path(output)
    raw = preserve.encoded(result)
    if len(raw) > MAX_OUTPUT:
        raise ValueError("campaign report exceeds output budget")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=output.parent,
                                         prefix=".gtx-reconciliation-", suffix=".tmp",
                                         delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        # No overwrite, including an existing symlink or dangling symlink.
        os.link(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def output_path(path, inputs):
    """Resolve parents but never follow an existing final-component symlink."""
    path = Path(path)
    out = path.parent.resolve() / path.name
    if out.exists() or out.is_symlink():
        raise FileExistsError("output already exists")
    if any(p.resolve() == out or p.resolve() in out.parents for p in inputs):
        raise ValueError("output must be outside retained inputs")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle-root", "commitment-root", "campaign", "registration", "trust-policy",
                 "registration-receipts", "evaluation", "index", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--expected-campaign-sha256", required=True)
    parser.add_argument("--expected-evaluation-sha256", required=True)
    args = parser.parse_args()
    try:
        out = output_path(args.output, (args.bundle_root, args.commitment_root, args.campaign,
                                         args.registration, args.trust_policy,
                                         args.registration_receipts, args.evaluation, args.index))
        result = report(DirectoryCatalog(args.bundle_root), args.commitment_root,
                        preserve.read(args.campaign, causal.MAX_REQUEST), args.expected_campaign_sha256,
                        preserve.read(args.registration, campaign.MAX_OUTPUT),
                        preserve.read(args.trust_policy, attest.MAX_POLICY),
                        preserve.read(args.registration_receipts, attest.MAX_RECEIPTS),
                        preserve.read(args.evaluation, causal.MAX_REQUEST), args.expected_evaluation_sha256,
                        preserve.read(args.index, MAX_INDEX))
        publish_report(args.output, result)
        print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Integrated campaign reconciliation rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

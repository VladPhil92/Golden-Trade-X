"""Synthetic campaign accounting, no actual broker or independent timestamp."""
import copy

import pytest

from scripts import agent_integrated_campaign_reconciliation as reconcile
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from tests import test_agent_integrated_campaign_registration as registration_fixtures
from tests import test_agent_integrated_decision_engine as decision_fixtures

evidence = decision_fixtures.evidence
witnesses = registration_fixtures.witnesses


def evaluation(raw, registration, pins, index):
    return preserve.encoded({"schema": 1, "campaign_request_sha256": preserve.digest(raw),
                             "registration_sha256": preserve.digest(registration),
                             "commitment_index_sha256": preserve.digest(index),
                             "preservation_manifest_sha256": sorted(pins)})


def test_insufficient_registration_full_original_evidence_no_scores(evidence, witnesses, tmp_path):
    paths, obj = evidence
    cutoff, start = obj["training_cutoff_utc"], obj["decision_at_utc"]
    keys_policy = registration_fixtures.policy_for(witnesses, cutoff, start+7*86400)
    pins = [preserve.digest((p/preserve.MANIFEST).read_bytes()) for p in paths]
    raw = registration_fixtures.make_request(pins[:1], cutoff, start, keys_policy[1])
    reg = preserve.encoded(reconcile.campaign.registration(paths[:1], raw, preserve.digest(raw)))
    policy, signed = registration_fixtures.sign(keys_policy, reg, [start-2, start-1])
    index = b"[]"
    ev = evaluation(raw, reg, pins, index)
    root = tmp_path/"commitments"
    root.mkdir()
    args = [dict(zip(pins, paths)), root, raw, preserve.digest(raw), reg, policy, signed,
            ev, preserve.digest(ev), index]
    result = reconcile.report(*args)
    assert result["status"] == "CAMPAIGN_REVIEW_REQUIRED"
    assert result["summary"]["observed_eligible_origins"] == 1
    assert result["ledger"][0]["commitment_status"] == "MISSING_COMMITMENT"
    assert result["ledger"][0]["net_r"] is None
    assert result["summary"]["conditional"] is None
    assert result["summary"]["marginal"] is None
    assert "REGISTRATION_SIGNATURE_OR_TRAINING_BLOCKED" in result["summary"]["review_flags"]
    assert "NO_RETAINED_CHECKPOINT_AT_OR_AFTER_WINDOW_END" in result["summary"]["review_flags"]
    assert not result["new_order_authorized"] and not result["campaign_completeness_verified"]
    assert result["report_sha256"] == scenario.sha({k:v for k,v in result.items() if k!="report_sha256"})
    with pytest.raises(ValueError, match="component digest mismatch"):
        reconcile.report(*args[:-1], b"[ ]")


def entry(origin):
    return {"origin_event_sha256": origin, **{key: "a"*64 for key in reconcile.FILES}}


def test_index_rejects_duplicates_order_invalid_digest():
    a, b = entry("a"*64), entry("b"*64)
    assert list(reconcile.index(preserve.encoded([a, b]))) == ["a"*64, "b"*64]
    for items in ([b, a], [a, a], [dict(a, receipts_sha256="no")]):
        with pytest.raises(ValueError):
            reconcile.index(preserve.encoded(items))


def sample_data(n=100):
    features, labels = [], []
    for i in range(n):
        when = 2000000+i*7200
        origin = f"{i:064x}"
        features.append({"row_id": origin, "decision_at_utc": when,
                         "horizon_start_utc": when+1, "horizon_end_utc": when+3601,
                         "features": {"momentum_direction": "DOWN", "timeframe_alignment": "ALIGNED_DOWN"}})
        labels.append({"row_id": origin, "status": "RESOLVED", "primary_class": scenario.OUTCOMES[i%4],
                       "volatility_expansion": bool(i%2), "label_available_at_utc": when+3601})
    return {"features": features, "labels": labels, "cutoff_utc": 4000000}


def test_full_sample_floor_and_missing_or_rejected_commitments():
    training = sample_data(200)
    fitted = prob.fit(reconcile.decision.training_rows(training))
    data = sample_data()
    ledger = [{"origin_event_sha256": f["row_id"], "commitment_status": "SIGNED_REGISTERED_DECISION_SCREEN_PASS",
               "research_hypothesis": "SHORT", "candidate_parity": True, "label": label}
              for f, label in zip(data["features"], data["labels"])]
    complete = reconcile.summarize(ledger, data, fitted, [])
    assert complete["sample"]["passes_minimum"]
    assert complete["predictive_screen_scored"]
    assert complete["conditional"]["count"] == 100
    assert complete["directional_breakout_matches"] == 25
    for status in ("MISSING_COMMITMENT", "COMMITMENT_BLOCKED"):
        altered = copy.deepcopy(ledger)
        altered[0]["commitment_status"] = status
        result = reconcile.summarize(altered, data, fitted, [])
        assert result["observed_eligible_origins"] == 100
        assert result["signed_commitments"] == 99
        assert result["conditional"] is None and result["directional_breakout_matches"] is None
    altered = copy.deepcopy(ledger)
    altered[0]["candidate_parity"] = False
    assert "COMMITTED_CANDIDATE_PARITY_MISMATCH" in reconcile.summarize(altered, data, fitted, [])["review_flags"]
    assert reconcile.summarize(ledger, data, fitted, ["EVALUATION_EVIDENCE_CONFLICT"])["conditional"] is None
    changed = copy.deepcopy(data)
    changed["labels"][0]["status"] = "UNRESOLVED"
    assert "UNRESOLVED_OBSERVED_OUTCOMES" in reconcile.summarize(ledger, changed, fitted, [])["review_flags"]


def test_origin_feature_identity_cannot_change_except_membership():
    feature = {"row_id": "a"*64, "decision_at_utc": 10, "horizon_start_utc": 11,
               "horizon_end_utc": 20, "origin_contract_sha256": "b"*64,
               "origin_manifest_sha256": ["c"*64], "features": {"momentum_direction": "DOWN"}}
    label = {"status": "UNRESOLVED"}
    verified = {"envelope": {"origin_event_sha256": feature["row_id"],
                             **{k:feature[k] for k in ("decision_at_utc", "horizon_start_utc", "horizon_end_utc")},
                             "research_hypothesis": "NO_TRADE", "decision_reason_codes": []},
                "status": "SIGNED_REGISTERED_DECISION_SCREEN_PASS", "envelope_sha256": "d"*64,
                "report_sha256": "e"*64}
    artifact = {"origin": dict(feature, origin_manifest_sha256=["f"*64]), "candidate_analysis": None}
    row = reconcile.ledger_row(feature, label, verified, artifact, None)
    assert row["research_hypothesis"] == "NO_TRADE" and not row["candidate_parity"]
    artifact["origin"]["origin_contract_sha256"] = "0"*64
    with pytest.raises(ValueError, match="differs"):
        reconcile.ledger_row(feature, label, verified, artifact, None)

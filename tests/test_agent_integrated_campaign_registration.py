"""Fixed campaign identity and signed envelopes; all data and keys synthetic."""
import copy

import pytest

from scripts import agent_integrated_campaign_registration as campaign
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests import test_agent_independent_evidence_attestation as attestation_fixtures
from tests import test_agent_integrated_decision_engine as decision_fixtures
from tests.test_agent_causal_data_intelligence import SOURCE
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_semantic_memory import NOW, archive, payload

witnesses = attestation_fixtures.witnesses
evidence = decision_fixtures.evidence


def policy_for(keys_and_policy, cutoff, end):
    keys, policy = keys_and_policy
    policy = copy.deepcopy(policy)
    for w in policy["witnesses"]:
        w.update(valid_from_utc=cutoff-100, valid_until_utc=end+100)
    return keys, policy


def make_request(pins, cutoff, start, policy):
    return preserve.encoded({"schema": 1, "source": SOURCE, "declared_source_type": "SYNTHETIC",
                             "training_cutoff_utc": cutoff, "window_start_utc": start,
                             "window_end_utc": start+7*campaign.DAY,
                             "preservation_manifest_sha256": sorted(pins),
                             "trust_policy_sha256": preserve.digest(scenario.encoded(policy))})


def sign(keys_policy, artifact, times):
    policy_raw, items = attestation_fixtures.receipts(keys_policy, artifact, "GENERIC_ARTIFACT", times)
    return policy_raw, scenario.encoded(items)


def test_insufficient_registration_and_strict_window(evidence, witnesses):
    paths, obj = evidence
    cutoff, start = obj["training_cutoff_utc"], obj["decision_at_utc"]+10
    pin = preserve.digest((paths[0]/preserve.MANIFEST).read_bytes())
    keys_policy = policy_for(witnesses, cutoff, start+7*campaign.DAY)
    raw = make_request([pin], cutoff, start, keys_policy[1])
    expected = preserve.digest(raw)
    reg = campaign.registration(paths[:1], raw, expected)
    assert reg["status"] == "INSUFFICIENT_OR_CONFLICTING_TRAINING"
    artifact = preserve.encoded(reg)
    policy_raw, signed = sign(keys_policy, artifact, [start-2, start-1])
    result = campaign.verify_registration(paths[:1], raw, expected, artifact, policy_raw, signed)
    assert result["signature_screen"]["declared_quorum_met"]
    assert result["status"] == "REGISTRATION_BLOCKED"
    assert not result["campaign_start_authorized"]
    context = campaign._VerifiedRegistration(paths[:1], raw, expected, artifact, policy_raw, signed)
    returned = context.registration_report
    returned["status"] = "REGISTERED_MODEL_SIGNATURE_SCREEN_PASS"
    assert context.registration_report["status"] == "REGISTRATION_BLOCKED"
    with pytest.raises(ValueError, match="registered model signature screen blocked"):
        context.commitment([], b"untrusted", "0"*64, b"untrusted")
    with pytest.raises(ValueError, match="does not reproduce"):
        campaign.verify_registration(paths[:1], raw, expected, artifact+b" ", policy_raw, signed)
    bad = campaign.request(raw, expected)
    bad["window_start_utc"] = cutoff+1
    changed = preserve.encoded(bad)
    with pytest.raises(ValueError, match="window or embargo"):
        campaign.registration(paths[:1], changed, preserve.digest(changed))


def test_future_training_checkpoint_and_request_digest(evidence, witnesses):
    paths, obj = evidence
    cutoff, start = obj["training_cutoff_utc"], obj["decision_at_utc"]+10
    keys_policy = policy_for(witnesses, cutoff, start+7*campaign.DAY)
    raw = make_request(obj["preservation_manifest_sha256"], cutoff, start, keys_policy[1])
    with pytest.raises(ValueError, match="future checkpoint"):
        campaign.registration(paths, raw, preserve.digest(raw))
    with pytest.raises(ValueError, match="request digest"):
        campaign.registration(paths, raw, "0"*64)


def test_signed_window_is_exclusive_and_key_bound(witnesses):
    keys_policy = policy_for(witnesses, NOW, NOW+100)
    artifact = b"test envelope"
    raw, signed = sign(keys_policy, artifact, [NOW-1, NOW, NOW+10])
    result = campaign.signed_window(artifact, raw, preserve.digest(raw), signed, NOW, NOW+10)
    assert result["eligible_witnesses"] == 1
    assert not result["declared_quorum_met"]
    with pytest.raises(ValueError, match="binding mismatch"):
        campaign.signed_window(artifact+b" ", raw, preserve.digest(raw), signed, NOW, NOW+10)


def test_full_preserved_frozen_campaign_and_bound_envelope(tmp_path, witnesses, monkeypatch):
    items, original = decision_fixtures.sufficient_evidence(tmp_path)
    training = items[:-1]
    cutoff, start = original["training_cutoff_utc"], original["decision_at_utc"]
    keys_policy = policy_for(witnesses, cutoff, start+7*campaign.DAY)
    raw = make_request([pin for _, pin in training], cutoff, start, keys_policy[1])
    expected = preserve.digest(raw)
    training_dirs = [path for path, _ in training]
    reg = campaign.registration(training_dirs, raw, expected)
    assert reg["status"] == "LOCAL_INTEGRATED_MODEL_FROZEN"
    assert reg["frozen_model"]["sample"]["count"] == 200
    reg_raw = preserve.encoded(reg)
    policy_raw, reg_signed = sign(keys_policy, reg_raw, [start-2, start-1])
    # Continue a registered training journal. The new preserved prefix
    # repeats training events and adds redundant manifest memberships.
    j = Journal(tmp_path/"train-19.sqlite")
    event = archive(j, "campaign-origin", payload(start))["event"]
    dest = tmp_path/"campaign-origin-retained"
    _, pin = preserve.create(j.path, dest, req(SOURCE), start+1)
    decision_dirs = [*training_dirs, dest]
    obj = dict(original, origin_event_sha256=event["event_hash"],
               preservation_manifest_sha256=sorted([pin, *(p for _, p in training)]))
    dec_raw = preserve.encoded(obj)
    artifact = preserve.encoded(decision_fixtures.run(decision_dirs, obj))
    args = [training_dirs, raw, expected, reg_raw, policy_raw, reg_signed,
            decision_dirs, dec_raw, preserve.digest(dec_raw), artifact]
    context = campaign._VerifiedRegistration(*args[:6])
    envelope = context.commitment(*args[6:])
    assert envelope["source"] == SOURCE
    assert envelope["source"] is not context._req["source"]
    envelope["source"]["symbol"] = "MUTATED"
    assert context._req["source"] == SOURCE
    envelope["source"]["symbol"] = SOURCE["symbol"]
    assert envelope["registration_sha256"] == preserve.digest(reg_raw)
    assert envelope["frozen_model_sha256"] == reg["frozen_model_sha256"]
    assert envelope["decision_frozen_model_sha256"] != reg["frozen_model_sha256"]
    assert envelope["training_model_binding"] == "REGISTERED_PINS_PROJECTED"
    assert envelope["research_hypothesis"] == "SHORT"
    assert envelope["shadow_action"] == "NO_TRADE"
    envelope_raw = preserve.encoded(envelope)
    _, signed = sign(keys_policy, envelope_raw, [start+1, start+2])
    result = campaign.verify_commitment(*args, envelope_raw, signed)
    assert result["status"] == "SIGNED_REGISTERED_DECISION_SCREEN_PASS"
    assert result["exact_registered_model_reproduced"]
    assert not result["preregistration_verified"] and not result["new_order_authorized"]
    assert not result["campaign_completeness_verified"]
    _, late = sign(keys_policy, envelope_raw, [start+1, envelope["horizon_start_utc"]])
    assert campaign.verify_commitment(*args, envelope_raw, late)["status"] == "COMMITMENT_BLOCKED"
    changed = preserve.encoded(dict(envelope, registration_sha256="0"*64))
    with pytest.raises(ValueError, match="envelope does not reproduce"):
        campaign.verify_commitment(*args, changed, signed)

    # Reconcile the signed origin against a later preserved prefix. The
    # original decision bytes and earlier snapshot remain unchanged.
    from scripts import agent_integrated_campaign_reconciliation as reconcile
    archive(j, "campaign-outcome", decision_fixtures.outcome_payload(start, "UP_BREAKOUT"))
    end = start+7*campaign.DAY
    archive(j, "after-window", payload(end+1))
    final = tmp_path/"final-evaluation"
    _, final_pin = preserve.create(j.path, final, req(SOURCE), end+2)
    catalog = {p: path for path, p in training}
    catalog.update({pin: dest, final_pin: final})
    root = tmp_path/"commitments"
    child = root/event["event_hash"]
    child.mkdir(parents=True)
    indexed = {"origin_event_sha256": event["event_hash"]}
    for key, value in (("decision_request_sha256", dec_raw), ("decision_artifact_sha256", artifact),
                       ("envelope_sha256", envelope_raw), ("receipts_sha256", signed)):
        (child/reconcile.FILES[key][0]).write_bytes(value)
        indexed[key] = preserve.digest(value)
    index_raw = preserve.encoded([indexed])
    eval_raw = preserve.encoded({"schema": 1, "campaign_request_sha256": expected,
                                 "registration_sha256": preserve.digest(reg_raw),
                                 "commitment_index_sha256": preserve.digest(index_raw),
                                 "preservation_manifest_sha256": sorted([final_pin, *(p for _, p in training)])})
    # The original registration is reconstructed exactly once per report,
    # while the indexed decision still traverses full parity and signature
    # verification. No synthetic PASS value is injected.
    calls = []
    original_verify = campaign.verify_registration

    def counted(*args, **kwargs):
        calls.append(True)
        return original_verify(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(campaign, "verify_registration", counted)
        summary = reconcile.report(catalog, root, raw, expected, reg_raw, policy_raw, reg_signed,
                                   eval_raw, preserve.digest(eval_raw), index_raw)
    assert len(calls) == 1
    row = next(r for r in summary["ledger"] if r["origin_event_sha256"] == event["event_hash"])
    assert row["commitment_status"] == "SIGNED_REGISTERED_DECISION_SCREEN_PASS"
    assert row["research_hypothesis"] == "SHORT" and row["candidate_parity"]
    assert row["label"]["primary_class"] == "UP_BREAKOUT"
    assert row["net_r"] is None
    assert summary["summary"]["signed_commitments"] == 1
    assert summary["summary"]["conditional"] is None
    assert "INSUFFICIENT_OBSERVED_HOLDOUT_SAMPLE" in summary["summary"]["review_flags"]
    assert not summary["profitability_verified"] and not summary["new_order_authorized"]



def test_projection_only_removes_redundant_membership():
    pins = ["a"*64, "b"*64]
    request = {"preservation_manifest_sha256": pins[:1]}
    feature = {"row_id": "c"*64, "origin_manifest_sha256": pins, "features": {"momentum_direction": "UP"}}
    label = {"row_id": "c"*64, "status": "RESOLVED",
             "outcome_evidence": [{"event_hash": "d"*64, "bar_sha256": "e"*64,
                                   "preservation_manifest_sha256": pins, "archived_at_utc": NOW}]}
    data = {"features": [feature], "labels": [label]}
    saved = copy.deepcopy(data)
    result = campaign.project_registered_training(data, request)
    assert data == saved
    assert result["features"] == [dict(feature, origin_manifest_sha256=pins[:1])]
    expected = dict(label, outcome_evidence=[
        dict(label["outcome_evidence"][0], preservation_manifest_sha256=pins[:1])])
    assert result["labels"] == [expected]
    assert result["features_sha256"] == scenario.sha(result["features"])
    assert result["labels_sha256"] == scenario.sha(result["labels"])
    for key in ("features", "labels"):
        changed = copy.deepcopy(data)
        if key == "features":
            changed[key][0]["origin_manifest_sha256"] = pins[1:]
        else:
            changed[key][0]["outcome_evidence"][0]["preservation_manifest_sha256"] = pins[1:]
        with pytest.raises(ValueError, match="absent from registered"):
            campaign.project_registered_training(changed, request)


def test_model_binding_rejects_policy_and_preserves_exact_path():
    screen = {"decision_policy_sha256": "a"*64, "frozen_model_sha256": "b"*64}
    assert campaign.bind_registered_model(screen, {}, [], {}, b"", screen) == "EXACT_MODEL_DIGEST"
    with pytest.raises(ValueError, match="policy identity changed"):
        campaign.bind_registered_model(screen, {}, [], {}, b"",
                                       dict(screen, decision_policy_sha256="c"*64))

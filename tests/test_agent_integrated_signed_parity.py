"""Synthetic signatures and preserved journals, not genuine witness independence."""
import copy

import pytest

from scripts import agent_integrated_signed_parity as parity
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests import test_agent_independent_evidence_attestation as attestation_fixtures
from tests import test_agent_integrated_decision_engine as decision_fixtures
from tests.test_agent_causal_data_intelligence import SOURCE, journal
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_semantic_memory import archive, payload


# Expose the existing pytest fixtures without shadowing imported names.
witnesses = attestation_fixtures.witnesses
evidence = decision_fixtures.evidence


def signed_inputs(evidence, witnesses, offsets):
    paths, obj = evidence
    result = decision_fixtures.run(paths, obj)
    raw = preserve.encoded(obj)
    artifact = preserve.encoded(result)
    keys, policy = witnesses
    policy = copy.deepcopy(policy)
    when = obj["decision_at_utc"]
    for witness in policy["witnesses"]:
        witness.update(valid_from_utc=when-100, valid_until_utc=when+7200)
    policy_raw, items = attestation_fixtures.receipts((keys, policy), artifact, "GENERIC_ARTIFACT",
                                [when+offset for offset in offsets])
    return [paths, raw, preserve.digest(raw), artifact, policy_raw,
            preserve.digest(policy_raw), scenario.encoded(items)]


def test_preserved_decision_signed_quorum_and_abstention(evidence, witnesses):
    args = signed_inputs(evidence, witnesses, [1, 2])
    result = parity.report(*args)
    assert result["status"] == "RECONSTRUCTED_SIGNED_DECISION_PARITY"
    assert result["eligible_witnesses"] == 2
    assert result["exact_decision_reproduction_verified"]
    assert result["research_hypothesis"] == result["shadow_action"] == "NO_TRADE"
    assert "RECONSTRUCTED_RESEARCH_ABSTENTION" in result["review_flags"]
    assert not result["prospective_commitment_verified"] and not result["new_order_authorized"]
    assert not result["preregistration_verified"] and not result["economic_parity_verified"]
    assert result["report_sha256"] == scenario.sha({k:v for k,v in result.items() if k!="report_sha256"})
    args[0] = list(reversed(args[0]))
    assert parity.report(*args) == result


def test_precreation_and_horizon_receipts_not_eligible(evidence, witnesses):
    paths, obj = evidence
    origin = decision_fixtures.run(paths, obj)["origin"]
    delta = origin["horizon_start_utc"]-obj["decision_at_utc"]
    args = signed_inputs(evidence, witnesses, [0, 1, delta])
    result = parity.report(*args)
    assert result["eligible_witnesses"] == 1
    assert not result["declared_pre_horizon_signature_quorum_met"]
    assert result["status"] == "REVIEW_REQUIRED"
    assert sum("CLAIMED_TIME_OUTSIDE_INTEGRATED_DECISION_INTERVAL" in w["review_flags"]
               for w in result["witnesses"]) == 2


def test_exact_artifact_policy_and_receipt_tamper_rejected(evidence, witnesses):
    args = signed_inputs(evidence, witnesses, [1, 2])
    bad = list(args)
    bad[3] += b" "
    with pytest.raises(ValueError, match="does not reproduce"):
        parity.report(*bad)
    bad = list(args)
    bad[5] = "0"*64
    with pytest.raises(ValueError, match="policy digest mismatch"):
        parity.report(*bad)
    bad = list(args)
    items = parity.attest.parse(bad[6], parity.attest.MAX_RECEIPTS)
    items[0]["signature_hex"] = "0"*128
    bad[6] = scenario.encoded(items)
    with pytest.raises(ValueError, match="invalid witness signature"):
        parity.report(*bad)


def test_future_checkpoint_rejected_even_if_cutoff_reconstruction_valid(evidence, witnesses, tmp_path):
    paths, original = evidence
    when = original["decision_at_utc"]
    j = journal(tmp_path, "post-decision")
    archive(j, "future", payload(when+4500))
    dest = tmp_path/"future-retained"
    _, pin = preserve.create(j.path, dest, req(SOURCE), when+4501)
    obj = dict(original, preservation_manifest_sha256=sorted(
        [*original["preservation_manifest_sha256"], pin]))
    args = signed_inputs(([*paths, dest], obj), witnesses, [1, 2])
    with pytest.raises(ValueError, match="future checkpoint"):
        parity.report(*args)


def test_exclusive_cli_preserves_original_evidence(evidence, witnesses, tmp_path, monkeypatch):
    args = signed_inputs(evidence, witnesses, [1, 2])
    paths, request_raw, request_sha, artifact, policy, policy_sha, signed = args
    before = [(p/preserve.DB).read_bytes() for p in paths]
    argv = ["parity", "--expected-request-sha256", request_sha, "--expected-policy-sha256", policy_sha]
    for name, data in (("request", request_raw), ("decision", artifact),
                       ("trust-policy", policy), ("receipts", signed)):
        path = tmp_path/name
        path.write_bytes(data)
        argv.extend(["--"+name, str(path)])
    for path in paths:
        argv.extend(["--bundle", str(path)])
    output = tmp_path/"parity.json"
    monkeypatch.setattr("sys.argv", [*argv, "--output", str(output)])
    parity.main()
    saved = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        parity.main()
    assert exc.value.code == 2 and output.read_bytes() == saved
    assert [(p/preserve.DB).read_bytes() for p in paths] == before

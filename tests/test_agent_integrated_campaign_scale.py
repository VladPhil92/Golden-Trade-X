"""Opt-in original-evidence scale regression; synthetic data and keys only."""
from contextlib import contextmanager
import json
import os
import time

import pytest

from scripts import agent_causal_data_intelligence as causal
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_integrated_campaign_reconciliation as reconcile
from scripts import agent_integrated_campaign_registration as campaign
from scripts import agent_integrated_decision_engine as decision
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from tests import test_agent_integrated_campaign_registration as registration_fixtures
from tests import test_agent_integrated_decision_engine as decision_fixtures
from tests.test_agent_causal_data_intelligence import SOURCE, journal
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_semantic_memory import archive, payload

witnesses = registration_fixtures.witnesses
COUNT = 100
GROUP = 20
STEP = 43200
DURATION = 52 * 86400
CLASSES = ("DOWN_BREAKOUT", "UP_BREAKOUT", "FAILED_BREAKOUT", "INSIDE_RANGE")


def test_scale_geometry_respects_existing_floors():
    assert COUNT >= prob.MIN_TEST
    assert COUNT//len(CLASSES) >= prob.MIN_TEST_CLASS
    assert (COUNT-1)*STEP >= prob.MIN_SPAN
    assert (COUNT-1)*STEP+4500+gateway.MAX_ARCHIVE_AGE+1 < DURATION
    assert 20+COUNT//GROUP <= causal.MAX_BUNDLES
    assert STEP > 32*scenario.PERIOD
    assert DURATION <= 90*86400


def make_evaluation(campaign_sha, registration_raw, pins, index_raw):
    return preserve.encoded({"schema": 1, "campaign_request_sha256": campaign_sha,
                             "registration_sha256": preserve.digest(registration_raw),
                             "commitment_index_sha256": preserve.digest(index_raw),
                             "preservation_manifest_sha256": sorted(pins)})


def build_fixture(tmp_path, witnesses, count):
    items, original = decision_fixtures.sufficient_evidence(tmp_path)
    training = items[:-1]
    training_dirs = [path for path, _ in training]
    training_pins = [pin for _, pin in training]
    cutoff, start = original["training_cutoff_utc"], original["decision_at_utc"]
    end = start+DURATION
    keys = registration_fixtures.policy_for(witnesses, cutoff, end)
    req_obj = {"schema": 1, "source": SOURCE, "declared_source_type": "SYNTHETIC",
               "training_cutoff_utc": cutoff, "window_start_utc": start, "window_end_utc": end,
               "preservation_manifest_sha256": sorted(training_pins),
               "trust_policy_sha256": preserve.digest(scenario.encoded(keys[1]))}
    raw = preserve.encoded(req_obj)
    campaign_sha = preserve.digest(raw)
    reg = campaign.registration(training_dirs, raw, campaign_sha)
    assert reg["status"] == "LOCAL_INTEGRATED_MODEL_FROZEN"
    assert reg["frozen_model"]["sample"]["count"] == 200
    reg_raw = preserve.encoded(reg)
    policy, reg_receipts = registration_fixtures.sign(keys, reg_raw, [start-2, start-1])
    context = campaign._VerifiedRegistration(training_dirs, raw, campaign_sha, reg_raw, policy, reg_receipts)
    catalog = {pin: path for path, pin in training}
    root = tmp_path/"scale-commitments"
    root.mkdir()
    entries = []
    final_pins = []
    for group in range((count+GROUP-1)//GROUP):
        j = journal(tmp_path, f"scale-{group}")
        for i in range(group*GROUP, min(count, (group+1)*GROUP)):
            when = start+i*STEP
            event = archive(j, f"scale-origin-{i}", payload(when))["event"]
            checkpoint = tmp_path/f"scale-decision-{i}"
            _, pin = preserve.create(j.path, checkpoint, req(SOURCE), when+1)
            catalog[pin] = checkpoint
            dirs = [*training_dirs, checkpoint]
            dec_req = dict(original, decision_at_utc=when,
                           origin_event_sha256=event["event_hash"],
                           preservation_manifest_sha256=sorted([*training_pins, pin]))
            dec_raw = preserve.encoded(dec_req)
            dec_sha = preserve.digest(dec_raw)
            artifact = preserve.encoded(decision.build(dirs, dec_raw, dec_sha))
            envelope = context.commitment(dirs, dec_raw, dec_sha, artifact)
            envelope_raw = preserve.encoded(envelope)
            _, receipts = registration_fixtures.sign(keys, envelope_raw, [when+1, when+2])
            entry = {"origin_event_sha256": event["event_hash"]}
            child = root/event["event_hash"]
            child.mkdir()
            for key, value in (("decision_request_sha256", dec_raw), ("decision_artifact_sha256", artifact),
                               ("envelope_sha256", envelope_raw), ("receipts_sha256", receipts)):
                (child/reconcile.FILES[key][0]).write_bytes(value)
                entry[key] = preserve.digest(value)
            entries.append(entry)
            # An outcome witness arrives late enough to be excluded as a
            # NEW decision origin, but its already closed bars are retained
            # for the earlier origin's label at the fixed evaluation cutoff.
            archive(j, f"scale-outcome-{i}", decision_fixtures.outcome_payload(when, CLASSES[i%4]),
                    archived_at=when+4500+gateway.MAX_ARCHIVE_AGE+1)
        if group == (count+GROUP-1)//GROUP-1:
            archive(j, "after-window", payload(end+1))
        final = tmp_path/f"scale-final-{group}"
        cutoff_at = j.history()[-1]["event_time"]
        _, final_pin = preserve.create(j.path, final, req(SOURCE), cutoff_at+1)
        catalog[final_pin] = final
        final_pins.append(final_pin)
    entries.sort(key=lambda r: r["origin_event_sha256"])
    return catalog, root, raw, campaign_sha, reg_raw, policy, reg_receipts, training_pins+final_pins, entries


def evaluate(fixture, entries):
    catalog, root, raw, campaign_sha, reg_raw, policy, reg_receipts, pins, _ = fixture
    index_raw = preserve.encoded(entries)
    evaluation_raw = make_evaluation(campaign_sha, reg_raw, pins, index_raw)
    return reconcile.report(catalog, root, raw, campaign_sha, reg_raw, policy, reg_receipts,
                            evaluation_raw, preserve.digest(evaluation_raw), index_raw)


@contextmanager
def repinned_entry(root, entry, replacements):
    """Modify synthetic artifacts and repin the index; restore original bytes."""
    updated = dict(entry)
    saved = {}
    try:
        for key, raw in replacements.items():
            path = root/entry["origin_event_sha256"]/reconcile.FILES[key][0]
            saved[path] = path.read_bytes()
            path.write_bytes(raw)
            updated[key] = preserve.digest(raw)
        yield updated
    finally:
        for path, raw in saved.items():
            path.write_bytes(raw)


def adversarial_reconciliation(tmp_path, fixture, witnesses):
    """Use original preserved inputs, not fabricated verification statuses.

    Negative cases use one indexed commitment to bound repeated verification.
    The evaluation denominator remains the full observed cohort except for
    the explicitly separate one-origin late-archive experiment.
    """
    catalog, root, raw, campaign_sha, reg_raw, policy, reg_receipts, pins, entries = fixture
    req_obj = campaign.request(raw, campaign_sha)
    start, end = req_obj["window_start_utc"], req_obj["window_end_utc"]
    keys = registration_fixtures.policy_for(witnesses, req_obj["training_cutoff_utc"], end)

    def envelope(entry):
        path = root/entry["origin_event_sha256"]/reconcile.FILES["envelope_sha256"][0]
        return json.loads(path.read_bytes())

    first = min(entries, key=lambda entry: envelope(entry)["decision_at_utc"])
    original_envelope = envelope(first)
    envelope_raw = preserve.encoded(original_envelope)
    child = root/first["origin_event_sha256"]
    receipts_path = child/reconcile.FILES["receipts_sha256"][0]
    items = json.loads(receipts_path.read_bytes())
    signature = items[0]["signature_hex"]
    items[0]["signature_hex"] = ("0" if signature[0] != "0" else "1")+signature[1:]

    # The new content digest and evaluation pin are internally consistent;
    # the failure must occur at actual cryptographic signature verification.
    with repinned_entry(root, first, {"receipts_sha256": preserve.encoded(items)}) as changed:
        with pytest.raises(ValueError, match="invalid witness signature"):
            evaluate(fixture, [changed])

    # Even authentic signatures on a changed model digest cannot replace
    # the registered decision envelope reconstructed from original evidence.
    altered = dict(original_envelope, frozen_model_sha256="0"*64)
    altered_raw = preserve.encoded(altered)
    _, signed_altered = registration_fixtures.sign(
        keys, altered_raw, [original_envelope["claimed_not_before_utc"],
                            original_envelope["claimed_not_before_utc"]+1])
    with repinned_entry(root, first, {"envelope_sha256": altered_raw,
                                      "receipts_sha256": signed_altered}) as changed:
        with pytest.raises(ValueError, match="envelope does not reproduce"):
            evaluate(fixture, [changed])

    # A mathematically valid signature at the exclusive horizon start is
    # late. Its observed origin must remain in the denominator.
    _, late = registration_fixtures.sign(
        keys, envelope_raw, [original_envelope["claimed_not_before_utc"],
                             original_envelope["horizon_start_utc"]])
    with repinned_entry(root, first, {"receipts_sha256": late}) as changed:
        result = evaluate(fixture, [changed])
    assert result["summary"]["observed_eligible_origins"] == len(entries)
    assert result["summary"]["signed_commitments"] == 0
    row = next(r for r in result["ledger"] if r["origin_event_sha256"] == first["origin_event_sha256"])
    assert row["commitment_status"] == "COMMITMENT_BLOCKED"
    assert "MISSING_OR_INELIGIBLE_COMMITMENTS" in result["summary"]["review_flags"]
    assert result["summary"]["conditional"] is None and not result["new_order_authorized"]

    # Separate original-evidence experiment: retain the initial decision
    # checkpoint, then preserve an actual archive of its outcome AFTER the
    # frozen cutoff. Its candle timestamps are earlier, but availability
    # is not. It cannot silently repair the unresolved label.
    decision_request = json.loads((child/reconcile.FILES["decision_request_sha256"][0]).read_bytes())
    late_journal = journal(tmp_path, "scale-late-outcome")
    archive(late_journal, "late-outcome",
            decision_fixtures.outcome_payload(start, CLASSES[0]), archived_at=end+1)
    late_dir = tmp_path/"scale-late-outcome-retained"
    _, late_pin = preserve.create(late_journal.path, late_dir, req(SOURCE), end+2)
    late_catalog = dict(catalog, **{late_pin: late_dir})
    late_pins = [*decision_request["preservation_manifest_sha256"], late_pin]
    late_fixture = (late_catalog, root, raw, campaign_sha, reg_raw, policy,
                    reg_receipts, late_pins, [first])
    result = evaluate(late_fixture, [first])
    assert result["summary"]["observed_eligible_origins"] == 1
    assert result["summary"]["signed_commitments"] == 1
    assert result["summary"]["resolved_outcomes"] == 0
    assert result["ledger"][0]["label"]["status"] == "UNRESOLVED"
    assert result["ledger"][0]["label"]["label_available_at_utc"] is None
    assert "UNRESOLVED_OBSERVED_OUTCOMES" in result["summary"]["review_flags"]
    assert result["summary"]["conditional"] is None and not result["new_order_authorized"]


@pytest.mark.skipif(os.environ.get("GTX_SIGNED_CAMPAIGN_SCALE") not in ("4", "100"),
                    reason="explicit opt-in synthetic signed campaign scale run (4 or 100)")
def test_signed_campaign_original_evidence_scale(tmp_path, witnesses, record_property):
    count = int(os.environ["GTX_SIGNED_CAMPAIGN_SCALE"])
    t0 = time.perf_counter()
    fixture = build_fixture(tmp_path, witnesses, count)
    t1 = time.perf_counter()
    entries = fixture[-1]
    result = evaluate(fixture, entries)
    t2 = time.perf_counter()
    assert result["summary"]["observed_eligible_origins"] == count
    assert result["summary"]["signed_commitments"] == count
    assert result["summary"]["resolved_outcomes"] == count
    assert all(row["candidate_parity"] for row in result["ledger"])
    assert all(row["shadow_action"] == "NO_TRADE" for row in result["ledger"])
    assert not result["new_order_authorized"] and not result["profitability_verified"]
    assert not result["campaign_completeness_verified"]
    assert result["economic_metrics"] is None
    if count == COUNT:
        assert result["status"] == "OBSERVED_CAMPAIGN_PREDICTIVE_SCREEN_SCORED"
        assert result["summary"]["sample"]["passes_minimum"]
        assert result["summary"]["conditional"]["count"] == COUNT
        assert result["summary"]["marginal"]["count"] == COUNT
    else:
        assert result["status"] == "CAMPAIGN_REVIEW_REQUIRED"
        assert result["summary"]["conditional"] is None
    repeated = evaluate(fixture, entries)
    t3 = time.perf_counter()
    assert preserve.encoded(repeated) == preserve.encoded(result)
    missing = evaluate(fixture, entries[1:])
    t4 = time.perf_counter()
    assert missing["summary"]["observed_eligible_origins"] == count
    assert missing["summary"]["signed_commitments"] == count-1
    assert "MISSING_OR_INELIGIBLE_COMMITMENTS" in missing["summary"]["review_flags"]
    assert missing["summary"]["conditional"] is None
    # Corrupt bytes without updating the externally retained index digest.
    root = fixture[1]
    path = root/entries[0]["origin_event_sha256"]/reconcile.FILES["receipts_sha256"][0]
    original = path.read_bytes()
    try:
        path.write_bytes(original+b" ")
        with pytest.raises(ValueError, match="commitment artifact digest mismatch"):
            evaluate(fixture, entries)
    finally:
        path.write_bytes(original)
    adversarial_start = time.perf_counter()
    adversarial_reconciliation(tmp_path, fixture, witnesses)
    adversarial_seconds = time.perf_counter()-adversarial_start
    # Publish only after every assertion (including negative cases) succeeds.
    # The retained JUnit bytes are already hash-bound by the profiler.
    # This is a synthetic test observation, not an attestation of CI origin.
    evidence = {
        "schema": 1,
        "model": "GTX_SYNTHETIC_SCALE_RECONCILIATION_V1",
        "synthetic_origins": count,
        "report_sha256": result["report_sha256"],
        "repeat_report_sha256": repeated["report_sha256"],
        "repeated_exact_bytes": True,
        "status": result["status"],
        "observed_eligible_origins": result["summary"]["observed_eligible_origins"],
        "signed_commitments": result["summary"]["signed_commitments"],
        "resolved_outcomes": result["summary"]["resolved_outcomes"],
        "missing_case_observed_origins": missing["summary"]["observed_eligible_origins"],
        "missing_case_signed_commitments": missing["summary"]["signed_commitments"],
        "missing_case_conditional_is_null": missing["summary"]["conditional"] is None,
        "tampered_receipt_rejected": True,
        "adversarial_cases_passed": 4,
        "synthetic_only": True,
        "acceptance_certified": False,
        "new_order_authorized": False,
    }
    record_property("gtx_scale_reconciliation_v1",
                    json.dumps(evidence, sort_keys=True, allow_nan=False))
    print(json.dumps({"synthetic_origins": count, "fixture_seconds": t1-t0,
                      "adversarial_reconciliation_seconds": adversarial_seconds,
                      "adversarial_cases_passed": 4,
                      "first_reconciliation_seconds": t2-t1,
                      "repeat_reconciliation_seconds": t3-t2,
                      "missing_commitment_reconciliation_seconds": t4-t3,
                      "fixture_file_bytes": sum(p.stat().st_size for p in tmp_path.rglob("*") if p.is_file()),
                      "report_sha256": result["report_sha256"],
                      "synthetic_only": True}, sort_keys=True))

"""Synthetic contracts and actual quote replay; no financial evidence."""
import copy
import csv
import io
import json

import pytest

from scripts import agent_signed_campaign_economic_replay as signed_econ
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_integrated_campaign_registration as campaign
from scripts import agent_integrated_economic_replay as econ
from scripts import agent_probabilistic_intelligence as prob
from scripts.agent_memory import Journal
from tests import test_agent_integrated_campaign_registration as reg
from tests import test_agent_integrated_campaign_reconciliation as rec
from tests import test_agent_integrated_economic_replay as replay_fixtures
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_causal_data_intelligence import SOURCE
from tests.test_agent_probabilistic_intelligence import synthetic_rows
from tests.test_agent_semantic_memory import NOW

witnesses = reg.witnesses
evidence = reg.evidence


def economic_contract(raw, registration, inputs):
    return preserve.encoded({"schema": 1, "campaign_request_sha256": preserve.digest(raw),
                             "registration_sha256": preserve.digest(registration),
                             "policy_sha256": preserve.digest(inputs["policy"]),
                             "clock_id": "TEST", "git_sha": "a"*40, "preset_sha256": "b"*64,
                             "execution_convention": signed_econ.CONVENTION})


def test_replay_policy_and_source_bound_to_contract(witnesses):
    start = NOW+prob.EMBARGO
    keys = reg.policy_for(witnesses, NOW, start+7*86400)
    raw = reg.make_request(["a"*64], NOW, start, keys[1])
    obj = campaign.request(raw, preserve.digest(raw))
    end = obj["window_end_utc"]
    data = replay_fixtures.inputs(start, end, (start//900+1)*900)
    contract_raw = economic_contract(raw, b"registration", data)
    declared = signed_econ.contract(contract_raw, preserve.digest(contract_raw), obj,
                                    preserve.digest(raw), b"registration")
    replay_obj = replay_fixtures.request([], start, end, data,
                                         preservation_manifest_sha256=["a"*64])
    replay_raw = preserve.encoded(replay_obj)
    signed_econ.bind_replay(obj, obj, declared, replay_raw, preserve.digest(replay_raw), data)
    with pytest.raises(ValueError, match="economic contract binding"):
        signed_econ.contract(contract_raw, preserve.digest(contract_raw), obj,
                             preserve.digest(raw), b"changed registration")
    changed = dict(replay_obj, replay_sha256=dict(replay_obj["replay_sha256"], policy="b"*64))
    changed_raw = preserve.encoded(changed)
    with pytest.raises(ValueError, match="registered economic scope"):
        signed_econ.bind_replay(obj, obj, declared, changed_raw, preserve.digest(changed_raw), data)
    with pytest.raises(ValueError, match="provenance differs"):
        signed_econ.bind_replay(dict(obj, declared_source_type="DEMO_SHADOW"), obj, declared,
                                replay_raw, preserve.digest(replay_raw), data)
    with pytest.raises(ValueError, match="provenance differs"):
        signed_econ.bind_replay(obj, obj, dict(declared, git_sha="c"*40),
                                replay_raw, preserve.digest(replay_raw), data)


def test_opportunities_match_signed_denominator_and_replay():
    fit = prob.fit(synthetic_rows(200))
    start = NOW+prob.EMBARGO
    end = start+7200
    f = replay_fixtures.origin(start)
    cohort = {"features": [f]}
    frozen = econ.freeze_opportunities(cohort, fit, start, end)[0]
    hypothesis = {v: k for k, v in econ.SIDES.items()}[frozen["directions"]["CONDITIONAL"]]
    row = {"origin_event_sha256": f["row_id"], "decision_at_utc": start,
           "horizon_start_utc": f["horizon_start_utc"], "horizon_end_utc": f["horizon_end_utc"],
           "origin_contract_sha256": f["origin_contract_sha256"], "research_hypothesis": hypothesis,
           "candidate_parity": True, "shadow_action": "NO_TRADE",
           "commitment_status": "SIGNED_REGISTERED_DECISION_SCREEN_PASS"}
    req_obj = {"window_start_utc": start, "window_end_utc": end}
    rows = signed_econ.bound_opportunities(cohort, fit, req_obj, [row])
    data = replay_fixtures.inputs(start, end, f["horizon_start_utc"])
    _, policy, groups, ticks, _ = econ.replay_inputs(replay_fixtures.request([], start, end, data), data)
    ledger = econ.evaluate(rows, groups, ticks, policy, 0, replay_fixtures.references(f))
    assert len(ledger) == 1 and ledger[0]["net_r"]["FIXED_LONG"] > 0
    assert ledger[0]["net_r"]["FIXED_SHORT"] < 0
    for changed in (dict(row, candidate_parity=False), dict(row, horizon_end_utc=end),
                    dict(row, commitment_status="MISSING_COMMITMENT"),
                    dict(row, research_hypothesis="SHORT" if hypothesis != "SHORT" else "LONG")):
        with pytest.raises(ValueError, match="differs from signed decision"):
            signed_econ.bound_opportunities(cohort, fit, req_obj, [changed])
    with pytest.raises(ValueError, match="denominator"):
        signed_econ.bound_opportunities(cohort, fit, req_obj, [])
    assert signed_econ.bound_opportunities(cohort, fit, req_obj, [row]) == rows


def test_original_evidence_blocked_campaign_preserves_unknown_returns(evidence, witnesses, tmp_path):
    paths, obj = evidence
    cutoff, start = obj["training_cutoff_utc"], obj["decision_at_utc"]
    early = tmp_path/"economic-pre-window"
    _, pin = preserve.create(Journal(tmp_path/"early.sqlite").path, early, req(SOURCE), cutoff+1)
    other = preserve.digest((paths[1]/preserve.MANIFEST).read_bytes())
    pins = [pin, other]
    keys = reg.policy_for(witnesses, cutoff, start+7*86400)
    raw = reg.make_request([pin], cutoff, start, keys[1])
    registration = preserve.encoded(campaign.registration([early], raw, preserve.digest(raw)))
    trust, receipts = reg.sign(keys, registration, [start-2, start-1])
    index = b"[]"
    evaluation = rec.evaluation(raw, registration, pins, index)
    data = replay_fixtures.inputs(start, start+7*86400, (start//900+1)*900)
    declared = economic_contract(raw, registration, data)
    _, policy_receipts = reg.sign(keys, declared, [start-2, start-1])
    replay_req = replay_fixtures.request([], start, start+7*86400, data,
                                         training_cutoff_utc=cutoff,
                                         preservation_manifest_sha256=sorted(pins))
    replay_raw = preserve.encoded(replay_req)
    root = tmp_path/"economic-commitments"
    root.mkdir()
    args = [dict(zip(pins, [early, paths[1]])), root, raw, preserve.digest(raw),
            registration, trust, receipts, evaluation, preserve.digest(evaluation), index,
            declared, preserve.digest(declared), policy_receipts, replay_raw, preserve.digest(replay_raw), data]
    result = signed_econ.report(*args)
    assert result["status"] == "ECONOMIC_CAMPAIGN_REVIEW_REQUIRED"
    assert result["observed_eligible_origins"] == 1
    assert result["signed_commitments"] == 0
    assert result["comparison"] is None
    assert result["economic_policy_signature_screen"]["declared_quorum_met"]
    assert all(v is None for v in result["ledger"][0]["net_r"].values())
    assert not result["new_order_authorized"] and not result["profitability_verified"]
    assert not result["economic_parity_verified"] and not result["capture_schedule_reconciled"]
    # Optional accounting binds the actual original-evidence denominator
    # even when all economic returns are blocked. Legacy reports stay exact.
    detailed = signed_econ.report(*args, include_boundary_inventory=True)
    inventory = detailed["boundary_inventory"]
    assert inventory["eligible_origins"] == 1
    assert inventory["retained_replay_groups"] == inventory["matched_groups"] == 1
    assert inventory["missing_groups"] == inventory["unused_groups"] == 0
    assert inventory["matched"][0]["origin_event_sha256"] == obj["origin_event_sha256"]
    assert detailed["ledger"] == result["ledger"] and detailed["comparison"] is None
    assert not inventory["economic_parity_verified"] and not inventory["new_order_authorized"]
    assert signed_econ.report(*args, include_boundary_inventory=True) == detailed
    assert signed_econ.report(*args) == result
    assert "boundary_inventory" not in result

    # A different valid scan boundary cannot replace the observed origin.
    alternate = replay_fixtures.inputs(start, start+7*86400, (start//900+2)*900)
    alternate_req = replay_fixtures.request([], start, start+7*86400, alternate,
                                             training_cutoff_utc=cutoff,
                                             preservation_manifest_sha256=sorted(pins))
    alternate_raw = preserve.encoded(alternate_req)
    shifted = signed_econ.report(*args[:-3], alternate_raw, preserve.digest(alternate_raw),
                                alternate, include_boundary_inventory=True)
    boundary = shifted["boundary_inventory"]
    assert boundary["eligible_origins"] == 1
    assert boundary["matched_groups"] == 0
    assert boundary["missing_groups"] == boundary["unused_groups"] == 1
    assert boundary["missing"][0]["origin_event_sha256"] == obj["origin_event_sha256"]
    assert shifted["ledger"] == result["ledger"] and shifted["comparison"] is None
    assert "observed_boundary_inventory" not in result
    with_inventory = signed_econ.report(*args, include_boundary_inventory=True)
    diagnostic = with_inventory["observed_boundary_inventory"]
    inv = diagnostic["inventory"]
    assert diagnostic["economic_scoring_blocked"] is True
    assert diagnostic["predictive_report_sha256"] == result["predictive_report_sha256"]
    assert diagnostic["replay_request_sha256"] == preserve.digest(replay_raw)
    assert inv["eligible_origins"] == 1
    assert inv["retained_replay_groups"] == 1
    assert inv["matched_groups"] + inv["missing_groups"] == 1
    assert inv["matched_groups"] + inv["unused_groups"] == 1
    assert (inv["matched"] + inv["missing"])[0]["origin_event_sha256"] == result["ledger"][0]["row_id"]
    assert not diagnostic["quote_quality_verified"] and not inv["economic_parity_verified"]
    assert {k: v for k, v in with_inventory.items()
            if k not in ("observed_boundary_inventory", "report_sha256")} == {
                k: v for k, v in result.items() if k != "report_sha256"}
    assert signed_econ.report(*args, include_boundary_inventory=True) == with_inventory
    _, late = reg.sign(keys, declared, [start-1, start])
    changed = copy.copy(args)
    changed[12] = late
    rejected = signed_econ.report(*changed)
    assert "PRE_WINDOW_ECONOMIC_POLICY_SIGNATURE_QUORUM_MISSING" in rejected["review_flags"]
    assert rejected["comparison"] is None


def test_v2_contract_binds_account_and_magic_without_rewriting_v1(witnesses):
    from scripts import agent_capture_session as session

    start = NOW+prob.EMBARGO
    keys = reg.policy_for(witnesses, NOW, start+7*86400)
    raw = reg.make_request(["a"*64], NOW, start, keys[1])
    obj = campaign.request(raw, preserve.digest(raw))
    end = obj["window_end_utc"]
    data = replay_fixtures.inputs(start, end, (start//900+1)*900)
    original = economic_contract(raw, b"registration", data)
    first = signed_econ.contract(original, preserve.digest(original), obj,
                                preserve.digest(raw), b"registration")
    assert first["schema"] == 1 and "account_binding" not in first
    body = dict(first, schema=2, account_binding=session.binding(SOURCE["server"], 1),
                observation_magic=1)
    replay_obj = replay_fixtures.request([], start, end, data,
                                        preservation_manifest_sha256=["a"*64])
    replay_raw = preserve.encoded(replay_obj)

    def parse(value):
        encoded = preserve.encoded(value)
        return signed_econ.contract(encoded, preserve.digest(encoded), obj,
                                    preserve.digest(raw), b"registration")

    signed_econ.bind_replay(obj, obj, parse(body), replay_raw, preserve.digest(replay_raw), data)
    for changed in (dict(body, account_binding=session.binding(SOURCE["server"], 2)),
                    dict(body, observation_magic=2)):
        with pytest.raises(ValueError, match="observation identity differs"):
            signed_econ.bind_replay(obj, obj, parse(changed), replay_raw,
                                    preserve.digest(replay_raw), data)
    signed_econ.bind_replay(obj, obj, first, replay_raw, preserve.digest(replay_raw), data)
    assert preserve.encoded(first) == original
    for changed in (dict(body, observation_magic=True), dict(body, observation_magic=0),
                    dict(body, observation_magic=2**63), dict(body, account_binding="0"*64),
                    dict(body, account_binding="not-a-digest"), dict(body, schema=3),
                    dict(body, schema=1)):
        with pytest.raises(ValueError):
            parse(changed)
    incomplete = dict(body)
    del incomplete["observation_magic"]
    with pytest.raises(ValueError, match="economic contract binding"):
        parse(incomplete)


def test_v2_signed_original_evidence_rejects_rehashed_identity_substitution(evidence, witnesses, tmp_path):
    from scripts import agent_capture_session as session

    paths, obj = evidence
    cutoff, start = obj["training_cutoff_utc"], obj["decision_at_utc"]
    end = start+8*86400
    # Re-preserve an existing real synthetic training journal before the
    # window, with its original checkpoint. Do not edit retained manifests.
    early = tmp_path/"v2-training"
    _, pin = preserve.create(paths[0]/preserve.DB, early, req(SOURCE), cutoff+1)
    other = preserve.digest((paths[1]/preserve.MANIFEST).read_bytes())
    pins = [pin, other]
    keys = reg.policy_for(witnesses, cutoff, end)
    raw = reg.make_request([pin], cutoff, start, keys[1])
    campaign_obj = campaign.request(raw, preserve.digest(raw))
    campaign_obj["window_end_utc"] = end
    raw = preserve.encoded(campaign_obj)
    registration = preserve.encoded(campaign.registration([early], raw, preserve.digest(raw)))
    trust, receipts = reg.sign(keys, registration, [start-2, start-1])
    index = b"[]"
    evaluation = rec.evaluation(raw, registration, pins, index)
    data = replay_fixtures.inputs(start, end, (start//900+1)*900)
    v1 = economic_contract(raw, registration, data)
    body = dict(json.loads(v1), schema=2, account_binding=session.binding(SOURCE["server"], 1),
                observation_magic=1)
    declared = preserve.encoded(body)
    _, policy_receipts = reg.sign(keys, declared, [start-2, start-1])
    root = tmp_path/"v2-commitments"
    root.mkdir()

    def run(contract_raw, signed, replay_data):
        replay_req = replay_fixtures.request([], start, end, replay_data,
                                             training_cutoff_utc=cutoff,
                                             preservation_manifest_sha256=sorted(pins))
        replay_raw = preserve.encoded(replay_req)
        return signed_econ.report(dict(zip(pins, [early, paths[1]])), root, raw,
                                  preserve.digest(raw), registration, trust, receipts,
                                  evaluation, preserve.digest(evaluation), index,
                                  contract_raw, preserve.digest(contract_raw), signed,
                                  replay_raw, preserve.digest(replay_raw), replay_data)

    result = run(declared, policy_receipts, data)
    assert result["economic_contract_schema"] == 2
    assert result["observation_identity"] == {
        "account_binding": body["account_binding"], "magic": 1,
        "declared_identity_matched": True, "account_authentication_verified": False}
    assert result["economic_policy_signature_screen"]["declared_quorum_met"]
    assert result["status"] == "ECONOMIC_CAMPAIGN_REVIEW_REQUIRED"
    assert result["comparison"] is None and result["observed_eligible_origins"] == 1
    assert all(v is None for v in result["ledger"][0]["net_r"].values())
    assert not result["new_order_authorized"] and not result["profitability_verified"]
    assert run(declared, policy_receipts, data) == result
    _, v1_receipts = reg.sign(keys, v1, [start-2, start-1])
    legacy = run(v1, v1_receipts, data)
    assert "observation_identity" not in legacy and "economic_contract_schema" not in legacy
    assert legacy["comparison"] is None

    # A replacement CSV can be internally consistent and have correct new
    # provenance and replay-request digests. It still cannot replace identity.
    for field in ("Account", "Magic"):
        reader = csv.DictReader(io.StringIO(data["observations"].decode()))
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=reader.fieldnames)
        writer.writeheader()
        for row in reader:
            row[field] = "2"
            writer.writerow(row)
        alternate = dict(data, observations=output.getvalue().encode())
        provenance = json.loads(data["provenance"])
        provenance["observation_sha256"] = preserve.digest(alternate["observations"])
        alternate["provenance"] = preserve.encoded(provenance)
        with pytest.raises(ValueError, match="observation identity differs"):
            run(declared, policy_receipts, alternate)
        # Even updating the declaration to match the new identity cannot
        # reuse receipts over the old contract's exact bytes.
        modified = (dict(body, account_binding=session.binding(SOURCE["server"], 2))
                    if field == "Account" else dict(body, observation_magic=2))
        with pytest.raises(ValueError, match="receipt subject or trust domain binding mismatch"):
            run(preserve.encoded(modified), policy_receipts, alternate)


def test_schedule_linked_economics_reconstructs_originals_once_and_keeps_missing_slots(tmp_path, witnesses, monkeypatch):
    from scripts import agent_campaign_capture_coverage as coverage
    from scripts import agent_capture_session as session
    from tests import test_agent_campaign_capture_coverage as cap

    start, cutoff, end = cap.START, cap.START-prob.EMBARGO, cap.START+8*86400
    training_start = start-10*86400
    training_db = tmp_path/"training.sqlite"
    session.initialize(training_db, cap.CONFIG, now=training_start-10, start=training_start,
                       slots=1, server=cap.SOURCE["server"], login=123, offset=0)
    recorded = cap.advance(training_db, training_start,
                           lambda *a: ("OK", cap.sample_capture(training_start)))
    assert recorded["counts"]["recorded"] == 1
    early = tmp_path/"training"
    _, pin = preserve.create(training_db, early, req(cap.SOURCE), cutoff+1)
    keys = reg.policy_for(witnesses, cutoff, end)
    proposal, _ = cap.inputs(witnesses, [{"start_at_utc": start, "slots": 2}])
    obj = campaign.request(proposal[0], proposal[1])
    obj["preservation_manifest_sha256"] = [pin]
    raw = preserve.encoded(obj)
    sha = preserve.digest(raw)
    registration = preserve.encoded(campaign.registration([early], raw, sha))
    trust, registration_receipts = reg.sign(keys, registration, [start-2, start-1])
    scheduled = json.loads(proposal[2])
    scheduled["campaign_request_sha256"] = sha
    schedule_raw = preserve.encoded(scheduled)
    schedule_sha = preserve.digest(schedule_raw)
    _, schedule_receipts = reg.sign(keys, schedule_raw, [start-2, start-1])
    path, eval_pin = cap.retained(tmp_path, 2, [
        (start, lambda *a: ("OK", cap.sample_capture(start))), (start+900+121, None)])
    catalog = {pin: early, eval_pin: path}
    index = b"[]"
    evaluation = rec.evaluation(raw, registration, list(catalog), index)
    schedule_index = preserve.encoded({"schema": 1, "schedule_sha256": schedule_sha,
                                       "sessions": [cap.row(eval_pin)]})
    original_schedule = (schedule_raw, schedule_sha, schedule_receipts,
                         schedule_index, preserve.digest(schedule_index))
    data = replay_fixtures.inputs(start, end, (start//900+1)*900)
    # Rebuild a valid same-source, same-account synthetic quote fixture.
    data["observations"] = data["observations"].replace(b"TEST-DEMO,1,1,BTCUSD", b"TEST,123,1,BTCUSD")
    data["ticks"] = data["ticks"].replace(b"TEST-DEMO,", b"TEST,")
    provenance = json.loads(data["provenance"])
    provenance.update(server="TEST", observation_sha256=preserve.digest(data["observations"]),
                      tick_sha256=preserve.digest(data["ticks"]))
    data["provenance"] = preserve.encoded(provenance)
    replay_raw = preserve.encoded(replay_fixtures.request(
        [], start, end, data, source=cap.SOURCE, training_cutoff_utc=cutoff,
        preservation_manifest_sha256=sorted(catalog)))
    v1 = economic_contract(raw, registration, data)
    v2 = preserve.encoded(dict(json.loads(v1), schema=2,
                              account_binding=session.binding("TEST", 123), observation_magic=1))
    _, economic_receipts = reg.sign(keys, v2, [start-2, start-1])
    root = tmp_path/"economic-schedule-commitments"
    root.mkdir()
    original = signed_econ.reconcile.report
    calls = []

    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(signed_econ.reconcile, "report", counted)

    def run(schedule_evidence, contract_raw=v2, receipts=economic_receipts, **kwargs):
        return signed_econ.report(catalog, root, raw, sha, registration, trust, registration_receipts,
                                  evaluation, preserve.digest(evaluation), index, contract_raw,
                                  preserve.digest(contract_raw), receipts, replay_raw,
                                  preserve.digest(replay_raw), data, schedule_evidence=schedule_evidence, **kwargs)

    result = run(original_schedule)
    assert len(calls) == 1
    screen = result["declared_schedule_screen"]
    assert screen["declared_account_identity_matched"]
    assert screen["declared_schedule_signature_quorum_met"]
    assert screen["planned_slots"] == 2 and screen["recorded_capture_slots"] == 1
    assert screen["maximum_nonoverlapping_scheduled_origins"] == 1
    assert "PLANNED_SLOTS_WITHOUT_VALID_CAPTURE_RECORD" in result["review_flags"]
    assert "DECLARED_SCHEDULE_CANNOT_MEET_MINIMUM_ORIGINS" in result["review_flags"]
    assert "DECLARED_SCHEDULE_ECONOMIC_SCREEN_BLOCKED" in result["review_flags"]
    assert result["status"] == "ECONOMIC_CAMPAIGN_REVIEW_REQUIRED"
    assert result["comparison"] is None
    assert len(result["ledger"]) == result["observed_eligible_origins"]
    assert result["observed_eligible_origins"] == 1
    assert all(v is None for row in result["ledger"] for v in row["net_r"].values())
    assert not result["capture_schedule_reconciled"] and not result["new_order_authorized"]
    assert not screen["joint_schedule_economic_contract_attested"]
    assert run(original_schedule) == result
    assert len(calls) == 2
    standalone = coverage.linked_report(catalog, root, raw, sha, registration, trust, registration_receipts,
                                        evaluation, preserve.digest(evaluation), index, *original_schedule)
    assert standalone["report_sha256"] == screen["lineage_report_sha256"]
    assert len(calls) == 3
    _, late = reg.sign(keys, schedule_raw, [start-1, start])
    rejected = run((schedule_raw, schedule_sha, late, schedule_index, preserve.digest(schedule_index)))
    assert "PRE_WINDOW_SCHEDULE_SIGNATURE_QUORUM_MISSING" in rejected["review_flags"]
    assert rejected["comparison"] is None
    wrong = preserve.encoded(dict(scheduled, account_binding=session.binding("TEST", 456)))
    _, signed_wrong = reg.sign(keys, wrong, [start-2, start-1])
    with pytest.raises(ValueError, match="schedule and economic account binding differ"):
        run((wrong, preserve.digest(wrong), signed_wrong, schedule_index, preserve.digest(schedule_index)))
    _, old_receipts = reg.sign(keys, v1, [start-2, start-1])
    with pytest.raises(ValueError, match="requires contract schema 2"):
        run(original_schedule, v1, old_receipts)
    legacy = run(None)
    assert "declared_schedule_screen" not in legacy
    assert "DECLARED_SCHEDULE_ECONOMIC_SCREEN_BLOCKED" not in legacy["review_flags"]
    before = len(calls)
    diagnostic = run(original_schedule, include_boundary_inventory=True)
    assert len(calls) == before + 1
    assert diagnostic["declared_schedule_screen"] == screen
    inv = diagnostic["observed_boundary_inventory"]["inventory"]
    assert inv["eligible_origins"] == diagnostic["observed_eligible_origins"]
    assert inv["matched_groups"] + inv["missing_groups"] == inv["eligible_origins"]
    assert inv["matched_groups"] + inv["unused_groups"] == inv["retained_replay_groups"]
    assert diagnostic["comparison"] is None
    assert all(v is None for row in diagnostic["ledger"] for v in row["net_r"].values())
    assert not diagnostic["new_order_authorized"]



def test_schedule_linked_cli_rejects_partial_evidence(tmp_path, monkeypatch):
    argv = ["economic"]
    names = ("bundle-root", "commitment-root", "campaign", "registration", "trust-policy",
             "registration-receipts", "evaluation", "index", "economic-contract", "economic-receipts",
             "replay-request", *econ.INPUTS, "output")
    for name in names:
        argv.extend(["--"+name, str(tmp_path/name)])
    for name in ("campaign", "evaluation", "economic-contract", "replay-request"):
        argv.extend(["--expected-"+name+"-sha256", "a"*64])
    argv.extend(["--schedule", str(tmp_path/"schedule")])
    monkeypatch.setattr("sys.argv", argv)
    with pytest.raises(SystemExit) as exc:
        signed_econ.main()
    assert exc.value.code == 2
    assert not (tmp_path/"output").exists()

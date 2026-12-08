"""Synthetic campaign accounting, no actual broker or independent timestamp."""
import copy

import pytest

from scripts import agent_integrated_campaign_reconciliation as reconcile
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from tests import test_agent_integrated_campaign_registration as registration_fixtures
from tests import test_agent_integrated_decision_engine as decision_fixtures
from scripts.agent_memory import Journal
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_causal_data_intelligence import SOURCE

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
    # Shared fixture deliberately preserves training AFTER campaign start.
    # Verify rejection, then use an independently preserved synthetic prefix
    # with an explicit pre-window creation time; never edit a manifest.
    late_pin = preserve.digest((paths[0]/preserve.MANIFEST).read_bytes())
    late_raw = registration_fixtures.make_request([late_pin], cutoff, start, keys_policy[1])
    with pytest.raises(ValueError, match="no pre-window registration interval"):
        reconcile.campaign.registration(paths[:1], late_raw, preserve.digest(late_raw))
    early = tmp_path/"pre-window-training"
    _, early_pin = preserve.create(Journal(tmp_path/"early.sqlite").path, early, req(SOURCE), cutoff+1)
    paths = [early, paths[1]]
    pins = [early_pin, preserve.digest((paths[1]/preserve.MANIFEST).read_bytes())]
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
    assert "REGISTERED_WINDOW_CANNOT_MEET_MINIMUM_SAMPLE_SPAN" in result["summary"]["review_flags"]
    assert not result["window_feasibility"]["minimum_span_feasible"]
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


@pytest.mark.parametrize("offset", [0, 10, 899])
def test_window_feasibility_exact_next_boundary(offset):
    start = 2000*scenario.PERIOD+offset
    horizon = scenario.HORIZON_BARS*scenario.PERIOD
    last_required = start+prob.MIN_SPAN
    first_feasible_end = (last_required//scenario.PERIOD+1)*scenario.PERIOD+horizon
    for end, expected in ((start+prob.MIN_SPAN, False),
                          (first_feasible_end-1, False), (first_feasible_end, True),
                          (start+8*86400, True)):
        geometry = reconcile.window_feasibility({"window_start_utc": start, "window_end_utc": end})
        assert geometry["minimum_span_feasible"] is expected
        assert not geometry["sample_sufficiency_guaranteed"]
        latest = geometry["latest_possible_decision_utc"]
        assert (latest//scenario.PERIOD+1)*scenario.PERIOD+horizon <= end
        assert ((latest+1)//scenario.PERIOD+1)*scenario.PERIOD+horizon > end


def test_report_publication_is_exclusive_and_retry_safe(tmp_path):
    target = tmp_path/"report.json"
    result = {"schema": 1, "status": "CAMPAIGN_REVIEW_REQUIRED", "new_order_authorized": False}
    reconcile.publish_report(target, result)
    original = target.read_bytes()
    assert original == preserve.encoded(result)
    with pytest.raises(FileExistsError):
        reconcile.publish_report(target, dict(result, status="CHANGED"))
    assert target.read_bytes() == original
    assert sorted(p.name for p in tmp_path.iterdir()) == ["report.json"]


def test_report_publication_fsync_failure_never_exposes_partial_file(tmp_path, monkeypatch):
    target = tmp_path/"report.json"
    result = {"schema": 1, "new_order_authorized": False}

    def fail(_fd):
        raise OSError("simulated interrupted write")

    with monkeypatch.context() as patch:
        patch.setattr(reconcile.os, "fsync", fail)
        with pytest.raises(OSError, match="interrupted write"):
            reconcile.publish_report(target, result)
    assert not target.exists()
    assert list(tmp_path.iterdir()) == []
    reconcile.publish_report(target, result)
    assert target.read_bytes() == preserve.encoded(result)


def test_report_publication_link_failure_never_falls_back_to_write(tmp_path, monkeypatch):
    target = tmp_path/"report.json"
    result = {"schema": 1, "new_order_authorized": False}

    def fail(_source, _destination):
        raise OSError("simulated unsupported exclusive publication")

    with monkeypatch.context() as patch:
        patch.setattr(reconcile.os, "link", fail)
        with pytest.raises(OSError, match="unsupported exclusive publication"):
            reconcile.publish_report(target, result)
    assert not target.exists()
    assert list(tmp_path.iterdir()) == []
    reconcile.publish_report(target, result)
    assert target.read_bytes() == preserve.encoded(result)


def test_registration_context_does_not_accept_external_pass_report(evidence, witnesses):
    paths, obj = evidence
    cutoff, start = obj["training_cutoff_utc"], obj["decision_at_utc"]+10
    pin = preserve.digest((paths[0]/preserve.MANIFEST).read_bytes())
    keys_policy = registration_fixtures.policy_for(witnesses, cutoff, start+7*86400)
    raw = registration_fixtures.make_request([pin], cutoff, start, keys_policy[1])
    expected = preserve.digest(raw)
    reg = reconcile.campaign.registration(paths[:1], raw, expected)
    reg["status"] = "LOCAL_INTEGRATED_MODEL_FROZEN"
    forged = preserve.encoded(reg)
    policy, signed = registration_fixtures.sign(keys_policy, forged, [start-2, start-1])
    with pytest.raises(ValueError, match="registration artifact does not reproduce"):
        reconcile.campaign._VerifiedRegistration(paths[:1], raw, expected, forged, policy, signed)

def test_output_path_rejects_existing_and_dangling_symlink(tmp_path):
    target = tmp_path/"target.json"
    link = tmp_path/"report.json"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation unavailable")
    with pytest.raises(FileExistsError, match="output already exists"):
        reconcile.output_path(link, ())
    assert link.is_symlink() and not target.exists()
    target.write_text("original", encoding="utf-8")
    with pytest.raises(FileExistsError, match="output already exists"):
        reconcile.output_path(link, ())
    assert target.read_text(encoding="utf-8") == "original"


def test_output_path_rejects_retained_inputs_and_resolves_parent(tmp_path):
    retained = tmp_path/"retained"
    retained.mkdir()
    with pytest.raises(ValueError, match="outside retained inputs"):
        reconcile.output_path(retained/"new.json", (retained,))
    assert reconcile.output_path(tmp_path/"new.json", (retained,)) == tmp_path.resolve()/"new.json"
    alias = tmp_path/"alias"
    try:
        alias.symlink_to(retained, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation unavailable")
    with pytest.raises(ValueError, match="outside retained inputs"):
        reconcile.output_path(alias/"new.json", (retained,))


def test_cli_publishes_to_validated_output_path(tmp_path, monkeypatch):
    # Exercise the actual CLI, not only its path helper. Use a relative
    # destination so that the validated absolute path is distinguishable.
    monkeypatch.chdir(tmp_path)
    (tmp_path/"bundles").mkdir()
    (tmp_path/"commitments").mkdir()
    names = ("campaign", "registration", "trust-policy", "registration-receipts",
             "evaluation", "index")
    argv = ["reconciliation", "--bundle-root", "bundles", "--commitment-root", "commitments"]
    for name in names:
        path = tmp_path/(name+".json")
        path.write_bytes(b"{}")
        argv.extend(["--"+name, path.name])
    argv.extend(["--expected-campaign-sha256", "a"*64,
                 "--expected-evaluation-sha256", "b"*64, "--output", "report.json"])
    monkeypatch.setattr("sys.argv", argv)
    result = {"status": "CAMPAIGN_REVIEW_REQUIRED", "report_sha256": "c"*64,
              "new_order_authorized": False}
    monkeypatch.setattr(reconcile, "report", lambda *args: result)
    published = []
    original_publish = reconcile.publish_report

    def record(path, value):
        published.append(path)
        original_publish(path, value)

    monkeypatch.setattr(reconcile, "publish_report", record)
    reconcile.main()
    assert published == [tmp_path.resolve()/"report.json"]
    assert (tmp_path/"report.json").read_bytes() == preserve.encoded(result)

"""Opt-in signed economic scale regression; synthetic prices and keys only.

No broker, capture session, or trading authority is involved.
"""
import json
import os

import pytest

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_capture_session as session
from scripts import agent_causal_data_intelligence as causal
from scripts import agent_integrated_decision_engine as decision
from scripts import agent_integrated_economic_replay as econ
from scripts import agent_signed_campaign_economic_replay as signed
from scripts import agent_scenario_intelligence as scenario
from tests import test_agent_integrated_campaign_scale as scale
from tests import test_agent_integrated_campaign_registration as reg
from tests import test_agent_integrated_economic_replay as quotes
from tests import test_agent_signed_campaign_economic_replay as contracts

witnesses = reg.witnesses


def quote_inputs(start, end, boundaries, references):
    """Assemble one original-byte fixture under one unchanged cost policy."""
    observations, ticks = [], []
    data = None
    for i, boundary in enumerate(boundaries):
        close = references[boundary-900]["values"]["close"]
        # Alternating synthetic paths are independent of candidate direction.
        part = quotes.inputs(start, end, boundary, signal_close=close,
                             exit_price=103.5 if i % 2 == 0 else 96.5)
        if data is None:
            data = part
            observations.append(part["observations"].splitlines()[0])
            ticks.append(part["ticks"].splitlines()[0])
        assert part["policy"] == data["policy"]
        observations.extend(part["observations"].splitlines()[1:])
        ticks.extend(part["ticks"].splitlines()[1:])
    assert data is not None
    data["observations"] = b"\n".join(observations)+b"\n"
    data["ticks"] = b"\n".join(ticks)+b"\n"
    provenance = json.loads(data["provenance"])
    provenance.update(observation_sha256=preserve.digest(data["observations"]),
                      tick_sha256=preserve.digest(data["ticks"]))
    data["provenance"] = preserve.encoded(provenance)
    return data


def test_multiple_quote_groups_share_exact_policy():
    start = quotes.NOW
    boundaries = [(start//900+1)*900, (start//900+2)*900]
    references = {b-900: {"values": {"close": 100.}} for b in boundaries}
    end = start+7200
    data = quote_inputs(start, end, boundaries, references)
    obj = quotes.request([], start, end, data)
    # Request validation needs original preservation pins; the parser itself
    # verifies the complete quote bytes, provenance, policy and clock.
    _, _, groups, ticks, duplicates = econ.replay_inputs(obj, data)
    assert sorted(groups) == boundaries
    assert all(set(g) == set(econ.STRATEGIES) for g in groups.values())
    assert len(ticks) == 4 and duplicates == 0


@pytest.mark.skipif(os.environ.get("GTX_SIGNED_ECONOMIC_SCALE") not in ("4", "100"),
                    reason="explicit opt-in synthetic economic scale mode (4 or 100)")
def test_original_evidence_signed_economic_scale(tmp_path, witnesses, record_property):
    count = int(os.environ["GTX_SIGNED_ECONOMIC_SCALE"])
    fixture = scale.build_fixture(tmp_path, witnesses, count)
    catalog, root, raw, sha, registration, trust, receipts, pins, entries = fixture
    req = signed.campaign.request(raw, sha)
    assert req["source"]["offset_seconds"] == 0
    start, end = req["window_start_utc"], req["window_end_utc"]
    cutoff = req["training_cutoff_utc"]
    index = preserve.encoded(entries)
    evaluation = scale.make_evaluation(sha, registration, pins, index)
    eval_req = signed.reconcile.evaluation_request(evaluation, preserve.digest(evaluation),
                                                  req, sha, registration, index)
    # Only an original preserved closed-bar snapshot supplies price references.
    # Neither fitted hypotheses nor outcome labels select the synthetic paths.
    snapshot = causal.build([catalog[pin] for pin in sorted(pins)],
                            decision.cohort_request(eval_req, end))
    refs = econ.signal_index(snapshot, req["source"])
    boundaries = [((start+i*scale.STEP)//900+1)*900 for i in range(count)]
    data = quote_inputs(start, end, boundaries, refs)
    declared = preserve.encoded(dict(json.loads(contracts.economic_contract(raw, registration, data)),
                                     schema=2, account_binding=session.binding(req["source"]["server"], 1),
                                     observation_magic=1))
    keys = reg.policy_for(witnesses, cutoff, end)
    signed_trust, economic_receipts = reg.sign(keys, declared, [start-2, start-1])
    assert signed_trust == trust

    def run(inputs):
        replay = preserve.encoded(quotes.request(
            [], start, end, inputs, training_cutoff_utc=cutoff,
            preservation_manifest_sha256=sorted(pins)))
        return signed.report(catalog, root, raw, sha, registration, trust, receipts,
                             evaluation, preserve.digest(evaluation), index,
                             declared, preserve.digest(declared), economic_receipts,
                             replay, preserve.digest(replay), inputs,
                             include_boundary_inventory=True)

    result = run(data)
    inventory = result["observed_boundary_inventory"]["inventory"]
    assert result["observed_eligible_origins"] == result["signed_commitments"] == count
    assert inventory["matched_groups"] == inventory["eligible_origins"] == count
    assert inventory["missing_groups"] == inventory["unused_groups"] == 0
    assert len(result["ledger"]) == count
    assert result["economic_policy_signature_screen"]["declared_quorum_met"]
    assert result["observation_identity"]["declared_identity_matched"]
    assert result["report_sha256"] == scenario.sha(
        {k: v for k, v in result.items() if k != "report_sha256"})
    assert result["actual_account_pnl"] is None
    assert not result["economic_parity_verified"] and not result["official_ea_baseline_verified"]
    assert not result["new_order_authorized"] and not result["profitability_verified"]
    if count == 4:
        assert result["comparison"] is None
        assert result["observed_boundary_inventory"]["economic_scoring_blocked"]
        assert all(v is None for row in result["ledger"] for v in row["net_r"].values())
    else:
        assert result["status"] == "SIGNED_OBSERVED_ECONOMIC_SCREEN_SCORED", result["review_flags"]
        assert not result["review_flags"]
        comparison = result["comparison"]
        assert comparison["eligible"] == comparison["common_complete"] == count
        assert comparison["coverage"] == 1.0
        assert comparison["matched_labeled_sample"]["passes_minimum"]
        assert all(row["net_r"]["ABSTENTION_BASELINE"] == 0. for row in result["ledger"])
        assert all(row["reference_price"]["preserved_close"] ==
                   row["reference_price"]["shadow_signal_close"] for row in result["ledger"])
        assert not result["observed_boundary_inventory"]["economic_scoring_blocked"]

    # A removed quote group cannot change the signed policy or denominator.
    # On mode 100 the existing sample floors must suppress aggregate metrics.
    missing = quote_inputs(start, end, boundaries[:-1], refs)
    assert missing["policy"] == data["policy"]
    blocked = run(missing)
    inv = blocked["observed_boundary_inventory"]["inventory"]
    assert blocked["observed_eligible_origins"] == blocked["signed_commitments"] == count
    assert inv["matched_groups"] == count-1 and inv["missing_groups"] == 1
    assert inv["unused_groups"] == 0
    assert blocked["status"] == "ECONOMIC_CAMPAIGN_REVIEW_REQUIRED"
    assert blocked["observed_boundary_inventory"]["economic_scoring_blocked"]
    assert blocked["frozen_model_sha256"] == result["frozen_model_sha256"]
    if count == 100:
        assert blocked["comparison"]["common_complete"] == count-1
        assert "INSUFFICIENT_MATCHED_HOLDOUT_SAMPLE" in blocked["review_flags"]
        assert "descriptive_metrics" not in blocked["comparison"]
        assert "conditional_minus_reference_mean_r" not in blocked["comparison"]
        missing_origin = inv["missing"][0]["origin_event_sha256"]
        row = next(r for r in blocked["ledger"] if r["row_id"] == missing_origin)
        assert all(v is None for v in row["net_r"].values())
    else:
        assert blocked["comparison"] is None
    assert not blocked["new_order_authorized"]
    evidence = {"schema": 1, "model": "GTX_SYNTHETIC_ECONOMIC_SCALE_RECONCILIATION_V1",
                "synthetic_origins": count, "economic_status": result["status"],
                "economic_report_sha256": result["report_sha256"],
                "missing_quote_report_sha256": blocked["report_sha256"],
                "observed_eligible_origins": result["observed_eligible_origins"],
                "signed_commitments": result["signed_commitments"],
                "matched_quote_groups": inventory["matched_groups"],
                "missing_case_observed_origins": blocked["observed_eligible_origins"],
                "missing_case_matched_quote_groups": inv["matched_groups"],
                "missing_quote_groups": inv["missing_groups"],
                "missing_case_status": blocked["status"],
                "missing_case_aggregate_suppressed": True,
                "same_cost_policy": True, "synthetic_only": True,
                "acceptance_certified": False, "new_order_authorized": False}
    encoded = json.dumps(evidence, sort_keys=True, allow_nan=False)
    record_property("gtx_economic_scale_reconciliation_v1", encoded)
    print(encoded)

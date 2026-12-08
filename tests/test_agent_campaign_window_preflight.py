"""Campaign proposal preflight: no market data or real account permissions."""
import json

import pytest

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_integrated_campaign_registration as campaign
from scripts import agent_integrated_campaign_reconciliation as reconcile
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_causal_data_intelligence import SOURCE
from tests.test_agent_semantic_memory import NOW


def proposal(start, end):
    return preserve.encoded({"schema": 1, "source": SOURCE,
                             "declared_source_type": "SYNTHETIC",
                             "training_cutoff_utc": start-2*campaign.DAY,
                             "window_start_utc": start, "window_end_utc": end,
                             "preservation_manifest_sha256": ["a"*64],
                             "trust_policy_sha256": "b"*64})


@pytest.mark.parametrize("offset", [0, 10, 899])
def test_exact_boundary_and_legacy_contract(offset):
    start = (NOW//scenario.PERIOD)*scenario.PERIOD+offset
    earliest = ((start+prob.MIN_SPAN)//scenario.PERIOD+1)*scenario.PERIOD
    earliest += scenario.HORIZON_BARS*scenario.PERIOD
    for end, feasible in ((start+prob.MIN_SPAN, False), (earliest-1, False),
                          (earliest, True), (start+8*campaign.DAY, True)):
        raw = proposal(start, end)
        pin = preserve.digest(raw)
        req = campaign.request(raw, pin)  # legacy proposals remain readable
        result = campaign.preflight_window(raw, pin)
        assert result["window_feasibility"] == reconcile.window_feasibility(req)
        assert result["window_feasibility"]["minimum_span_feasible"] is feasible
        assert result["earliest_feasible_window_end_utc"] == earliest
        assert result["additional_window_seconds_required"] == max(0, earliest-end)
        assert not result["window_feasibility"]["sample_sufficiency_guaranteed"]
        assert not result["campaign_start_authorized"] and not result["new_order_authorized"]
        assert result["request_sha256"] == pin
        assert result["report_sha256"] == scenario.sha(
            {k: v for k, v in result.items() if k != "report_sha256"})


def test_preflight_rejects_wrong_digest():
    raw = proposal(NOW, NOW+8*campaign.DAY)
    with pytest.raises(ValueError, match="digest mismatch"):
        campaign.preflight_window(raw, "0"*64)


@pytest.mark.parametrize("days,code", [(7, 2), (8, 0)])
def test_check_window_cli_without_training_bundles(tmp_path, monkeypatch, capsys, days, code):
    raw = proposal(NOW, NOW+days*campaign.DAY)
    source, output = tmp_path/"proposal.json", tmp_path/"screen.json"
    source.write_bytes(raw)
    monkeypatch.setattr("sys.argv", ["gtx", "check-window", "--campaign", str(source),
                        "--expected-campaign-sha256", preserve.digest(raw), "--output", str(output)])
    if code:
        with pytest.raises(SystemExit) as exc:
            campaign.main()
        assert exc.value.code == code
    else:
        campaign.main()
    result = json.loads(output.read_bytes())
    assert json.loads(capsys.readouterr().out) == result
    assert output.read_bytes() == preserve.encoded(campaign.preflight_window(raw, preserve.digest(raw)))
    assert source.read_bytes() == raw


def test_new_register_rejects_infeasible_before_reconstructing(tmp_path, monkeypatch, capsys):
    raw = proposal(NOW, NOW+7*campaign.DAY)
    source, output = tmp_path/"proposal.json", tmp_path/"registration.json"
    source.write_bytes(raw)

    def never(*args):
        pytest.fail("infeasible proposal reached reconstruction")

    monkeypatch.setattr(campaign, "registration", never)
    monkeypatch.setattr("sys.argv", ["gtx", "register", "--training-bundle", str(tmp_path/"unused"),
                        "--campaign", str(source), "--expected-campaign-sha256", preserve.digest(raw),
                        "--output", str(output)])
    with pytest.raises(SystemExit) as exc:
        campaign.main()
    assert exc.value.code == 2
    assert "minimum sample span" in capsys.readouterr().err
    assert not output.exists()
    assert source.read_bytes() == raw


def test_other_actions_still_require_training_bundle(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["gtx", "verify-registration", "--campaign", "proposal.json",
                        "--expected-campaign-sha256", "a"*64, "--output", "report.json"])
    with pytest.raises(SystemExit) as exc:
        campaign.main()
    assert exc.value.code == 2
    assert "--training-bundle is required" in capsys.readouterr().err

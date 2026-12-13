"""Financial preview tests; no ledger, broker or live data access."""
import pytest

from dashboard.financial_preview import Scenario, present_financial_preview
from dashboard.presentation import Evidence, Language


@pytest.mark.parametrize("scenario", list(Scenario))
@pytest.mark.parametrize("evidence", list(Evidence))
@pytest.mark.parametrize("language", list(Language))
def test_scope_and_actual_financial_metrics(scenario, evidence, language):
    result = present_financial_preview(scenario, evidence, language)
    synthetic = evidence is Evidence.FIXTURE
    missing = "N/D" if language is Language.ES else "N/A"
    assert result["scope"] == ("SYNTHETIC_FINANCIAL_EXAMPLE" if synthetic
                               else "OFFLINE_FINANCIAL_PREVIEW")
    assert result["scenario"] == (scenario.value if synthetic else None)
    assert result["data_status"] == evidence.value
    assert result["language"] == language.value
    assert result["connection"] == "UNKNOWN"
    for key in ("account", "account_currency", "asset_performance", "modeled_costs",
                "observed_at_utc"):
        assert result[key] is None
    for key in ("ledger_reconciled", "actual_costs_verified", "profitability_verified",
                "intraday_extrema_verified", "capital_preservation_verified"):
        assert result[key] is False
    assert all(v is False for v in result["permissions"].values())
    assert all(r["value"] is None and r["unit"] is None and r["display"] == missing
               and r["status"] == "NOT_PROVIDED" and r["source_ref"] is None
               for r in result["account_metrics"])
    assert len(result["reference_metrics"]) == 7
    for row in result["reference_metrics"]:
        assert row["unit"] in ("INDEX_POINTS", "BASIS_POINTS", "COUNT")
        assert row["source_ref"] is None
        if not synthetic:
            assert row["value"] is None
        assert row["status"] == ("NOT_PROVIDED" if row["value"] is None else "SYNTHETIC")
        assert row["display"] == (missing if row["value"] is None else str(row["value"]))


def values(scenario):
    return {r["id"]: r["value"] for r in
            present_financial_preview(scenario, Evidence.FIXTURE)["reference_metrics"]}


def test_unresolved_exposure_never_invents_final_balance():
    rows = values(Scenario.UNRESOLVED_EXPOSURE)
    assert rows["unresolved_admitted"] == 1
    assert rows["remaining_reserved_bps"] == 100
    assert rows["final_reference_balance_index"] is None
    assert rows["max_closed_drawdown_bps"] is None
    assert rows["max_observed_drawdown_bps"] is None


@pytest.mark.parametrize("scenario", [Scenario.CLOSED_GAIN, Scenario.CLOSED_LOSS])
def test_closed_examples_distinguish_drawdowns_and_zero(scenario):
    rows = values(scenario)
    assert rows["remaining_reserved_bps"] == rows["unresolved_admitted"] == 0
    assert rows["final_reference_balance_index"] == rows["closed_only_balance_index"]
    assert rows["max_closed_drawdown_bps"] != rows["max_observed_drawdown_bps"]
    assert rows["reference_capital_index"] == 100
    assert (rows["closed_only_balance_index"] > 100) is (scenario is Scenario.CLOSED_GAIN)


def test_localization_preserves_identity_and_units():
    es = present_financial_preview(evidence=Evidence.FIXTURE)
    en = present_financial_preview(evidence=Evidence.FIXTURE, language=Language.EN)
    for key in ("reference_metrics", "account_metrics"):
        for a, b in zip(es[key], en[key], strict=True):
            assert a["id"] == b["id"] and a["unit"] == b["unit"] and a["value"] == b["value"]
            assert a["label"] != b["label"]
    assert es["notice"] != en["notice"]


def test_projection_isolation_and_invalid_evidence():
    result = present_financial_preview(evidence=Evidence.FIXTURE)
    result["permissions"]["real_orders"] = True
    result["reference_metrics"][0]["value"] = 999
    fresh = present_financial_preview(evidence=Evidence.FIXTURE)
    assert fresh["reference_metrics"][0]["value"] == 100
    assert fresh["permissions"]["real_orders"] is False
    assert all(row["value"] is None for row in
               present_financial_preview(evidence=Evidence.ERROR)["reference_metrics"])


@pytest.mark.parametrize("kwargs", [
    {"scenario": "CLOSED_GAIN"}, {"evidence": "SYNTHETIC"}, {"language": "es"},
    {"scenario": {}},
])
def test_untyped_inputs(kwargs):
    with pytest.raises(TypeError):
        present_financial_preview(**kwargs)

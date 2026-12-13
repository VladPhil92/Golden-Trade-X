"""Disconnected financial supervision view, not a ledger or report parser.

Built-in teaching examples use normalized index points and basis points,
never account currency. No calculations from trading records or permissions.
"""
from enum import Enum
from types import MappingProxyType

from dashboard.presentation import Evidence, Language

class Scenario(str, Enum):
    CLOSED_GAIN = "CLOSED_GAIN"
    UNRESOLVED_EXPOSURE = "UNRESOLVED_EXPOSURE"
    CLOSED_LOSS = "CLOSED_LOSS"


# Mirror the meanings (not report ingestion) of OFFLINE_FINANCIAL_REPORT_V1.
# All example values are hand-authored, not recomputed or observed.
_FIELDS = MappingProxyType({
    "reference_capital_index": ("Capital de referencia", "Reference capital", "INDEX_POINTS"),
    "closed_only_balance_index": ("Balance simulado de resultados cerrados", "Closed-only simulated balance", "INDEX_POINTS"),
    "final_reference_balance_index": ("Balance final de referencia", "Final reference balance", "INDEX_POINTS"),
    "max_closed_drawdown_bps": ("Drawdown de resultados cerrados", "Closed-results drawdown", "BASIS_POINTS"),
    "max_observed_drawdown_bps": ("Drawdown de liquidación muestreada", "Sampled liquidation drawdown", "BASIS_POINTS"),
    "remaining_reserved_bps": ("Reserva nominal pendiente", "Remaining nominal reserve", "BASIS_POINTS"),
    "unresolved_admitted": ("Posiciones simuladas sin resolver", "Unresolved simulated positions", "COUNT"),
})
_EXAMPLES = MappingProxyType({
    Scenario.CLOSED_GAIN: (100, 103, 103, 200, 350, 0, 0),
    Scenario.UNRESOLVED_EXPOSURE: (100, 100, None, None, None, 100, 1),
    Scenario.CLOSED_LOSS: (100, 97, 97, 300, 450, 0, 0),
})
_ACCOUNT_FIELDS = MappingProxyType({
    "balance": ("Saldo de cuenta", "Account balance"),
    "equity": ("Patrimonio de cuenta", "Account equity"),
    "net_pnl": ("Resultado neto real", "Actual net P&L"),
    "drawdown": ("Drawdown real", "Actual drawdown"),
    "exposure": ("Exposición real", "Actual exposure"),
    "costs": ("Costes efectivos", "Actual costs"),
})


def present_financial_preview(scenario: Scenario = Scenario.CLOSED_GAIN,
                              evidence: Evidence = Evidence.EMPTY,
                              language: Language = Language.ES):
    """Return a fresh display-only projection with no current financial claims."""
    if not isinstance(scenario, Scenario) or not isinstance(evidence, Evidence) or not isinstance(language, Language):
        raise TypeError("Expected typed offline scenario, evidence and language")
    index = 0 if language is Language.ES else 1
    es = index == 0
    synthetic = evidence is Evidence.FIXTURE
    values = _EXAMPLES[scenario] if synthetic else (None,) * len(_FIELDS)
    missing = "N/D" if es else "N/A"
    rows = [
        {"id": key, "label": labels[index], "unit": labels[2], "value": value,
         "display": missing if value is None else str(value),
         "status": "SYNTHETIC" if value is not None else "NOT_PROVIDED",
         "source_ref": None}
        for (key, labels), value in zip(_FIELDS.items(), values, strict=True)
    ]
    return {
        "schema_version": 1,
        "scope": "SYNTHETIC_FINANCIAL_EXAMPLE" if synthetic else "OFFLINE_FINANCIAL_PREVIEW",
        "scenario": scenario.value if synthetic else None,
        "language": language.value,
        "data_status": evidence.value,
        "notice": ("Ejemplo inventado, no es saldo, rentabilidad ni evidencia de replay."
                   if es else "Invented example, not account balance, profitability or replay evidence.")
                  if synthetic else ("No hay evidencia financiera utilizable."
                                     if es else "No usable financial evidence."),
        "reference_metrics": rows,
        "account_metrics": [{"id": key, "label": labels[index], "value": None,
                             "unit": None, "display": missing, "status": "NOT_PROVIDED",
                             "source_ref": None} for key, labels in _ACCOUNT_FIELDS.items()],
        "account": None,
        "account_currency": None,
        "asset_performance": None,
        "modeled_costs": None,
        "observed_at_utc": None,
        "connection": "UNKNOWN",
        "ledger_reconciled": False,
        "actual_costs_verified": False,
        "profitability_verified": False,
        "intraday_extrema_verified": False,
        "capital_preservation_verified": False,
        "permissions": {"demo_orders": False, "real_orders": False,
                        "risk_changes": False, "model_promotion": False},
    }

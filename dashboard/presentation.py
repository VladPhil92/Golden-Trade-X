"""Framework-neutral, disconnected presentation preparation for GTX UI-03.

This is a synthetic UI model, not a broker adapter or production snapshot parser.
No IO, permissions, live state, persistence or trading API.
"""
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import Enum
from types import MappingProxyType


class View(str, Enum):
    OVERVIEW = "overview"
    ACCOUNTS = "accounts"
    MARKET = "market"
    DECISIONS = "decisions"
    OPERATIONS = "operations"
    RISK = "risk"
    PORTFOLIO = "portfolio"
    PERFORMANCE = "performance"
    MEMORY = "memory"
    LEARNING = "learning"
    SYSTEM = "system"
    ADMINISTRATION = "administration"


class Language(str, Enum):
    ES = "es"
    EN = "en"


class Theme(str, Enum):
    DARK = "dark"
    LIGHT = "light"


class Evidence(str, Enum):
    EMPTY = "NOT_PROVIDED"
    FIXTURE = "SYNTHETIC"
    ERROR = "INVALID"


_LABELS = MappingProxyType({
    View.OVERVIEW: ("Resumen", "Overview"),
    View.ACCOUNTS: ("Cuentas y bróker", "Accounts & Broker"),
    View.MARKET: ("Mercado", "Market Intelligence"),
    View.DECISIONS: ("Decisiones", "Decision Center"),
    View.OPERATIONS: ("Operaciones", "Trading Operations"),
    View.RISK: ("Riesgo", "Risk Management"),
    View.PORTFOLIO: ("Cartera", "Portfolio Management"),
    View.PERFORMANCE: ("Rendimiento", "Financial Performance"),
    View.MEMORY: ("Memoria y datos", "Memory & Data"),
    View.LEARNING: ("Aprendizaje", "Learning & Research"),
    View.SYSTEM: ("Sistema", "System Health"),
    View.ADMINISTRATION: ("Administración", "Administration"),
})
_STATUS = MappingProxyType({
    Evidence.EMPTY: ("Sin evidencia", "No evidence"),
    Evidence.FIXTURE: ("Datos sintéticos · no financieros", "Synthetic data · not financial"),
    Evidence.ERROR: ("Evidencia inválida · datos descartados", "Invalid evidence · data discarded"),
})


@dataclass(frozen=True)
class ShellState:
    """Local presentation choices only; no account, permission or process control."""
    view: View = View.OVERVIEW
    language: Language = Language.ES
    theme: Theme = Theme.DARK
    evidence: Evidence = Evidence.EMPTY

    def __post_init__(self):
        for value, expected in (
            (self.view, View), (self.language, Language),
            (self.theme, Theme), (self.evidence, Evidence),
        ):
            if not isinstance(value, expected):
                raise ValueError("Invalid presentation state")

    def navigate(self, view: View):
        return replace(self, view=view)

    def with_language(self, language: Language):
        return replace(self, language=language)

    def with_theme(self, theme: Theme):
        return replace(self, theme=theme)

    def with_evidence(self, evidence: Evidence):
        return replace(self, evidence=evidence)


def _localized(pair, language):
    return pair[0 if language is Language.ES else 1]


def _number(value, language):
    if value is None:
        return "N/D" if language is Language.ES else "N/A"
    result = format(value, "f")
    return result.replace(".", ",") if language is Language.ES else result


def present(state: ShellState):
    """Return a fresh, display-only projection. Only a built-in fixture is supported."""
    if not isinstance(state, ShellState):
        raise TypeError("Expected ShellState")
    language = state.language
    missing = _number(None, language)
    fixture = state.evidence is Evidence.FIXTURE
    return {
        "schema_version": 1,
        "view": state.view.value,
        "title": _localized(_LABELS[state.view], language),
        "language": language.value,
        "theme": state.theme.value,
        "navigation": [
            {"id": view.value, "label": _localized(_LABELS[view], language),
             "selected": view is state.view}
            for view in View
        ],
        "scope": "SYNTHETIC" if fixture else "UNKNOWN",
        "data_status": state.evidence.value,
        "status_label": _localized(_STATUS[state.evidence], language),
        "connection": "UNKNOWN",
        "mode_label": _localized(("Solo lectura · sin conexión al bróker",
                                  "Read only · no broker connection"), language),
        "account": None,
        "decision": None,
        "financial_display": {key: missing for key in ("balance", "equity", "net_pnl", "drawdown")},
        "illustrative_values": {
            "unit": "UNITLESS",
            "zero": _number(Decimal("0") if fixture else None, language),
            "sample": _number(Decimal("2.5") if fixture else None, language),
        },
        "permissions": {"demo_orders": False, "real_orders": False,
                        "risk_changes": False, "model_promotion": False},
    }

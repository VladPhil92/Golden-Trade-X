"""Disconnected first-launch wizard model for UI-03 preparation.

No files, environment probing, credentials, broker calls or operational actions.
Preferences exist only in local immutable state.
"""
from dataclasses import dataclass, replace
from enum import Enum

from dashboard.navigation import Navigation
from dashboard.presentation import Language, Theme


class Step(str, Enum):
    WELCOME = "welcome"
    PREFERENCES = "preferences"
    MODES = "modes"
    REQUIREMENTS = "requirements"
    REVIEW = "review"
    COMPLETE = "complete"


_STEPS = tuple(Step)
_COPY = {
    Step.WELCOME: ("Bienvenido a Golden Trade X", "Welcome to Golden Trade X",
                   "Conoce el centro de investigación y supervisión.", "Explore the research and monitoring center."),
    Step.PREFERENCES: ("Preferencias visuales", "Display preferences",
                       "Selecciona idioma y tema.", "Select language and theme."),
    Step.MODES: ("Modos de funcionamiento", "Operating modes",
                 "Esta preparación solo permite una vista offline.", "This preparation only supports an offline view."),
    Step.REQUIREMENTS: ("Requisitos pendientes", "Pending requirements",
                        "No se ha inspeccionado el equipo ni la cuenta.", "The computer and account have not been inspected."),
    Step.REVIEW: ("Revisar preferencias", "Review preferences",
                  "Continuar abre una vista vacía sin conexión al bróker.", "Continuing opens an empty view without broker connectivity."),
    Step.COMPLETE: ("Preparación finalizada", "Preparation complete",
                    "Solo se completó la orientación local.", "Only local orientation has been completed."),
}

_REQUIREMENTS = (
    ("windows", "Windows compatible", "Compatible Windows"),
    ("resources", "Recursos del equipo", "Computer resources"),
    ("mt5", "Instalación de MetaTrader 5", "MetaTrader 5 installation"),
    ("broker", "Identidad de cuenta y bróker", "Account and broker identity"),
    ("acceptance", "Validación operativa", "Operational acceptance"),
)


@dataclass(frozen=True)
class FirstLaunch:
    step: Step = Step.WELCOME
    language: Language = Language.ES
    theme: Theme = Theme.DARK
    acknowledged_limits: bool = False

    def __post_init__(self):
        if not isinstance(self.step, Step) or not isinstance(self.language, Language) or not isinstance(self.theme, Theme):
            raise ValueError("Invalid first-launch state")
        if type(self.acknowledged_limits) is not bool:
            raise ValueError("Invalid acknowledgement")
        if self.step in (Step.REVIEW, Step.COMPLETE) and not self.acknowledged_limits:
            raise ValueError("Offline limitations must be acknowledged")

    def with_preferences(self, language: Language, theme: Theme):
        if self.step is not Step.PREFERENCES:
            raise ValueError("Preferences are editable only in the preferences step")
        return replace(self, language=language, theme=theme)

    def acknowledge(self, value: bool):
        if self.step is not Step.REQUIREMENTS or type(value) is not bool:
            raise ValueError("Acknowledgement belongs to the requirements step")
        return replace(self, acknowledged_limits=value)

    def next(self):
        if self.step is Step.COMPLETE:
            return self
        if self.step is Step.REQUIREMENTS and not self.acknowledged_limits:
            raise ValueError("Offline limitations must be acknowledged")
        return replace(self, step=_STEPS[_STEPS.index(self.step) + 1])

    def back(self):
        if self.step is Step.WELCOME:
            return self
        if self.step is Step.COMPLETE:
            raise ValueError("Completed orientation cannot be rewound; reset explicitly")
        target = _STEPS[_STEPS.index(self.step) - 1]
        return replace(self, step=target, acknowledged_limits=False)

    def reset(self):
        return FirstLaunch()

    def open_preview(self):
        if self.step is not Step.COMPLETE:
            raise ValueError("Complete local orientation first")
        return Navigation().with_language(self.language).with_theme(self.theme)


def describe_first_launch(state: FirstLaunch):
    if not isinstance(state, FirstLaunch):
        raise TypeError("Expected FirstLaunch")
    es = state.language is Language.ES
    title_es, title_en, help_es, help_en = _COPY[state.step]
    return {
        "schema_version": 1,
        "scope": "OFFLINE_FIRST_LAUNCH_ONLY",
        "step": state.step.value,
        "step_number": _STEPS.index(state.step) + 1,
        "step_count": len(_STEPS),
        "title": title_es if es else title_en,
        "description": help_es if es else help_en,
        "language": state.language.value,
        "theme": state.theme.value,
        "acknowledged_limits": state.acknowledged_limits,
        "can_continue": state.step is not Step.COMPLETE and (
            state.step is not Step.REQUIREMENTS or state.acknowledged_limits),
        "can_go_back": state.step not in (Step.WELCOME, Step.COMPLETE),
        "requirements": [{"id": key, "label": label_es if es else label_en,
                          "status": "NOT_CHECKED"} for key, label_es, label_en in _REQUIREMENTS],
        "modes": [{"id": "offline_preview", "available": True},
                  {"id": "broker_observation", "available": False},
                  {"id": "demo_trading", "available": False},
                  {"id": "real_trading", "available": False}],
        "orientation_complete": state.step is Step.COMPLETE,
        "operational_ready": False,
        "connection": "UNKNOWN",
        "account": None,
        "permissions": {"demo_orders": False, "real_orders": False,
                        "risk_changes": False, "model_promotion": False},
    }

"""Disconnected seven-frame market presentation examples.

Uses the acquisition registry for frame identity only, not its runtime.
No prices, market features, prediction, external input or trading authority.
"""
from dataclasses import dataclass, replace
from enum import Enum
from types import MappingProxyType

from dashboard.presentation import Language, Evidence
from scripts.agent_timeframe_registry import FRAMES, PROFILES


class Instrument(str, Enum):
    GOLD = "GOLD"
    BITCOIN = "BTCUSD"


# Illustration only, not calculated indicators or a historical replay.
_PATTERNS = MappingProxyType({
    Instrument.GOLD: ("UP", "UP", "FLAT", "DOWN", "UP", "UP", "FLAT"),
    Instrument.BITCOIN: ("DOWN", "FLAT", "DOWN", "UP", "DOWN", "FLAT", "UP"),
})
_LABELS = MappingProxyType({
    "UP": ("Ascendente", "Rising"),
    "DOWN": ("Descendente", "Falling"),
    "FLAT": ("Lateral", "Flat"),
    "UNKNOWN": ("N/D", "N/A"),
})
_FRAME_IDS = PROFILES["SEVEN_FRAME_RESEARCH"]


@dataclass(frozen=True)
class MarketPreview:
    instrument: Instrument = Instrument.GOLD
    language: Language = Language.ES
    evidence: Evidence = Evidence.EMPTY
    selected_frame: str = "M15"

    def __post_init__(self):
        if not isinstance(self.instrument, Instrument) or not isinstance(self.language, Language):
            raise ValueError("Invalid market preview selection")
        if not isinstance(self.evidence, Evidence):
            raise ValueError("Invalid preview evidence")
        if type(self.selected_frame) is not str or self.selected_frame not in _FRAME_IDS:
            raise ValueError("Unsupported preview timeframe")

    def with_instrument(self, instrument: Instrument):
        if not isinstance(instrument, Instrument):
            raise ValueError("Expected Instrument")
        if instrument is self.instrument:
            return self
        # Changing asset clears evidence and the old selection.
        return replace(self, instrument=instrument, evidence=Evidence.EMPTY, selected_frame="M15")

    def with_evidence(self, evidence: Evidence):
        return replace(self, evidence=evidence)

    def with_language(self, language: Language):
        return replace(self, language=language)

    def select(self, timeframe: str):
        return replace(self, selected_frame=timeframe)


def present_market_preview(state: MarketPreview):
    if not isinstance(state, MarketPreview):
        raise TypeError("Expected MarketPreview")
    es = state.language is Language.ES
    index = 0 if es else 1
    synthetic = state.evidence is Evidence.FIXTURE
    directions = _PATTERNS[state.instrument] if synthetic else ("UNKNOWN",) * len(_FRAME_IDS)
    rows = []
    for timeframe, direction in zip(_FRAME_IDS, directions):
        frame = FRAMES[timeframe]
        rows.append({
            "timeframe": timeframe,
            "nominal_seconds": frame.nominal_seconds,
            "boundary_kind": frame.boundary_kind,
            "selected": timeframe == state.selected_frame,
            "illustrative_direction": direction,
            "direction_label": _LABELS[direction][index],
            "data_status": state.evidence.value,
            "close": None,
            "volatility": None,
            "last_closed_at_utc": None,
            "received_at_utc": None,
            "source_ref": None,
        })
    return {
        "schema_version": 1,
        "scope": "SYNTHETIC_MARKET_PREVIEW" if synthetic else "OFFLINE_MARKET_PREVIEW",
        "instrument": state.instrument.value,
        "language": state.language.value,
        "data_status": state.evidence.value,
        "selected_frame": state.selected_frame,
        "frames": rows,
        "notice": (
            ("Ejemplo sintético; no es análisis del mercado." if es
             else "Synthetic example; not market analysis.") if synthetic else
            ("Sin datos utilizables del mercado." if es else "No usable market data.")
        ),
        "connection": "UNKNOWN",
        "account": None,
        "decision": None,
        "alignment_score": None,
        "historical_coverage_verified": False,
        "live_market_verified": False,
        "new_order_authorized": False,
        "training_authorized": False,
    }

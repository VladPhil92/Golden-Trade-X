"""Versioned research frame profile; does not modify the legacy perception contract."""
from types import MappingProxyType

PROFILE_ID = "GTX_MTF_RESEARCH_V1"
FRAME_SECONDS = MappingProxyType({
    "M1": 60, "M5": 300, "M15": 900, "M30": 1800,
    "H1": 3600, "H4": 14400, "D1": 86400,
})
LEGACY_FRAMES = ("M15", "H1", "H4")


def nominal_seconds(frame):
    """Nominal duration only; D1 actual close needs broker calendar evidence."""
    if frame not in FRAME_SECONDS:
        raise ValueError("unsupported timeframe")
    return FRAME_SECONDS[frame]

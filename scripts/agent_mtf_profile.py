"""Compatibility view of the canonical GTX 14.1 timeframe registry."""
from types import MappingProxyType

try:
    from scripts import agent_timeframe_registry as registry
except ModuleNotFoundError:
    from importlib.util import find_spec
    if find_spec("scripts") is not None:
        raise
    import agent_timeframe_registry as registry

# Preserve the M1 pilot report identifier; no second source of frame geometry.
PROFILE_ID = "GTX_MTF_RESEARCH_V1"
FRAME_SECONDS = MappingProxyType({name: spec.nominal_seconds
                                 for name, spec in registry.FRAMES.items()})
LEGACY_FRAMES = registry.PROFILES["LEGACY_THREE_FRAME"]


def nominal_seconds(frame):
    """Nominal duration only; D1 actual close needs retained calendar evidence."""
    return registry.frame(frame).nominal_seconds

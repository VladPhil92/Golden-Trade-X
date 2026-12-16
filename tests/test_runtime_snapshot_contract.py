"""El planificador forward-demo debe esperar exactamente la huella que emite el EA.

Si ``BuildResearchConfigSnapshot()`` y ``SNAPSHOT_FIELDS`` divergen (campos,
orden o tipo), el hash de configuración esperado nunca coincide con el de una
sesión real y la validación forward-demo falla siempre.
"""
import re
from pathlib import Path

import pytest

from scripts.forward_demo_planner import SNAPSHOT_FIELDS, canonical_runtime_snapshot
from scripts.validate_set import REQUIRED

ROOT = Path(__file__).resolve().parents[1]
EA = ROOT / "MQL5" / "Experts" / "GoldenTradeX" / "GoldenTradeX.mq5"
PRESETS = [
    ROOT / "config" / "GoldenTradeX.set",
    ROOT / "config" / "GoldenTradeX_XAGUSD.set",
    ROOT / "config" / "research" / "GoldenTradeX_GOLD_M15_adaptive.experimental.set",
    ROOT / "config" / "research" / "GoldenTradeX_BTCUSD_M15.experimental.set",
    ROOT / "config" / "demo" / "GoldenTradeX_GOLD_DEMO.set",
    ROOT / "config" / "demo" / "GoldenTradeX_BTCUSD_DEMO.set",
]
DEMO_PRESETS = [p for p in PRESETS if p.parent.name == "demo"]


def _ea_snapshot_fields():
    text = EA.read_text(encoding="utf-8-sig")
    start = text.index("string BuildResearchConfigSnapshot")
    body = text[start : text.index("return s;", start)]
    fields = []
    for m in re.finditer(r's \+= "\|?(Inp\w+)=" \+ (.+);', body):
        expr = m.group(2)
        kind = "bool" if expr.startswith("B(") else "float" if expr.startswith("DoubleToString") else "int"
        fields.append((m.group(1), kind))
    return fields


def test_planner_fields_match_ea_snapshot_exactly():
    assert list(SNAPSHOT_FIELDS) == _ea_snapshot_fields()


def test_every_ea_snapshot_input_is_a_required_preset_key():
    missing = [k for k, _ in _ea_snapshot_fields() if k not in REQUIRED]
    assert missing == []


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.name)
def test_presets_produce_a_full_canonical_snapshot(preset):
    snapshot, canonical = canonical_runtime_snapshot(preset)
    assert len(canonical) == len(SNAPSHOT_FIELDS)
    expected = {
        "GoldenTradeX_BTCUSD_DEMO.set": "2000",
        "GoldenTradeX_GOLD_DEMO.set": "60",
    }.get(preset.name, "20")
    assert canonical["InpMaxSlippagePoints"] == expected
    assert snapshot.count("|") == len(SNAPSHOT_FIELDS) - 1


@pytest.mark.parametrize("preset", DEMO_PRESETS, ids=lambda p: p.name)
def test_demo_candidates_are_hardened_and_never_allow_real_trading(preset):
    _, canonical = canonical_runtime_snapshot(preset)
    assert canonical["InpAllowRealTrading"] == "0"
    assert canonical["InpNewsCalendarPolicy"] == "1"  # FAIL_CLOSED
    assert float(canonical["InpMinInitialRR"]) >= 1.0


def test_demo_candidates_use_unique_magic_numbers():
    magics = {}
    for preset in PRESETS:
        _, canonical = canonical_runtime_snapshot(preset)
        magics.setdefault(canonical["InpMagicNumber"], []).append(preset.name)
    assert all(len(v) == 1 for v in magics.values()), magics


def test_kill_switch_reset_script_requires_explicit_confirmation():
    script = (ROOT / "MQL5" / "Scripts" / "GoldenTradeX_ResetKillSwitch.mq5").read_text(encoding="utf-8-sig")
    assert "input bool  InpConfirm     = false;" in script
    assert "GtxResetKillSwitch(InpMagicNumber, InpConfirm)" in script

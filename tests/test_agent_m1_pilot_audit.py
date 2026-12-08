"""Offline M1 structural checks with synthetic evidence only."""
import csv
import io
from datetime import datetime, timezone

import pytest

from scripts.agent_mtf_profile import FRAME_SECONDS, LEGACY_FRAMES, nominal_seconds
from scripts.agent_m1_pilot_audit import FIELDS, audit


def stamp(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def row(i=0, symbol="GOLD"):
    t = 1800000000 + i*60
    return [symbol, "M1", stamp(t), stamp(t+60), stamp(t+65),
            "100", "103", "99", "102", "12", "3", "0", "TEST-DEMO"]


def raw(rows):
    out = io.StringIO(newline="")
    w = csv.writer(out)
    w.writerow(FIELDS)
    w.writerows(rows)
    return out.getvalue().encode()


def test_profile():
    assert tuple(FRAME_SECONDS) == ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
    assert LEGACY_FRAMES == ("M15", "H1", "H4")
    assert nominal_seconds("M1") == 60
    with pytest.raises(ValueError):
        nominal_seconds("M2")
    with pytest.raises(TypeError):
        FRAME_SECONDS["M1"] = 1


def test_complete_two_assets_not_authorized():
    report = audit(raw([row(i, s) for i in range(300) for s in ("GOLD", "BTCUSD")]))
    assert report["status"] == "STRUCTURALLY_COMPLETE"
    assert report["symbols"]["GOLD"]["rows"] == 300
    assert report["training_authorized"] is False
    assert report["source_authenticity"] == "UNVERIFIED"


def test_partial_and_gap():
    report = audit(raw([row(2), row(0)]), ("GOLD",))
    assert report["status"] == "INCOMPLETE"
    assert report["symbols"]["GOLD"]["unobserved_grid_minutes_between_bars"] == 1


@pytest.mark.parametrize("index,value", [(1,"M5"), (2,"bad"), (4,stamp(1800000000)),
    (6,"NaN"), (7,"200"), (9,"-1"), (10,"1.5"), (12,"")])
def test_invalid_row(index,value):
    r = row()
    r[index] = value
    with pytest.raises(ValueError):
        audit(raw([r]), ("GOLD",))


def test_duplicate_and_mixed_server():
    with pytest.raises(ValueError):
        audit(raw([row(),row()]), ("GOLD",))
    r = row(1)
    r[-1] = "OTHER"
    with pytest.raises(ValueError):
        audit(raw([row(),r]), ("GOLD",))


def test_limit():
    with pytest.raises(ValueError):
        audit(raw([row(i) for i in range(301)]), ("GOLD",))

def test_pilot_uses_canonical_registry_and_is_operator_only():
    from pathlib import Path
    from scripts import agent_timeframe_registry as registry
    from scripts import agent_capability_contracts as contracts

    assert dict(FRAME_SECONDS) == {k: v.nominal_seconds for k, v in registry.FRAMES.items()}
    assert LEGACY_FRAMES == registry.PROFILES["LEGACY_THREE_FRAME"]
    root = Path(registry.__file__).resolve().parents[1] / "config" / "intelligence"
    caps = contracts.registry((root / "capabilities.json").read_bytes())
    allowed = contracts.permissions((root / "permissions.json").read_bytes(), caps)
    for module in ("scripts/agent_m1_pilot_audit.py", "scripts/agent_mtf_profile.py"):
        assert [k for k, v in caps.items() if module in v["modules"]] == ["capture"]
    assert caps["capture"]["mode"] == "operator_only"
    assert "capture" not in allowed

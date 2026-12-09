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


def paired_fixture(indices=(0, 2), *, start=1799999999, server="TEST-DEMO",
                   offset=7200):
    import sqlite3
    import json
    from contextlib import closing

    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("""CREATE TABLE bars (
            symbol TEXT NOT NULL, timeframe TEXT NOT NULL, open_utc TEXT NOT NULL,
            close_utc TEXT NOT NULL, received_utc TEXT NOT NULL, open REAL NOT NULL,
            high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
            tick_volume INTEGER NOT NULL, spread_points INTEGER NOT NULL,
            real_volume INTEGER NOT NULL, broker_server TEXT NOT NULL,
            PRIMARY KEY(symbol, timeframe, open_utc))""")
        cfg = dict(symbols=["BTCUSD"], server=server, account_pin="a"*64,
                   offset_seconds=offset, target=300, mode="prospective_m1_v1")
        db.executemany("INSERT INTO meta VALUES (?,?)",
                       [("config", json.dumps(cfg)), ("start", str(start))])
        rows = [row(i, "BTCUSD") for i in indices]
        db.executemany("INSERT INTO bars VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        db.commit()
        return raw(db.execute("SELECT "+",".join(FIELDS)+
                              " FROM bars ORDER BY open_utc,symbol").fetchall()), db.serialize()


def pair(csv_raw, db_raw, **kw):
    from scripts.agent_m1_pilot_audit import audit_pair

    options = dict(symbols=("BTCUSD",), expected_server="TEST-DEMO", expected_offset=7200)
    options.update(kw)
    return audit_pair(csv_raw, db_raw, **options)


def test_paired_m1_exact_export_and_gap():
    import hashlib

    csv_raw, db_raw = paired_fixture()
    result = pair(csv_raw, db_raw, expected_account_pin="a"*64)
    assert result["sqlite_csv_exact_match"]
    assert result["sqlite_rows"] == 2
    assert result["symbols"]["BTCUSD"]["unobserved_grid_minutes_between_bars"] == 1
    assert result["sqlite_sha256"] == hashlib.sha256(db_raw).hexdigest()
    assert result["independent_account_pin_matched"]
    assert result["source_authenticity"] == "UNVERIFIED"
    assert not result["training_authorized"]
    assert not result["new_order_authorized"]


def test_paired_m1_complete_without_independent_pin():
    csv_raw, db_raw = paired_fixture(range(300))
    result = pair(csv_raw, db_raw)
    assert result["status"] == "STRUCTURALLY_COMPLETE"
    assert result["sqlite_rows"] == 300
    assert not result["independent_account_pin_matched"]


def test_paired_m1_empty_is_incomplete():
    csv_raw, db_raw = paired_fixture(())
    result = pair(csv_raw, db_raw)
    assert result["sqlite_rows"] == 0 and result["status"] == "INCOMPLETE"


@pytest.mark.parametrize("mode", ["csv", "server", "offset", "pin", "start", "wal", "header"])
def test_paired_m1_rejects_inconsistent_evidence(mode):
    csv_raw, db_raw = paired_fixture(start=1800000060 if mode == "start" else 1799999999)
    kw = {}
    if mode == "csv":
        csv_raw = csv_raw.replace(b"102.0", b"101.0")
    elif mode == "server":
        kw["expected_server"] = "OTHER"
    elif mode == "offset":
        kw["expected_offset"] = 0
    elif mode == "pin":
        kw["expected_account_pin"] = "b"*64
    elif mode == "wal":
        db_raw = db_raw[:18] + bytes((2, 2)) + db_raw[20:]
    elif mode == "header":
        db_raw = b"x"+db_raw[1:]
    with pytest.raises(ValueError):
        pair(csv_raw, db_raw, **kw)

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
                   offset=7200, target=300):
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
                   offset_seconds=offset, target=target, mode="prospective_m1_v1")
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


def continuity(csv_raw, db_raw, **kw):
    from scripts.agent_m1_pilot_audit import audit_continuity

    options = dict(symbols=("BTCUSD",), expected_server="TEST-DEMO",
                   expected_offset=7200)
    options.update(kw)
    return audit_continuity(csv_raw, db_raw, **options)


def test_continuity_reports_exact_gap_boundaries_and_runs():
    csv_raw, db_raw = paired_fixture((0, 1, 4, 5, 6))
    result = continuity(csv_raw, db_raw)
    coverage = result["symbols"]["BTCUSD"]
    assert coverage["observed_bars"] == 5
    assert coverage["longest_contiguous_run_bars"] == 3
    assert [r["bars"] for r in coverage["contiguous_runs"]] == [2, 3]
    assert coverage["internal_gaps"] == [{
        "start_utc": 1800000120, "end_utc": 1800000240,
        "unobserved_grid_minutes": 2}]
    assert coverage["receipt_delay_seconds"] == {"min": 5, "max": 5, "sum": 25, "count": 5}
    assert coverage["zero_real_volume_bars"] == 5
    assert coverage["zero_tick_volume_bars"] == 0
    assert not result["dataset_accepted"] and not result["training_authorized"]
    assert result == continuity(csv_raw, db_raw)


def test_continuity_empty_capture_does_not_invent_coverage():
    csv_raw, db_raw = paired_fixture(())
    result = continuity(csv_raw, db_raw)
    coverage = result["symbols"]["BTCUSD"]
    assert coverage["contiguous_runs"] == []
    assert coverage["internal_gaps"] == []
    assert coverage["longest_contiguous_run_bars"] == 0
    assert coverage["receipt_delay_seconds"] == {"min": None, "max": None, "sum": 0, "count": 0}
    assert result["paired_audit"]["status"] == "INCOMPLETE"


def test_continuity_complete_campaign_can_still_have_gaps():
    csv_raw, db_raw = paired_fixture([*range(150), *range(152, 302)])
    result = continuity(csv_raw, db_raw)
    assert result["paired_audit"]["status"] == "STRUCTURALLY_COMPLETE"
    assert result["symbols"]["BTCUSD"]["unobserved_grid_minutes"] == 2
    assert result["symbols"]["BTCUSD"]["longest_contiguous_run_bars"] == 150
    assert not result["market_completeness_verified"]


def test_continuity_refuses_unmatched_export():
    csv_raw, db_raw = paired_fixture()
    with pytest.raises(ValueError, match="export mismatch"):
        continuity(csv_raw.replace(b"102.0", b"101.0"), db_raw)


def test_continuity_flat_and_zero_tick_are_indicators_not_rejection():
    import sqlite3
    from contextlib import closing

    _, db_raw = paired_fixture((0,))
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(db_raw)
        db.execute("UPDATE bars SET open=100, high=100, low=100, close=100, tick_volume=0")
        db.commit()
        csv_raw = raw(db.execute("SELECT "+",".join(FIELDS)+" FROM bars").fetchall())
        changed = db.serialize()
    result = continuity(csv_raw, changed)
    assert result["symbols"]["BTCUSD"]["flat_ohlc_bars"] == 1
    assert result["symbols"]["BTCUSD"]["zero_tick_volume_bars"] == 1
    assert not result["source_authentication_verified"]


def test_continuity_cli_requires_sqlite(tmp_path, monkeypatch):
    from scripts import agent_m1_pilot_audit as pilot

    path = tmp_path/"capture.csv"
    path.write_bytes(paired_fixture()[0])
    monkeypatch.setattr("sys.argv", ["audit", str(path), "--symbols", "BTCUSD", "--continuity"])
    with pytest.raises(SystemExit) as exc:
        pilot.main()
    assert exc.value.code == 2


def session_entry(pair):
    import hashlib

    csv_raw, db_raw = pair
    return {"csv": csv_raw, "sqlite": db_raw,
            "csv_sha256": hashlib.sha256(csv_raw).hexdigest(),
            "sqlite_sha256": hashlib.sha256(db_raw).hexdigest()}


def inventory_m1(entries, **kw):
    from scripts.agent_m1_pilot_audit import inventory_sessions

    options = dict(symbols=("BTCUSD",), expected_server="TEST-DEMO",
                   expected_offset=7200, expected_account_pin="a"*64,
                   as_of_utc=1800020000)
    options.update(kw)
    return inventory_sessions(entries, **options)


def test_session_inventory_deduplicates_overlaps_and_exact_pairs():
    a = session_entry(paired_fixture((0, 1, 2)))
    b = session_entry(paired_fixture((1, 2, 3), start=1800000000))
    report = inventory_m1([a, b, a])
    assert report["distinct_pairs"] == 2
    assert report["duplicate_pairs"] == 1
    assert report["counts"]["BTCUSD"] == {
        "distinct_origins": 4, "consistent_origins": 4,
        "conflicted_origins": 0, "witnesses": 6}
    assert report == inventory_m1([b, a, a])
    assert not report["independent_sessions_verified"]
    assert not report["native_mtf_compatibility_verified"]
    assert not report["training_authorized"]


def test_session_inventory_conflicts_preserve_both_witnesses():
    import sqlite3
    from contextlib import closing

    original = paired_fixture((0, 1))
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(original[1])
        db.execute("UPDATE bars SET spread_points=5 WHERE open_utc=?", (stamp(1800000000),))
        db.commit()
        changed = (raw(db.execute("SELECT "+",".join(FIELDS)+
                                  " FROM bars ORDER BY open_utc,symbol").fetchall()), db.serialize())
    report = inventory_m1([session_entry(original), session_entry(changed)])
    assert report["status"] == "CONFLICT_REVIEW_REQUIRED"
    assert report["counts"]["BTCUSD"]["conflicted_origins"] == 1
    first = report["origins"][0]
    assert first["status"] == "CONFLICT_REVIEW_REQUIRED"
    assert len(first["variants"]) == 2
    assert all(len(v["witnesses"]) == 1 for v in first["variants"])
    assert "bar" not in first
    assert not report["dataset_accepted"]


def test_session_inventory_empty_pair_is_not_coverage():
    report = inventory_m1([session_entry(paired_fixture(()))])
    assert report["origins"] == []
    assert report["counts"]["BTCUSD"]["distinct_origins"] == 0
    assert report["status"] == "INVENTORY_REVIEW_REQUIRED"


@pytest.mark.parametrize("mode", ["digest", "account", "offset", "future", "count", "empty"])
def test_session_inventory_rejects_invalid_inventory(mode):
    a = session_entry(paired_fixture((0, 1)))
    entries = [a]
    kw = {}
    if mode == "digest":
        a["csv_sha256"] = "b"*64
    elif mode == "account":
        kw["expected_account_pin"] = "b"*64
    elif mode == "offset":
        kw["expected_offset"] = 0
    elif mode == "future":
        kw["as_of_utc"] = 1800000064
    elif mode == "count":
        entries = [a]*17
    elif mode == "empty":
        entries = []
    with pytest.raises(ValueError):
        inventory_m1(entries, **kw)


def test_explicit_sixty_bar_campaign_complete_and_continuous():
    evidence = paired_fixture(range(60), target=60)
    result = continuity(*evidence, expected_target=60)
    assert result["paired_audit"]["status"] == "STRUCTURALLY_COMPLETE"
    assert result["paired_audit"]["symbols"]["BTCUSD"]["target"] == 60
    assert result["symbols"]["BTCUSD"]["longest_contiguous_run_bars"] == 60
    assert not result["training_authorized"]


def test_sixty_bar_campaign_with_gap_and_partial():
    result = continuity(*paired_fixture((0, 2), target=60), expected_target=60)
    assert result["paired_audit"]["status"] == "INCOMPLETE"
    assert result["symbols"]["BTCUSD"]["unobserved_grid_minutes"] == 1


@pytest.mark.parametrize("target", [True, 0, 59, 61, 301, "60"])
def test_explicit_campaign_target_rejects_unsupported_values(target):
    with pytest.raises(ValueError, match="unsupported explicit"):
        audit(raw([row()]), ("GOLD",), expected_target=target)


@pytest.mark.parametrize("stored,expected", [(60, 300), (300, 60)])
def test_campaign_metadata_target_not_inferred(stored, expected):
    with pytest.raises(ValueError, match="metadata policy mismatch"):
        pair(*paired_fixture(range(10), target=stored), expected_target=expected)


def test_sixty_bar_target_exceeded():
    with pytest.raises(ValueError, match="campaign target exceeded"):
        pair(*paired_fixture(range(61), target=60), expected_target=60)


def test_inventory_mixed_explicit_targets_retains_separate_pairs():
    a = session_entry(paired_fixture(range(60), target=60))
    a["expected_target"] = 60
    b = session_entry(paired_fixture((59, 60, 61), target=300))
    result = inventory_m1([a, b])
    assert result["distinct_pairs"] == 2
    assert result["counts"]["BTCUSD"]["distinct_origins"] == 62
    assert result["counts"]["BTCUSD"]["witnesses"] == 63
    assert sorted(s["audit"]["symbols"]["BTCUSD"]["target"] for s in result["sessions"]) == [60, 300]
    assert result == inventory_m1([b, a])
    assert not result["dataset_accepted"]


def test_inventory_rejects_conflicting_targets_for_same_pair():
    a = session_entry(paired_fixture(range(10), target=60))
    b = dict(a, expected_target=60)
    for entries in ([a, b], [b, a]):
        with pytest.raises(ValueError, match="conflicting expected targets"):
            inventory_m1(entries)


def test_cli_explicit_sixty_bar_paired_continuity(tmp_path, monkeypatch, capsys):
    import json
    from scripts import agent_m1_pilot_audit as pilot

    csv_raw, db_raw = paired_fixture(range(60), target=60)
    csv_path, db_path = tmp_path/"pilot.csv", tmp_path/"pilot.sqlite"
    csv_path.write_bytes(csv_raw)
    db_path.write_bytes(db_raw)
    monkeypatch.setattr("sys.argv", ["audit", str(csv_path), "--symbols", "BTCUSD",
                                    "--sqlite", str(db_path), "--expected-server", "TEST-DEMO",
                                    "--expected-offset", "7200", "--expected-target", "60",
                                    "--continuity"])
    assert pilot.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["paired_audit"]["sqlite_rows"] == 60
    assert db_path.read_bytes() == db_raw and csv_path.read_bytes() == csv_raw

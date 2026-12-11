import csv
import hashlib
import io
import json
import sqlite3

import pytest

from scripts import agent_dual_pilot_audit as a


def fixture(defect=None):
    t = "2026-12-10T12:00:00+00:00"
    start = "2026-12-10T11:59:00+00:00"
    receipt = "2026-12-10T12:00:10+00:00"
    meta = {"mode": "independent_prospective_mtf_pilot", "server": "DEMO",
            "account_binding": "a"*64, "offset_seconds": 7200,
            "symbols": list(a.SYMBOLS), "frames": list(a.FRAMES),
            "first_planned_close_utc": t, "last_planned_close_utc": t,
            "training_authorized": False, "orders_authorized": False}
    bars = [("BTCUSD","M1",start,t,receipt,10.,12.,9.,11.,4,1,0)]
    obs = [(t,s,f,"RECORDED" if (s,f)==("BTCUSD","M1")
            else "NO_NEW_VERIFIED_BAR") for s in a.SYMBOLS for f in a.FRAMES]
    if defect == "duplicate":
        obs.append(obs[0])
    elif defect == "receipt":
        bars[0] = bars[0][:4]+(t.replace("12:00:00","12:00:46"),)+bars[0][5:]
    elif defect == "ohlc":
        bars[0] = bars[0][:6]+(8.,)+bars[0][7:]
    elif defect in ("zero_price", "negative_price"):
        price = 0.0 if defect == "zero_price" else -1.0
        bars[0] = bars[0][:5] + (price,)*4 + bars[0][9:]
    elif defect == "authority":
        meta["training_authorized"] = True
    elif defect == "orphan":
        obs = obs[1:]
    elif defect == "missing":
        obs.pop()
    elif defect == "status":
        obs[-1] = obs[-1][:-1]+("UNKNOWN",)
    raw = {"metadata.json": json.dumps(meta).encode()}
    conn = sqlite3.connect(":memory:")
    try:
        for table, columns, values, types in (
            ("bars",a.BAR_COLUMNS,bars,["TEXT"]*5+["REAL"]*4+["INTEGER"]*3),
            ("observations",a.OBS_COLUMNS,obs,["TEXT"]*4)):
            conn.execute("CREATE TABLE "+table+" ("+",".join(
                n+" "+typ for n,typ in zip(columns,types))+")")
            conn.executemany("INSERT INTO "+table+" VALUES ("+
                             ",".join("?" for _ in columns)+")",values)
            buf = io.StringIO(newline="")
            w = csv.writer(buf)
            w.writerow(columns)
            w.writerows(conn.execute("SELECT * FROM "+table))
            raw[table+".csv"] = buf.getvalue().encode()
        conn.commit()
        raw["market-data.sqlite"] = conn.serialize()
    finally:
        conn.close()
    if defect == "csv":
        raw["bars.csv"] += b"extra\n"
    return raw, {k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}


def test_offline_dual_pilot_roundtrip():
    raw,pins = fixture()
    result = a.audit(raw,pins)
    assert result["bars"] == 1
    assert result["cross_frame_ohlc"]["status"] == "NO_COMPARABLE_BARS"
    assert result["cross_frame_ohlc"]["totals"]["matched"] == 0
    assert result["observations"] == 12
    assert result["missing_observations"] == 0
    assert result["series"]["GOLD"]["M1"]["missing_nominal_grid_closes"] == 1
    assert result["series"]["BTCUSD"]["M1"]["recorded"] == 1
    assert result["mean_recorded_receipt_delay_seconds"] == 10
    assert not result["native_campaign_accepted"]
    assert not result["new_order_authorized"]
    assert result == a.audit(raw,pins)


@pytest.mark.parametrize("defect",["duplicate","receipt","ohlc","authority","orphan","status","csv",
                                   "zero_price","negative_price"])
def test_reject_rehashed_invalid_evidence(defect):
    with pytest.raises(ValueError):
        a.audit(*fixture(defect))


def test_missing_observation_explicit():
    result = a.audit(*fixture("missing"))
    assert result["missing_observations"] == 1
    assert result["series"]["GOLD"]["H4"]["missing_observation_slots"] == 1
    assert not result["broker_calendar_verified"]


def test_retained_pin_required():
    raw,pins = fixture()
    raw["metadata.json"] += b" "
    with pytest.raises(ValueError,match="digest"):
        a.audit(raw,pins)


def test_cli_read_only(tmp_path,capsys):
    raw,pins = fixture()
    for k,v in raw.items():
        (tmp_path/k).write_bytes(v)
    args = ["--bundle",str(tmp_path)]
    for k in a.FILES:
        args.extend(["--"+k.split(".")[0]+"-sha256",pins[k]])
    a.main(args)
    assert json.loads(capsys.readouterr().out)["bars"] == 1
    assert all((tmp_path/k).read_bytes()==v for k,v in raw.items())


def frame_rows(symbol="BTCUSD", *, mismatch=False, missing=None):
    from datetime import datetime, timedelta, timezone

    start = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    result = []
    for index in range(5):
        if index == missing:
            continue
        opened = start + timedelta(minutes=index)
        closed = opened + timedelta(minutes=1)
        price = 10. + index
        result.append((symbol, "M1", opened.isoformat(), closed.isoformat(),
                       (closed+timedelta(seconds=10)).isoformat(),
                       price, price+2, price-1, price+1, 4, 1, 0))
    closed = start + timedelta(minutes=5)
    result.append((symbol, "M5", start.isoformat(), closed.isoformat(),
                   (closed+timedelta(seconds=10)).isoformat(),
                   10., 17. if mismatch else 16., 9., 15., 20, 1, 0))
    return result, start.timestamp()+60


def test_cross_frame_exact_match_order_independent():
    rows, first = frame_rows()
    result = a.cross_frame_review(list(reversed(rows)), first)
    assert result["totals"]["matched"] == 1
    assert result["totals"]["mismatched"] == 0
    assert result["series"]["BTCUSD"]["M5"]["matched"] == 1
    assert result["series"]["GOLD"]["M5"]["matched"] == 0
    assert result == a.cross_frame_review(rows, first)
    assert not result["source_authenticated"]


def test_cross_frame_mismatch_not_silently_accepted():
    rows, first = frame_rows(mismatch=True)
    result = a.cross_frame_review(rows, first)
    assert result["status"] == "DISCREPANCIES_REQUIRE_REVIEW"
    assert result["totals"]["mismatched"] == 1
    assert result["totals"]["matched"] == 0


@pytest.mark.parametrize("missing,shift,pre,inside", [(0,60,1,0),(2,0,0,1)])
def test_cross_frame_missing_minutes_not_reconstructed(missing, shift, pre, inside):
    rows, first = frame_rows(missing=missing)
    result = a.cross_frame_review(rows, first+shift)
    assert result["status"] == "NO_COMPARABLE_BARS"
    assert result["totals"]["incomplete_m1"] == 1
    assert result["totals"]["missing_pre_window_minutes"] == pre
    assert result["totals"]["missing_in_window_minutes"] == inside


def test_cross_frame_never_borrows_other_symbol():
    rows, first = frame_rows()
    rows = [("GOLD",)+row[1:] if row[1]=="M1" else row for row in rows]
    result = a.cross_frame_review(rows, first)
    assert result["totals"]["incomplete_m1"] == 1
    assert result["totals"]["missing_in_window_minutes"] == 5
    assert result["totals"]["matched"] == 0

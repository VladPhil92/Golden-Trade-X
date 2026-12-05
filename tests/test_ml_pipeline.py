"""Compatibility and regression tests for the Golden Trade X ML pipeline."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from scripts import ml_pipeline as ml


def _synthetic_trades(n: int = 80) -> list[ml.Trade]:
    regimes = ["TRENDING_BULL", "TRENDING_BEAR", "RANGING", "ACCUMULATION"]
    start = date(2026, 1, 1)
    trades: list[ml.Trade] = []
    for i in range(n):
        d = start + timedelta(days=i)
        is_win = i % 2 == 0
        open_price = 2000.0 + i
        trades.append(
            ml.Trade(
                close_date=d.isoformat(),
                close_time="20:45:00",
                symbol="XAUUSD",
                side="BUY" if i % 3 else "SELL",
                lots=0.10,
                open_price=open_price,
                sl=open_price - 10.0,
                tp=open_price + 15.0,
                close_price=open_price + (8.0 if is_win else -6.0),
                pnl=12.0 if is_win else -9.0,
                commission=-0.5,
                r_multiple=1.2 if is_win else -0.9,
                comment=f"GTX|Conf={45 + (i % 36)}|Reg={regimes[i % len(regimes)]}",
                open_date=d.isoformat(),
                open_time=f"{8 + (i % 10):02d}:15:00",
            )
        )
    return trades


def test_build_features_is_deterministic_and_has_expected_shape() -> None:
    trades = _synthetic_trades(12)
    x1, y1 = ml.build_features(trades)
    x2, y2 = ml.build_features(trades)

    assert x1 == x2
    assert y1 == y2
    assert len(x1) == 12
    assert len(x1[0]) == len(ml.FEATURE_NAMES) == 15
    assert set(y1) == {0, 1}


def test_time_features_use_open_timestamp_not_close_timestamp() -> None:
    trade = _synthetic_trades(1)[0]
    trade.open_time = "08:15:00"
    trade.close_time = "19:45:00"

    features, _ = ml.build_features([trade])

    assert trade.hour == 8
    assert features[0][6] != 0.0  # hour_sin for 08:00


def test_xgboost_training_predict_and_model_roundtrip(tmp_path, monkeypatch) -> None:
    """Detect breaking API changes in XGBoost/scikit-learn before merge."""
    monkeypatch.chdir(tmp_path)
    trades = _synthetic_trades(80)

    result = ml.train_and_evaluate(trades, test_ratio=0.25, threshold=0.50, verbose=False)

    assert result is not None
    assert 0.0 <= result["accuracy"] <= 1.0
    assert 0.0 <= result["precision"] <= 1.0
    assert 0.0 <= result["recall"] <= 1.0
    assert 0.0 <= result["brier_score"] <= 1.0
    assert result["train_count"] == 60
    assert result["test_count"] == 20
    assert result["purged_count"] == 0
    assert set(result["feature_importance"]) == set(ml.FEATURE_NAMES)

    model_path = tmp_path / "ml_model.json"
    assert model_path.is_file()

    model = ml.xgb.XGBClassifier()
    model.load_model(model_path)
    features, _ = ml.build_features(trades)
    probabilities = model.predict_proba(features[-10:])

    assert probabilities.shape == (10, 2)
    assert ((probabilities >= 0.0) & (probabilities <= 1.0)).all()


def test_missing_or_invalid_entry_timestamp_rejected() -> None:
    trade = _synthetic_trades(1)[0]
    trade.open_date = ""
    with pytest.raises(ValueError):
        ml.build_features([trade])
    trade.open_date = trade.close_date
    trade.open_time = "23:00:00"
    with pytest.raises(ValueError, match="closes before"):
        ml.build_features([trade])


def test_streak_resets_on_direction_change() -> None:
    trades = _synthetic_trades(6)
    for i, trade in enumerate(trades):
        trade.pnl = -10.0 if i < 3 else 10.0
    features, _ = ml.build_features(trades)
    assert [row[13] for row in features] == [0, -1, -2, -3, 1, 2]


def test_unresolved_and_equal_second_outcomes_excluded() -> None:
    trades = _synthetic_trades(3)
    first, second, third = trades
    first.close_date = third.open_date
    first.close_time = third.open_time
    second.r_multiple = -0.73
    # The first position is still open at both subsequent entries.
    features, _ = ml.build_features(trades)
    assert features[1][12:15] == [0.0, 0.0, 0.5]
    assert features[2][12:15] == [-0.73, -1.0, 0.0]
    reversed_features, _ = ml.build_features(list(reversed(trades)))
    assert reversed_features == list(reversed(features))


def test_temporal_split_purges_unresolved_train_labels() -> None:
    trades = _synthetic_trades(8)
    trades[0].close_date = trades[6].open_date
    trades[0].close_time = trades[6].open_time
    train, test = ml.temporal_split(trades, 0.25)
    assert train == [1, 2, 3, 4, 5]
    assert test == [6, 7]
    assert all(trades[i].closed_at < trades[test[0]].opened_at for i in train)


def test_temporal_split_keeps_equal_entry_times_together() -> None:
    trades = _synthetic_trades(8)
    trades[5].open_date = trades[6].open_date
    trades[5].open_time = trades[6].open_time
    trades[5].close_date = trades[6].close_date
    train, test = ml.temporal_split(trades, 0.25)
    assert train == [0, 1, 2, 3, 4]
    assert test == [5, 6, 7]

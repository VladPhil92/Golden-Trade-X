"""Offline market matrix regression; no market data or broker access."""
import pytest

from dashboard.market_preview import Instrument, MarketPreview, present_market_preview
from dashboard.presentation import Evidence, Language
from scripts.agent_timeframe_registry import FRAMES, PROFILES


@pytest.mark.parametrize("instrument", list(Instrument))
@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("evidence", list(Evidence))
@pytest.mark.parametrize("frame", PROFILES["SEVEN_FRAME_RESEARCH"])
def test_preview_contract(instrument, language, evidence, frame):
    state = MarketPreview(instrument, language, evidence, frame)
    report = present_market_preview(state)
    assert report["instrument"] == instrument.value
    assert report["language"] == language.value
    assert report["selected_frame"] == frame
    assert report["data_status"] == evidence.value
    assert [row["timeframe"] for row in report["frames"]] == list(FRAMES)
    assert sum(row["selected"] for row in report["frames"]) == 1
    assert next(row for row in report["frames"] if row["selected"])["timeframe"] == frame
    assert report["connection"] == "UNKNOWN"
    assert report["account"] is report["decision"] is report["alignment_score"] is None
    for key in ("historical_coverage_verified", "live_market_verified",
                "new_order_authorized", "training_authorized"):
        assert report[key] is False
    for row in report["frames"]:
        assert row["boundary_kind"] == FRAMES[row["timeframe"]].boundary_kind
        assert row["nominal_seconds"] == FRAMES[row["timeframe"]].nominal_seconds
        assert row["data_status"] == evidence.value
        assert all(row[key] is None for key in ("close", "volatility", "source_ref",
                                                  "last_closed_at_utc", "received_at_utc"))
        if evidence is Evidence.FIXTURE:
            assert row["illustrative_direction"] in ("UP", "DOWN", "FLAT")
        else:
            assert row["illustrative_direction"] == "UNKNOWN"
            assert row["direction_label"] == ("N/D" if language is Language.ES else "N/A")
    assert report["scope"] == ("SYNTHETIC_MARKET_PREVIEW" if evidence is Evidence.FIXTURE
                               else "OFFLINE_MARKET_PREVIEW")


def test_instrument_change_invalidates_fixture_and_selection():
    gold = MarketPreview().with_evidence(Evidence.FIXTURE).select("D1")
    btc = gold.with_instrument(Instrument.BITCOIN)
    assert btc.evidence is Evidence.EMPTY
    assert btc.selected_frame == "M15"
    assert all(r["illustrative_direction"] == "UNKNOWN"
               for r in present_market_preview(btc)["frames"])
    assert gold.evidence is Evidence.FIXTURE and gold.selected_frame == "D1"
    assert btc.with_instrument(Instrument.BITCOIN) is btc


def test_error_clears_fixture_across_selections():
    state = MarketPreview().with_evidence(Evidence.FIXTURE).with_evidence(Evidence.ERROR)
    state = state.select("H4").with_language(Language.EN)
    assert all(r["direction_label"] == "N/A" for r in present_market_preview(state)["frames"])


def test_daily_session_is_not_fixed_intraday():
    daily = present_market_preview(MarketPreview())["frames"][-1]
    assert daily["timeframe"] == "D1"
    assert daily["boundary_kind"] == "EXPLICIT_BROKER_SESSION"


def test_fixture_patterns_distinct_and_projection_isolation():
    gold = MarketPreview().with_evidence(Evidence.FIXTURE)
    btc = gold.with_instrument(Instrument.BITCOIN).with_evidence(Evidence.FIXTURE)
    a = present_market_preview(gold)
    b = present_market_preview(btc)
    assert [r["illustrative_direction"] for r in a["frames"]] != [
        r["illustrative_direction"] for r in b["frames"]]
    a["frames"][0]["close"] = 10
    a["new_order_authorized"] = True
    assert present_market_preview(gold)["frames"][0]["close"] is None
    assert present_market_preview(gold)["new_order_authorized"] is False


@pytest.mark.parametrize("value", ["M2", "m1", "", None, True])
def test_invalid_frame(value):
    with pytest.raises(ValueError):
        MarketPreview().select(value)


def test_untyped_inputs():
    with pytest.raises(ValueError):
        MarketPreview(instrument="GOLD")
    with pytest.raises(ValueError):
        MarketPreview().with_evidence("SYNTHETIC")
    with pytest.raises(ValueError):
        MarketPreview().with_language("en")
    with pytest.raises(ValueError):
        MarketPreview().with_instrument("BTCUSD")
    with pytest.raises(TypeError):
        present_market_preview({})

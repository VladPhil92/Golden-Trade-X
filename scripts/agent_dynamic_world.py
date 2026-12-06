"""Causal multidimensional market state; descriptive only, no trading decisions."""
from __future__ import annotations

import math
from statistics import mean, pstdev

from scripts import agent_evidence_gateway as gateway
from scripts.agent_memory import canonical
from scripts.agent_perception import TIMEFRAMES, build_world, describe, parse_series

MODEL = "GTX_DYNAMIC_WORLD_V1"


def direction(value):
    return "UP" if value > 0 else "DOWN" if value < 0 else "FLAT"


def contiguous_tail(bars):
    count = 1
    for left, right in zip(reversed(bars[:-1]), reversed(bars[1:])):
        if left.end != right.start:
            break
        count += 1
    return count


def frame_features(bars, baseline, now):
    """Calculate fixed-window features; never bridge missing candle intervals."""
    tail = contiguous_tail(bars)
    closes = [b.close for b in bars[-tail:]]
    returns = [math.log(b / a) for a, b in zip(closes, closes[1:])]
    flags = []
    momentum = {}
    for n in (5, 10, 20):
        momentum[str(n)] = sum(returns[-n:]) * 10000 if len(returns) >= n else None
        if momentum[str(n)] is None:
            flags.append(f"INSUFFICIENT_CONTIGUOUS_{n}_RETURNS")
    acceleration = (mean(returns[-5:]) - mean(returns[-10:-5])) * 10000 if len(returns) >= 10 else None
    efficiency = None
    if len(returns) >= 20:
        path = sum(abs(r) for r in returns[-20:])
        efficiency = min(1.0, abs(sum(returns[-20:])) / path) if path else None
        if not path:
            flags.append("ZERO_RETURN_PATH")
    recent_vol = pstdev(returns[-10:]) * 10000 if len(returns) >= 10 else None
    prior_vol = pstdev(returns[-20:-10]) * 10000 if len(returns) >= 20 else None
    vol_ratio = recent_vol / prior_vol if prior_vol is not None and prior_vol > 0 else None
    if prior_vol == 0:
        flags.append("ZERO_PRIOR_RETURN_VOLATILITY")
    streak = 0
    if returns and returns[-1] != 0:
        sign = 1 if returns[-1] > 0 else -1
        for ret in reversed(returns):
            if ret * sign <= 0:
                break
            streak += sign
    prior_regime = None
    current_regime = None
    if tail >= 31:
        current_regime = describe(bars[-31:])["regime"]
    if tail >= 32:
        try:
            prior_regime = describe(bars[-32:-1])["regime"]
        except ValueError:
            flags.append("PRIOR_REGIME_UNAVAILABLE")
    else:
        flags.append("INSUFFICIENT_CONTIGUOUS_REGIME_HISTORY")
    structure = None
    if tail >= 21:
        high = max(b.high for b in bars[-21:-1])
        low = min(b.low for b in bars[-21:-1])
        close = bars[-1].close
        structure = {"prior_high": high, "prior_low": low,
                     "distance_to_high_bps": (high / close - 1) * 10000,
                     "distance_from_low_bps": (close / low - 1) * 10000,
                     "closed_breakout": "UP" if close > high else "DOWN" if close < low else "NONE"}
    else:
        flags.append("INSUFFICIENT_CONTIGUOUS_STRUCTURE_HISTORY")
    gaps = [b.start - a.end for a, b in zip(bars, bars[1:]) if b.start > a.end]
    if gaps:
        flags.append("OBSERVED_HISTORY_GAPS")
    return {"last_closed_at": bars[-1].end, "latest_close": bars[-1].close,
            "legacy_regime": baseline["regime"], "contiguous_regime": current_regime,
            "prior_contiguous_regime": prior_regime,
            "regime_changed": current_regime != prior_regime
            if current_regime is not None and prior_regime is not None else None,
            "momentum_log_bps": momentum, "acceleration_bps_per_bar": acceleration,
            "directional_efficiency20": efficiency, "signed_close_streak": streak if returns else None,
            "recent_std10_bps": recent_vol, "previous_std10_bps": prior_vol,
            "volatility_ratio_10_10": vol_ratio, "structure": structure,
            "quality": {"bar_count": len(bars), "contiguous_tail_bars": tail,
                        "observed_gap_count": len(gaps), "observed_gap_seconds": sum(gaps),
                        "latest_close_age_seconds": now - bars[-1].end,
                        "latest_receipt_age_seconds": now - bars[-1].received_at,
                        "flags": sorted(flags), "session_gaps_attested": False}}


def aligned_momentum(frames):
    directions = {tf: direction(row["momentum_log_bps"]["10"])
                  if row["momentum_log_bps"]["10"] is not None else None for tf, row in frames.items()}
    values = list(directions.values())
    if None in values:
        state = "INCOMPLETE"
    elif all(v == "UP" for v in values):
        state = "ALIGNED_UP"
    elif all(v == "DOWN" for v in values):
        state = "ALIGNED_DOWN"
    elif "UP" in values and "DOWN" in values:
        state = "DIVERGENT"
    else:
        state = "MIXED_OR_FLAT"
    return {"directions_10_bar": directions, "status": state}


def adjacent_returns(bars):
    return {(a.end, b.end): math.log(b.close / a.close)
            for a, b in zip(bars, bars[1:]) if a.end == b.start}


def paired_correlation(left, right):
    a, b = adjacent_returns(left), adjacent_returns(right)
    keys = sorted(a.keys() & b.keys())[-30:]
    value = None
    if len(keys) >= 20:
        x, y = [a[k] for k in keys], [b[k] for k in keys]
        mx, my = mean(x), mean(y)
        dx, dy = [v-mx for v in x], [v-my for v in y]
        denom = math.sqrt(sum(v*v for v in dx) * sum(v*v for v in dy))
        if denom:
            value = max(-1.0, min(1.0, sum(u*v for u, v in zip(dx, dy)) / denom))
    return {"paired_adjacent_returns": len(keys), "pearson": value,
            "status": "DESCRIPTIVE" if value is not None else "INSUFFICIENT_OR_CONSTANT"}


def from_verified_bundle(evidence, bundle):
    """Internal adapter: caller must obtain both values from the gateway."""
    if (evidence["status"] != "PINNED_MARKET_EVIDENCE_AVAILABLE"
            or evidence["bundle_sha256"] != gateway.digest(canonical(bundle).encode())):
        raise ValueError("dynamic world evidence binding mismatch")
    gateway.require_no_authority(evidence)
    now = evidence["decision_at_utc"]
    original = build_world(bundle, now)
    if original != evidence["world_model"] or original["rejected"]:
        raise ValueError("dynamic world reproduction mismatch")
    base = {s["symbol"]: s["frames"] for s in original["symbols"]}
    parsed = {}
    for series in bundle["series"]:
        symbol, tf, _, bars = parse_series(series, now, bundle["schema"] == 2)
        parsed[symbol, tf] = bars
    symbols = []
    for symbol in sorted(base):
        frames = {tf: frame_features(parsed[symbol, tf], base[symbol][tf], now) for tf in TIMEFRAMES}
        symbols.append({"symbol": symbol, "frames": frames, "alignment": aligned_momentum(frames)})
    pairs = []
    names = sorted(base)
    for i, left in enumerate(names):
        for right in names[i+1:]:
            for tf in TIMEFRAMES:
                pairs.append({"left": left, "right": right, "timeframe": tf,
                              **paired_correlation(parsed[left, tf], parsed[right, tf])})
    quality_flags = sorted({flag for s in symbols for f in s["frames"].values()
                            for flag in f["quality"]["flags"]})
    return {"schema": 1, "model": MODEL, "status": "DESCRIPTIVE_ONLY",
            "evidence_sha256": evidence["evidence_sha256"], "bundle_sha256": evidence["bundle_sha256"],
            "checkpoint": evidence["checkpoint"], "decision_at_utc": now,
            "symbols": symbols, "correlations": pairs,
            "context_event_count": len(original["context"]), "quality_flags": quality_flags,
            "source_authentication_verified": False, "calibration_verified": False,
            "microstructure_available": False, "liquidity_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "profitability_verified": False, "probabilities": None,
            "limitations": ["Only closed archived bars; no bid/ask, order book or actual liquidity evidence.",
                            "Regime transitions compare consecutive contiguous windows, not predictive states.",
                            "Momentum alignment and correlation are descriptive, not calibrated signals."]}

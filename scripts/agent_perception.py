"""Causal offline perception and descriptive market-state model.

No network access, broker permissions, calibrated probabilities, or trade signals.
All timestamps are normalized UTC Unix seconds, supplied by a source adapter.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, pstdev

try:
    from scripts.agent_memory import canonical, strict_json, MAX_PAYLOAD_BYTES
except ModuleNotFoundError:
    from agent_memory import canonical, strict_json, MAX_PAYLOAD_BYTES

TIMEFRAMES = {"M15": 900, "H1": 3600, "H4": 14400}
MAX_SERIES = 12
MAX_BARS = 128
MAX_CONTEXT = 128
MIN_BARS = 31
MODEL_VERSION = "DESCRIPTIVE_WORLD_V1"
EVENT_TYPES = {"MACRO_RELEASE", "SCHEDULED_EVENT", "NEWS_EVENT"}
MAX_CONTEXT_AGE = 7 * 86400


def obj(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError("unexpected perception fields")
    return value


def text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError("invalid text field")
    return value


def timestamp(value):
    if type(value) is not int or not 0 < value < 253402300800:
        raise ValueError("invalid UTC timestamp")
    return value


def num(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("invalid finite numeric field")
    # Bound extreme values to avoid overflow in derived statistics.
    if abs(value) > 1e15:
        raise ValueError("numeric field exceeds supported range")
    return float(value)


def items(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError("invalid or oversized perception array")
    return value


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Bar:
    start: int
    end: int
    received_at: int
    open: float
    high: float
    low: float
    close: float
    tick_volume: int


def parse_bar(raw, seconds, now, phase=0):
    obj(raw, Bar.__dataclass_fields__)
    start, end, received = (timestamp(raw[k]) for k in ("start", "end", "received_at"))
    if start % seconds != phase or end != start + seconds or not end <= received <= now:
        raise ValueError("bar not closed/available at decision time")
    o, h, low, c = (num(raw[k]) for k in ("open", "high", "low", "close"))
    volume = raw["tick_volume"]
    if low < 1e-12 or not low <= min(o, c) <= max(o, c) <= h:
        raise ValueError("invalid OHLC geometry")
    if type(volume) is not int or not 0 <= volume <= 10**15:
        raise ValueError("invalid tick volume")
    return Bar(start, end, received, o, h, low, c, volume)


def parse_series(raw, now, allow_observed_gaps=False):
    obj(raw, ("symbol", "timeframe", "source", "bars"))
    symbol, tf, source = (text(raw[k]) for k in ("symbol", "timeframe", "source"))
    if tf not in TIMEFRAMES:
        raise ValueError("unsupported timeframe")
    seconds = TIMEFRAMES[tf]
    rows = items(raw["bars"], MAX_BARS)
    # A broker H4 candle can start at 02:00 UTC rather than 00:00 UTC.
    phase = 0
    if allow_observed_gaps and rows:
        first = obj(rows[0], Bar.__dataclass_fields__)
        phase = timestamp(first["start"]) % seconds
        if phase % 900:
            raise ValueError("unsupported candle grid phase")
    bars = [parse_bar(x, seconds, now, phase) for x in rows]
    if len(bars) < MIN_BARS:
        raise ValueError("insufficient closed bars")
    gaps = [b.start - a.end for a, b in zip(bars, bars[1:])]
    if any(g < 0 or g > 7*86400 for g in gaps) or (not allow_observed_gaps and any(gaps)):
        raise ValueError("noncontiguous or unordered history")
    if now - bars[-1].end >= seconds:
        raise ValueError("latest closed bar stale")
    return symbol, tf, source, bars


def describe(bars):
    """Descriptive features using only bars already available; prior range excludes latest."""
    closes = [b.close for b in bars]
    returns = [math.log(b.close / a.close) for a, b in zip(bars, bars[1:])]
    tr = [max(b.high - b.low, abs(b.high - a.close), abs(b.low - a.close))
          for a, b in zip(bars, bars[1:])]
    atr = mean(tr[-14:])
    if atr <= 0:
        raise ValueError("zero ATR; insufficient variability")
    prior_atr = mean(tr[-30:-1])
    if prior_atr <= 0:
        raise ValueError("zero prior ATR")
    fast, slow = mean(closes[-10:]), mean(closes[-30:])
    trend = (fast - slow) / atr
    volatility_ratio = tr[-1] / prior_atr
    range_high = max(b.high for b in bars[-21:-1])
    range_low = min(b.low for b in bars[-21:-1])
    vol_base = mean(b.tick_volume for b in bars[-21:-1])
    if volatility_ratio >= 3:
        regime = "VOLATILITY_SPIKE"
    elif trend >= 0.5:
        regime = "TREND_UP"
    elif trend <= -0.5:
        regime = "TREND_DOWN"
    else:
        regime = "RANGE_OR_TRANSITION"
    return {"regime": regime, "last_closed_at": bars[-1].end,
            "latest_close": closes[-1], "sma10": fast, "sma30": slow,
            "atr14_arithmetic": atr, "atr_bps": atr / closes[-1] * 10000,
            "trend_atr": trend, "realized_log_return_std20": pstdev(returns[-20:]),
            "true_range_ratio": volatility_ratio,
            "prior_range_high": range_high, "prior_range_low": range_low,
            "relative_tick_volume": bars[-1].tick_volume / vol_base if vol_base else None,
            "breakout": "UP" if closes[-1] > range_high else "DOWN" if closes[-1] < range_low else "NONE",
            "probability": None, "classification_calibrated": False}


def correlation(left, right):
    # Require identical start AND end timestamps for both return endpoints.
    def keyed(bars):
        return {(a.end, b.end): math.log(b.close / a.close)
                for a, b in zip(bars, bars[1:])}
    a, b = keyed(left), keyed(right)
    keys = sorted(set(a) & set(b))[-30:]
    if len(keys) < 20:
        return {"paired_returns": len(keys), "pearson": None}
    x, y = [a[k] for k in keys], [b[k] for k in keys]
    mx, my = mean(x), mean(y)
    dx, dy = [v-mx for v in x], [v-my for v in y]
    denom = math.sqrt(sum(v*v for v in dx) * sum(v*v for v in dy))
    value = max(-1.0, min(1.0, sum(u*v for u, v in zip(dx, dy))/denom)) if denom else None
    return {"paired_returns": len(keys), "pearson": value}


def parse_context(raw, now):
    obj(raw, ("event_id", "kind", "source", "symbol", "published_at",
              "received_at", "event_at", "expires_at", "value", "unit"))
    for k in ("event_id", "kind", "source", "symbol", "unit"):
        text(raw[k])
    if raw["kind"] not in EVENT_TYPES:
        raise ValueError("unsupported context kind")
    published, received, event, expires = (timestamp(raw[k]) for k in (
        "published_at", "received_at", "event_at", "expires_at"))
    if not published <= received <= now < expires or now-published > MAX_CONTEXT_AGE:
        raise ValueError("future or expired context")
    if raw["kind"] != "SCHEDULED_EVENT" and event > published:
        raise ValueError("future release/news occurrence")
    if raw["kind"] == "SCHEDULED_EVENT":
        if event < now or raw["value"] is not None:
            raise ValueError("scheduled event must not contain unreleased value")
    elif raw["kind"] == "MACRO_RELEASE":
        num(raw["value"])
    elif raw["value"] is not None:
        raise ValueError("news event has no inferred numeric sentiment")
    return dict(raw)


def hypotheses(frames):
    """Alternatives, not probabilities, recommendations or execution intents."""
    m15 = frames.get("M15")
    if m15 is None:
        return []
    higher = [frames[k]["regime"] for k in ("H1", "H4") if k in frames]
    regime = m15["regime"]
    result = [
        {"hypothesis": "CONTINUATION_UP", "support": regime == "TREND_UP",
         "higher_context": higher, "invalidation": "closed price below prior range low"},
        {"hypothesis": "CONTINUATION_DOWN", "support": regime == "TREND_DOWN",
         "higher_context": higher, "invalidation": "closed price above prior range high"},
        {"hypothesis": "CONSOLIDATION_OR_REVERSAL", "support": regime == "RANGE_OR_TRANSITION",
         "higher_context": higher, "invalidation": "confirmed break of prior range"},
        {"hypothesis": "VOLATILITY_EXPANSION", "support": regime == "VOLATILITY_SPIKE",
         "higher_context": higher, "invalidation": "true range ratio normalizes"},
    ]
    for entry in result:
        entry["probability"] = None
        entry["status"] = "UNVALIDATED_HYPOTHESIS"
    return result


def build_world(bundle, now):
    timestamp(now)
    obj(bundle, ("schema", "clock_id", "series", "context"))
    if type(bundle["schema"]) is not int or bundle["schema"] not in (1, 2) or bundle["clock_id"] != "UTC_UNIX_SECONDS":
        raise ValueError("unsupported perception schema or clock")
    parsed, rejected, seen = {}, [], set()
    for index, raw in enumerate(items(bundle["series"], MAX_SERIES)):
        try:
            # Reject duplicates even if one copy has invalid bars.
            key = (text(raw["symbol"]), text(raw["timeframe"]))
        except (TypeError, KeyError, ValueError):
            rejected.append({"kind": "series", "index": index, "reason": "invalid identity"})
            continue
        if key in seen:
            raise ValueError("duplicate series identity")
        seen.add(key)
        try:
            symbol, tf, source, bars = parse_series(raw, now, bundle["schema"] == 2)
            features = describe(bars)
            if bundle["schema"] == 2:
                gaps = [b.start-a.end for a, b in zip(bars, bars[1:]) if b.start > a.end]
                features.update(observed_gap_count=len(gaps), observed_gap_seconds=sum(gaps),
                                session_gaps_verified=False,
                                candle_grid_phase_seconds=bars[0].start % TIMEFRAMES[tf])
            parsed[symbol, tf] = (source, bars, features)
        except (TypeError, ValueError, OverflowError) as exc:
            rejected.append({"kind": "series", "index": index, "reason": str(exc)})
    context, seen_context = [], set()
    for index, raw in enumerate(items(bundle["context"], MAX_CONTEXT)):
        if isinstance(raw, dict) and isinstance(raw.get("event_id"), str):
            if raw["event_id"] in seen_context:
                raise ValueError("duplicate context event identity")
            seen_context.add(raw["event_id"])
        try:
            context.append(parse_context(raw, now))
        except (TypeError, ValueError, OverflowError) as exc:
            rejected.append({"kind": "context", "index": index, "reason": str(exc)})
    symbols = []
    for symbol in sorted({key[0] for key in parsed}):
        frames = {tf: dict(parsed[symbol, tf][2], source=parsed[symbol, tf][0])
                  for tf in TIMEFRAMES if (symbol, tf) in parsed}
        symbols.append({"symbol": symbol, "frames": frames,
                        "missing_timeframes": [tf for tf in TIMEFRAMES if tf not in frames],
                        "hypotheses": hypotheses(frames)})
    correlations = []
    keys = sorted(parsed)
    for i, (sym, tf) in enumerate(keys):
        for other, other_tf in keys[i+1:]:
            if tf == other_tf and sym != other:
                correlations.append({"left": sym, "right": other, "timeframe": tf,
                                     **correlation(parsed[sym, tf][1], parsed[other, tf][1])})
    return {"schema": 1, "model": MODEL_VERSION if bundle["schema"] == 1 else "DESCRIPTIVE_WORLD_GAP_AWARE_V2", "as_of": now,
            "input_sha256": fingerprint(bundle), "symbols": symbols,
            "context": sorted(context, key=lambda x: (x["event_at"], x["event_id"])),
            "correlations": correlations, "rejected": rejected,
            "status": "DESCRIPTIVE_ONLY" if symbols else "INSUFFICIENT_MARKET_DATA",
            "source_authentication_verified": False, "calibration_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--as-of", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with args.input.open("rb") as f:
        raw = f.read(MAX_PAYLOAD_BYTES + 1)
    if len(raw) > MAX_PAYLOAD_BYTES:
        parser.error("input file too large")
    report = build_world(strict_json(raw.decode("utf-8")), args.as_of)
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()

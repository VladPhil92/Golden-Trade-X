"""Strict shadow-observation import and isolated, cost-aware quote replay.

Exploratory only: no orders, portfolio simulation, session/news authorization or
official OOS certification. All timestamps use one declared broker clock.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import random
from bisect import bisect_left
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import mean
from typing import Iterable

try:
    from scripts.agent_memory import strict_json
except ModuleNotFoundError:
    from agent_memory import strict_json

STRATEGIES = ("TREND_CONTINUATION_V1", "RANGE_BREAKOUT_V1",
              "MEAN_REVERSION_V1", "LIQUIDITY_SWEEP_V1")
OBS_HEADER = ("Schema,Server,Account,Magic,Symbol,Timeframe,DecisionBar,ObservedAt,"
              "SignalBar,Strategy,Direction,DataValid,QuoteValid,Reason,SignalClose,ATR,"
              "PriorHigh,PriorLow,FastMean,SlowMean,Bid,Ask,QuoteTime").split(",")
TICK_HEADER = "Server,Symbol,TimeMsc,Bid,Ask".split(",")
CONTEXT_FIELDS = ("SignalClose", "ATR", "PriorHigh", "PriorLow", "FastMean", "SlowMean")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_rows(raw: bytes, header: list[str]) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if reader.fieldnames != header:
        raise ValueError("unexpected CSV schema")
    rows = list(reader)
    if not rows or any(None in row or None in row.values() for row in rows):
        raise ValueError("empty or malformed CSV")
    return rows


def number(value: object) -> float:
    if isinstance(value, bool):
        raise ValueError("boolean is not numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("non-finite number")
    return result


def integer(value: str) -> int:
    if not value or value.strip() != value or str(int(value)) != value:
        raise ValueError("noncanonical integer")
    return int(value)


@dataclass(frozen=True)
class Observation:
    server: str
    account: int
    magic: int
    symbol: str
    decision: int
    observed: int
    signal: int
    strategy: str
    direction: int
    data_valid: int
    quote_valid: int
    reason: str
    context: tuple[float, ...]
    bid: float
    ask: float
    quote_time: int

    @property
    def identity(self) -> tuple:
        return (self.server, self.account, self.magic, self.symbol, self.decision, self.strategy)

    @property
    def atr(self) -> float:
        return self.context[1]


def parse_observations(raw: bytes) -> tuple[list[Observation], int]:
    unique: dict[tuple, Observation] = {}
    duplicates = 0
    for row in read_rows(raw, OBS_HEADER):
        if row["Schema"] != "1" or row["Timeframe"] != "15":
            raise ValueError("only shadow schema 1 / M15 supported")
        if not row["Server"].strip() or not row["Symbol"].strip() or not row["Reason"].strip():
            raise ValueError("missing identity/reason")
        o = Observation(
            row["Server"], integer(row["Account"]), integer(row["Magic"]), row["Symbol"],
            integer(row["DecisionBar"]), integer(row["ObservedAt"]), integer(row["SignalBar"]),
            row["Strategy"], integer(row["Direction"]), integer(row["DataValid"]),
            integer(row["QuoteValid"]), row["Reason"],
            tuple(number(row[k]) for k in CONTEXT_FIELDS), number(row["Bid"]),
            number(row["Ask"]), integer(row["QuoteTime"]),
        )
        if o.account <= 0 or o.magic <= 0 or o.strategy not in STRATEGIES:
            raise ValueError("invalid observation identity")
        if o.decision <= 0 or o.decision % 900 or not o.decision <= o.observed < o.decision + 900:
            raise ValueError("invalid decision/observation chronology")
        if o.direction not in (-1, 0, 1) or o.data_valid not in (0, 1) or o.quote_valid not in (0, 1):
            raise ValueError("invalid flags")
        if o.data_valid:
            if o.signal != o.decision - 900 or min(o.context) <= 0 or o.context[2] <= o.context[3]:
                raise ValueError("invalid causal price context")
        elif o.direction != 0:
            raise ValueError("invalid data cannot emit direction")
        if o.quote_valid:
            if not o.decision <= o.quote_time <= o.observed or o.observed - o.quote_time > 60:
                raise ValueError("invalid quote chronology")
            if not 0 < o.bid <= o.ask:
                raise ValueError("invalid bid/ask")
        elif (o.bid, o.ask, o.quote_time) != (0, 0, 0):
            raise ValueError("invalid quote must use zero sentinels")
        if o.data_valid:
            expected = ("QUOTE_UNAVAILABLE_OR_STALE" if not o.quote_valid else
                        ("RESEARCH_CANDIDATE" if o.direction else "NO_SIGNAL"))
            if o.reason != expected:
                raise ValueError("inconsistent reason")
        if o.identity in unique:
            if unique[o.identity] != o:
                raise ValueError("conflicting observation identity")
            duplicates += 1
        unique[o.identity] = o
    observations = sorted(unique.values(), key=lambda o: (o.decision, o.symbol, o.strategy))
    if len({(o.server, o.account, o.magic) for o in observations}) != 1:
        raise ValueError("mixed broker/account/magic")
    groups: dict[tuple, list[Observation]] = defaultdict(list)
    for o in observations:
        groups[o.identity[:-1]].append(o)
    for group in groups.values():
        if {o.strategy for o in group} != set(STRATEGIES):
            raise ValueError("incomplete four-strategy scan")
        if len({(o.observed, o.signal, o.data_valid, o.quote_valid, o.context,
                 o.bid, o.ask, o.quote_time) for o in group}) != 1:
            raise ValueError("inconsistent shared snapshot")
    return observations, duplicates


@dataclass(frozen=True)
class Tick:
    time_ms: int
    bid: float
    ask: float


def parse_ticks(raw: bytes, server: str) -> dict[str, list[Tick]]:
    result: dict[str, list[Tick]] = defaultdict(list)
    for row in read_rows(raw, TICK_HEADER):
        if row["Server"] != server or not row["Symbol"].strip():
            raise ValueError("mixed clock or missing symbol")
        tick = Tick(integer(row["TimeMsc"]), number(row["Bid"]), number(row["Ask"]))
        if tick.time_ms <= 0 or not 0 < tick.bid <= tick.ask:
            raise ValueError("invalid tick")
        series = result[row["Symbol"]]
        # Preserve ordering in broker export. Same-millisecond rows with distinct
        # prices have unknown sequence in this schema and are rejected.
        if series and tick.time_ms <= series[-1].time_ms:
            if tick == series[-1]:
                continue
            raise ValueError("unsorted or ambiguous tick timestamps")
        series.append(tick)
    return dict(result)


@dataclass(frozen=True)
class ReplayPolicy:
    window_start: int
    window_end: int
    sl_atr: float
    tp_atr: float
    hold_seconds: int
    entry_timeout_seconds: int
    max_tick_gap_seconds: int
    max_spread_bps: float
    slippage_bps_per_side: float
    commission_bps_roundtrip: float
    financing_bps_roundtrip: float

    def validate(self) -> None:
        for key in ("window_start", "window_end", "hold_seconds", "entry_timeout_seconds",
                    "max_tick_gap_seconds"):
            if type(getattr(self, key)) is not int or getattr(self, key) <= 0:
                raise ValueError("invalid integer policy field: " + key)
        if self.window_start >= self.window_end or self.hold_seconds > 86400:
            raise ValueError("invalid window/holding horizon")
        if self.entry_timeout_seconds > 900 or self.max_tick_gap_seconds > 900:
            raise ValueError("invalid time tolerance")
        for key in ("sl_atr", "tp_atr", "max_spread_bps", "slippage_bps_per_side",
                    "commission_bps_roundtrip", "financing_bps_roundtrip"):
            raw = getattr(self, key)
            if type(raw) not in (int, float):
                raise ValueError("invalid numeric policy field: " + key)
            x = number(raw)
            if x < 0 or x > 1000 or (key in ("sl_atr", "tp_atr", "max_spread_bps") and x == 0):
                raise ValueError("invalid policy field: " + key)


@dataclass(frozen=True)
class Outcome:
    status: str
    net_r: float | None = None
    entry_ms: int | None = None
    exit_ms: int | None = None
    entry: float | None = None
    exit: float | None = None


def replay(o: Observation, ticks: list[Tick], times: list[int], p: ReplayPolicy) -> Outcome:
    if not p.window_start <= o.observed < p.window_end:
        return Outcome("OUTSIDE_WINDOW")
    if not o.data_valid or not o.quote_valid or not o.direction:
        return Outcome("NOT_ELIGIBLE")
    if o.observed + 1 + p.entry_timeout_seconds + p.hold_seconds + p.max_tick_gap_seconds >= p.window_end:
        return Outcome("WINDOW_BOUNDARY")
    # ObservedAt has second resolution: never use a tick from that same second.
    earliest = (o.observed + 1) * 1000
    i = bisect_left(times, earliest)
    if i == len(ticks) or ticks[i].time_ms > earliest + p.entry_timeout_seconds * 1000:
        return Outcome("ENTRY_MISSING")
    first = ticks[i]
    mid = first.bid + (first.ask - first.bid) / 2
    if (first.ask - first.bid) / mid * 10000 > p.max_spread_bps:
        return Outcome("SPREAD_REJECTED")
    side = o.direction
    slip = p.slippage_bps_per_side / 10000
    entry = (first.ask if side == 1 else first.bid) * (1 + side * slip)
    risk = p.sl_atr * o.atr
    target = p.tp_atr * o.atr
    if not math.isfinite(entry + risk + target) or risk <= 0 or entry <= 0:
        raise ValueError("invalid entry geometry")
    if entry - (risk if side == 1 else target) <= 0:
        return Outcome("INVALID_GEOMETRY")
    stop = entry - side * risk
    take = entry + side * target
    # Positive ATR distances can still round to the entry at float precision.
    # Do not treat a zero-width stop or target as an executable geometry.
    if not (math.isfinite(stop) and math.isfinite(take) and 0 < min(stop, take)
            and side*(entry-stop) > 0 and side*(take-entry) > 0):
        return Outcome("INVALID_GEOMETRY")
    deadline = first.time_ms + p.hold_seconds * 1000
    previous = first.time_ms
    for index in range(i, len(ticks)):
        tick = ticks[index]
        if tick.time_ms >= p.window_end * 1000 or tick.time_ms - previous > p.max_tick_gap_seconds * 1000:
            return Outcome("CENSORED_TICK_GAP", entry_ms=first.time_ms, entry=entry)
        previous = tick.time_ms
        quote = tick.bid if side == 1 else tick.ask
        if side * (quote - stop) <= 0:
            status = "STOP"
        elif side * (quote - take) >= 0:
            status = "TARGET"
        elif tick.time_ms >= deadline:
            status = "TIME"
        else:
            continue
        # Market exit at observed quote, not a guaranteed fill at SL/TP.
        exit_price = quote * (1 - side * slip)
        costs = entry * (p.commission_bps_roundtrip + p.financing_bps_roundtrip) / 10000
        net_r = (side * (exit_price - entry) - costs) / risk
        if not math.isfinite(net_r):
            raise ValueError("invalid outcome")
        return Outcome(status, net_r, first.time_ms, tick.time_ms, entry, exit_price)
    return Outcome("CENSORED_END_OF_DATA", entry_ms=first.time_ms, entry=entry)


def summarize(outcomes: Iterable[tuple[Observation, Outcome]]) -> dict:
    rows = list(outcomes)
    statuses: dict[str, int] = defaultdict(int)
    days: dict[int, list[float]] = defaultdict(list)
    for obs, result in rows:
        statuses[result.status] += 1
        if result.net_r is not None:
            days[obs.decision // 86400].append(result.net_r)
    values = [v for day in days.values() for v in day]
    positive = sum(v for v in values if v > 0)
    negative = -sum(v for v in values if v < 0)
    interval = None
    # Descriptive day-cluster bootstrap, not independent OOS or multiple-test correction.
    if len(days) >= 20:
        rng = random.Random(42)
        clusters = [days[k] for k in sorted(days)]
        estimates = []
        for _ in range(1000):
            sample = [v for _ in clusters for v in rng.choice(clusters)]
            estimates.append(mean(sample))
        estimates.sort()
        interval = [estimates[25], estimates[974]]
    return {"observations": len(rows), "statuses": dict(sorted(statuses.items())),
            "resolved": len(values), "distinct_decision_days": len(days),
            "mean_net_r": mean(values) if values else None,
            "sum_net_r": sum(values) if values else None,
            "win_rate": sum(v > 0 for v in values) / len(values) if values else None,
            "profit_factor_r": positive / negative if negative else None,
            "descriptive_day_bootstrap_95": interval}


def prepare_replay(obs_raw: bytes, tick_raw: bytes, policy_raw: bytes, provenance_raw: bytes):
    """Validate the original byte-bound contract once; return internal replay inputs."""
    provenance = strict_json(provenance_raw.decode('utf-8'))
    if not isinstance(provenance, dict) or set(provenance) != {
        "schema", "source_type", "server", "clock_id", "git_sha", "preset_sha256",
        "observation_sha256", "tick_sha256", "policy_sha256"
    }:
        raise ValueError("invalid provenance contract")
    if type(provenance["schema"]) is not int or provenance["schema"] != 1 or provenance["source_type"] not in ("demo", "strategy_tester", "synthetic"):
        raise ValueError("unrecognized provenance source")
    for key, length in (("git_sha", 40), ("preset_sha256", 64)):
        value = provenance[key]
        if not isinstance(value, str) or len(value) != length or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("invalid provenance hash")
        if not any(c != "0" for c in value):
            raise ValueError("placeholder provenance hash")
    for key, raw in (("observation_sha256", obs_raw), ("tick_sha256", tick_raw), ("policy_sha256", policy_raw)):
        if provenance[key] != digest(raw):
            raise ValueError("provenance digest mismatch: " + key)
    if not isinstance(provenance["clock_id"], str) or not provenance["clock_id"].strip():
        raise ValueError("missing broker clock identity")
    policy_data = strict_json(policy_raw.decode('utf-8'))
    if not isinstance(policy_data, dict):
        raise ValueError('invalid replay policy contract')
    policy = ReplayPolicy(**policy_data)
    policy.validate()
    observations, duplicates = parse_observations(obs_raw)
    if provenance["server"] != observations[0].server:
        raise ValueError("provenance server mismatch")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if set(ticks) != {o.symbol for o in observations}:
        raise ValueError("tick/observation symbol mismatch")
    return provenance, policy, observations, duplicates, ticks


def assemble_report(provenance, policy, observations, duplicates, provenance_raw, results):
    """Preserve the reference report shape and ordering for internal replay engines."""
    groups: dict[tuple[str, str], list[tuple[Observation, Outcome]]] = defaultdict(list)
    details = []
    for o, result in zip(observations, results, strict=True):
        groups[o.symbol, o.strategy].append((o, result))
        details.append({"identity": list(o.identity), **asdict(result)})
    return {"schema": 1, "status": "EXPLORATORY_ISOLATED_REPLAY_ONLY",
            "official_oos": False, "live_authorized": False, "provenance": provenance,
            "provenance_sha256": digest(provenance_raw), "exact_duplicates": duplicates,
            "policy": asdict(policy), "segments": [
                {"symbol": k[0], "strategy": k[1], **summarize(v)} for k, v in sorted(groups.items())
            ], "outcomes": details,
            "limitations": ["Unverified upstream tick completeness and broker clock attestation",
                            "No portfolio, session/news guards, broker fill, or EMA baseline comparison",
                            "Censored outcomes excluded from estimates; selection bias possible",
                            "Cost approximations in price units; no account currency P&L",
                            "No multiple-testing adjustment or official OOS certification"]}


def build_report(obs_raw: bytes, tick_raw: bytes, policy_raw: bytes, provenance_raw: bytes) -> dict:
    provenance, policy, observations, duplicates, ticks = prepare_replay(obs_raw, tick_raw, policy_raw, provenance_raw)
    times = {symbol: [tick.time_ms for tick in series] for symbol, series in ticks.items()}
    results = (replay(o, ticks[o.symbol], times[o.symbol], policy) for o in observations)
    return assemble_report(provenance, policy, observations, duplicates, provenance_raw, results)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("observations", "ticks", "policy", "provenance", "output"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    report = build_report(args.observations.read_bytes(), args.ticks.read_bytes(),
                          args.policy.read_bytes(), args.provenance.read_bytes())
    # Do not silently overwrite existing evidence.
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()

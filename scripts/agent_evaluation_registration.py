"""Byte-pinned registration for offline integrated QRL diagnostics."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from scripts import agent_integrated_evaluation as qrl
from scripts.agent_memory import strict_json
from scripts.agent_portfolio_risk import validate_limits
from scripts.strategy_shadow_replay import ReplayPolicy, digest, parse_observations

MODEL = "QRL_EVALUATION_REGISTRATION_V1"
MAX_REGISTRATION_BYTES = 16384
HASH = re.compile(r"[0-9a-f]{64}")
SHA = re.compile(r"[0-9a-f]{40}")
SOURCE_FIELDS = ("source_type", "server", "clock_id", "git_sha", "preset_sha256")


def checked_json(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_REGISTRATION_BYTES:
        raise ValueError("registration input byte budget exceeded")
    return strict_json(raw.decode("utf-8"))


def validate_source(raw):
    obj = checked_json(raw)
    if not isinstance(obj, dict) or set(obj) != set(SOURCE_FIELDS) | {"symbols"}:
        raise ValueError("invalid registration source contract")
    if any(not isinstance(obj[k], str) or not 0 < len(obj[k]) <= 256
           or obj[k] != obj[k].strip() for k in SOURCE_FIELDS):
        raise ValueError("invalid source field")
    if obj["source_type"] not in ("demo", "strategy_tester", "synthetic"):
        raise ValueError("invalid source type")
    if not SHA.fullmatch(obj["git_sha"]) or not HASH.fullmatch(obj["preset_sha256"]):
        raise ValueError("invalid source hashes")
    symbols = obj["symbols"]
    if (not isinstance(symbols, list) or not 1 <= len(symbols) <= 2
            or any(not isinstance(s, str) or not 0 < len(s) <= 64 or s != s.strip()
                   for s in symbols) or symbols != sorted(set(symbols))):
        raise ValueError("symbols must be unique and sorted")
    return obj


def freeze(policy_raw, limits_raw, plan_raw, source_raw):
    """Validate and bind exact configuration bytes without reading market data."""
    source = validate_source(source_raw)
    policy = ReplayPolicy(**checked_json(policy_raw))
    policy.validate()
    limits = validate_limits(checked_json(limits_raw))
    _, _, _, holdout, _ = qrl.validate_plan(plan_raw, policy, limits, source["symbols"])
    return {
        "schema": 1, "model": MODEL, "status": "LOCAL_CONFIGURATION_COMMITMENT",
        "input_hashes": {"policy": digest(policy_raw), "limits": digest(limits_raw),
                         "plan": digest(plan_raw), "source_contract": digest(source_raw)},
        "source_contract": source,
        "window": {"start": policy.window_start, "end": policy.window_end,
                   "holdout_start": holdout.window_start},
        "independent_timestamp_verified": False,
        "prospective_registration_verified": False,
        "source_authentication_verified": False,
        "official_oos": False, "profitability_verified": False,
        "strategy_promotion_authorized": False, "new_order_authorized": False,
        "resource_acquisition_authorized": False,
    }


def registration_bytes(policy_raw, limits_raw, plan_raw, source_raw):
    return qrl.encoded(freeze(policy_raw, limits_raw, plan_raw, source_raw)) + b"\n"


def evaluate(registration_raw, expected_sha256, obs_raw, tick_raw, policy_raw,
             provenance_raw, limits_raw, plan_raw, source_raw):
    """Require an externally retained digest; recompute, never trust supplied reports."""
    if not isinstance(expected_sha256, str) or not HASH.fullmatch(expected_sha256):
        raise ValueError("expected registration SHA-256 required")
    if (not isinstance(registration_raw, bytes)
            or not 0 < len(registration_raw) <= MAX_REGISTRATION_BYTES
            or digest(registration_raw) != expected_sha256):
        raise ValueError("registration digest mismatch")
    expected = registration_bytes(policy_raw, limits_raw, plan_raw, source_raw)
    if expected != registration_raw:
        raise ValueError("registered configuration mismatch")
    contract = validate_source(source_raw)
    # Bound source parsing before inspecting the supplied evidence.
    if any(not isinstance(raw, bytes) or not 0 < len(raw) <= qrl.comparative.MAX_BYTES
           for raw in (obs_raw, tick_raw, provenance_raw)):
        raise ValueError("evidence byte budget exceeded")
    provenance = strict_json(provenance_raw.decode("utf-8"))
    if not isinstance(provenance, dict) or any(
            provenance.get(k) != contract[k] for k in SOURCE_FIELDS):
        raise ValueError("registered source identity mismatch")
    observations, _ = parse_observations(obs_raw)
    if sorted({o.symbol for o in observations}) != contract["symbols"]:
        raise ValueError("registered symbol set mismatch")
    report = qrl.report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw)
    result = {
        "schema": 1, "model": MODEL, "status": "REGISTERED_CONFIGURATION_MATCH",
        "registration_sha256": expected_sha256,
        "integrated_report": report,
        "independent_timestamp_verified": False,
        "prospective_registration_verified": False,
        "source_authentication_verified": False,
        "official_oos": False, "profitability_verified": False,
        "strategy_promotion_authorized": False, "new_order_authorized": False,
        "resource_acquisition_authorized": False,
    }
    if len(qrl.encoded(result)) > qrl.MAX_OUTPUT_BYTES:
        raise ValueError("registered report exceeds output budget")
    return result


def read_small(path):
    with path.open("rb") as f:
        return f.read(MAX_REGISTRATION_BYTES + 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("freeze", "evaluate"):
        p = sub.add_parser(command)
        for name in ("policy", "limits", "plan", "source-contract", "output"):
            p.add_argument("--" + name, required=True, type=Path)
        if command == "evaluate":
            for name in ("registration", "observations", "ticks", "provenance"):
                p.add_argument("--" + name, required=True, type=Path)
            p.add_argument("--expected-sha256", required=True)
    args = parser.parse_args()
    try:
        policy, limits, plan, source = map(
            read_small, (args.policy, args.limits, args.plan, args.source_contract))
        if args.command == "freeze":
            raw = registration_bytes(policy, limits, plan, source)
        else:
            result = evaluate(read_small(args.registration), args.expected_sha256,
                              qrl.comparative.read(args.observations),
                              qrl.comparative.read(args.ticks), policy,
                              qrl.comparative.read(args.provenance), limits, plan, source)
            raw = qrl.encoded(result) + b"\n"
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        with args.output.open("xb") as f:
            f.write(raw)
        print(json.dumps({"model": MODEL, "output_sha256": digest(raw),
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "Registration rejected: " + str(exc) + "\n")


if __name__ == "__main__":
    main()

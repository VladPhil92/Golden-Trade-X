"""GTX capability registry: inventory and metadata plans, never execution."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts import agent_capability_audit as audit
from scripts import agent_capability_contracts as contracts

MODEL = "GTX_CAPABILITY_REGISTRY_V1"
ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = "config/intelligence/capabilities.json"
PERMISSIONS_PATH = "config/intelligence/permissions.json"


def read_config(path):
    with path.open("rb") as stream:
        return stream.read(contracts.MAX_CONFIG_BYTES + 1)


def report(root, registry_raw, permissions_raw, targets=(), **inventory_options):
    caps = contracts.registry(registry_raw)
    allowed = contracts.permissions(permissions_raw, caps)
    targets = contracts.items(list(targets), contracts.IDENT)
    ordered = contracts.topological(caps, targets)
    snapshot = audit.inventory(root, caps, **inventory_options)
    flags = []
    if snapshot["uncatalogued_modules"]:
        flags.append("UNCATALOGUED_MODULES")
    if snapshot["missing_registered_modules"]:
        flags.append("MISSING_REGISTERED_MODULES")
    for key in ordered:
        if key not in allowed:
            flags.append("PLANNING_DENIED:" + key)
        if not snapshot["capabilities"][key]["inventory_ready"]:
            flags.append("INVENTORY_NOT_READY:" + key)
    if not ordered:
        status = "INVENTORY_ONLY"
    elif flags:
        status = "PLAN_BLOCKED"
    else:
        status = "METADATA_PLAN_AVAILABLE"
    return {"schema": 1, "model": MODEL,
            "input_hashes": {"registry": audit.sha(registry_raw),
                             "permissions": audit.sha(permissions_raw)},
            "inventory": snapshot, "allowed_planning": sorted(allowed),
            "plan": {"requested": sorted(targets), "status": status,
                     "prerequisite_order": ordered if status == "METADATA_PLAN_AVAILABLE" else [],
                     "review_flags": sorted(set(flags))},
            "module_execution_authorized": False, "new_order_authorized": False,
            "broker_access_authorized": False, "journal_mutation_authorized": False,
            "strategy_promotion_authorized": False, "resource_acquisition_authorized": False,
            "profitability_verified": False, "official_oos": False,
            "limitations": ["Metadata only; no module imports, dispatch or callable resolution.",
                            "Declared prerequisites are planning relationships, not a Python import graph.",
                            "Package presence does not prove version compatibility or runtime readiness.",
                            "Fingerprints do not authenticate a trusted release or market evidence."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--plan", nargs="+", default=[])
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        result = report(args.root, read_config(args.root / REGISTRY_PATH),
                        read_config(args.root / PERMISSIONS_PATH), args.plan)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
        print(json.dumps({"model": MODEL, "status": result["plan"]["status"],
                          "registered_modules": result["inventory"]["registered_module_count"],
                          "new_order_authorized": False}))
        if result["plan"]["status"] == "PLAN_BLOCKED":
            raise SystemExit(2)
    except (ValueError, TypeError, KeyError, OSError, RecursionError) as exc:
        parser.exit(2, "Capability registry rejected: " + str(exc) + "\n")


if __name__ == "__main__":
    main()

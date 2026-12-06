"""Strict metadata contracts for the GTX research capability registry."""
from __future__ import annotations

import json
import re

MAX_CONFIG_BYTES = 128 * 1024
MAX_CAPABILITIES = 128
IDENT = re.compile(r"[a-z][a-z0-9_]{0,63}")
MODULE = re.compile(r"scripts/agent_[a-z][a-z0-9_]{0,80}\.py")
PACKAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
DENIED = ("order_execution", "broker_access", "journal_mutation",
          "model_promotion", "resource_acquisition")
FIELDS = {"id", "version", "description", "mode", "maturity", "modules",
          "requires", "packages", "inputs", "limitations", "validation"}


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("nonfinite JSON constant: " + value)


def parse(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_CONFIG_BYTES:
        raise ValueError("configuration byte budget exceeded")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("invalid configuration encoding or nesting") from exc


def text(value):
    if not isinstance(value, str) or not 0 < len(value) <= 1024 or not value.strip():
        raise ValueError("invalid capability text")
    return value


def items(value, pattern=None, *, minimum=0):
    if not isinstance(value, list) or not minimum <= len(value) <= MAX_CAPABILITIES:
        raise ValueError("invalid capability list")
    for entry in value:
        text(entry)
        if pattern is not None and not pattern.fullmatch(entry):
            raise ValueError("invalid capability identifier or path")
    if len(set(value)) != len(value):
        raise ValueError("duplicate capability list item")
    return value


def topological(caps, targets):
    """Stable prerequisite ordering; targets must already be validated."""
    ordered, active, done = [], set(), set()

    def visit(key):
        if key not in caps:
            raise ValueError("unknown capability dependency: " + key)
        if key in active:
            raise ValueError("capability dependency cycle")
        if key in done:
            return
        active.add(key)
        for parent in sorted(caps[key]["requires"]):
            visit(parent)
        active.remove(key)
        done.add(key)
        ordered.append(key)

    for key in sorted(targets):
        visit(key)
    return ordered


def registry(raw):
    obj = parse(raw)
    if (not isinstance(obj, dict) or set(obj) != {"schema", "capabilities"}
            or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid registry schema")
    rows = obj["capabilities"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_CAPABILITIES:
        raise ValueError("invalid capability count")
    caps, modules = {}, set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError("invalid capability fields")
        key = row["id"]
        if not isinstance(key, str) or not IDENT.fullmatch(key) or key in caps:
            raise ValueError("invalid or duplicate capability id")
        if type(row["version"]) is not int or not 1 <= row["version"] <= 1000:
            raise ValueError("invalid capability version")
        if row["mode"] not in ("offline", "operator_only") or row["maturity"] != "experimental":
            raise ValueError("invalid capability mode or maturity")
        for field in ("description", "limitations", "validation"):
            text(row[field])
        items(row["modules"], MODULE, minimum=1)
        items(row["requires"], IDENT)
        items(row["packages"], PACKAGE)
        items(row["inputs"], minimum=1)
        for path in row["modules"]:
            if path in modules:
                raise ValueError("module registered more than once")
            modules.add(path)
        caps[key] = row
    topological(caps, caps)
    return caps


def permissions(raw, caps):
    obj = parse(raw)
    if (not isinstance(obj, dict) or set(obj) != {"schema", "allowed_planning", *DENIED}
            or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid permissions schema")
    if any(obj[key] is not False for key in DENIED):
        raise ValueError("privileged capabilities must remain denied")
    allowed = items(obj["allowed_planning"], IDENT)
    for key in allowed:
        if key not in caps or caps[key]["mode"] != "offline":
            raise ValueError("operator-only or unknown capability cannot be planned")
    return frozenset(allowed)

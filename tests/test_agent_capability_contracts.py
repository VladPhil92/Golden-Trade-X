"""Strict capability metadata contracts; no target module is executed."""
import json

import pytest

from scripts import agent_capability_contracts as c


def raw(value):
    return json.dumps(value).encode()


def skill(key, requires=(), mode="offline"):
    return {"id": key, "version": 1, "description": "Research skill",
            "mode": mode, "maturity": "experimental",
            "modules": ["scripts/agent_" + key + ".py"], "requires": list(requires),
            "packages": [], "inputs": ["Verified evidence"],
            "limitations": "No trading authority", "validation": "Synthetic checks only"}


def catalog(*skills):
    return raw({"schema": 1, "capabilities": skills})


def policy(*allowed):
    return {"schema": 1, "allowed_planning": list(allowed), **dict.fromkeys(c.DENIED, False)}


def test_dependency_order_and_repeated_prerequisites():
    caps = c.registry(catalog(skill("a"), skill("b", ["a"]), skill("c", ["a", "b"])))
    assert c.topological(caps, ["c", "b"]) == ["a", "b", "c"]
    assert c.permissions(raw(policy("c", "a", "b")), caps) == {"a", "b", "c"}


@pytest.mark.parametrize("skills", [
    [skill("a", ["b"]), skill("b", ["a"])],
    [skill("a", ["missing"])],
    [skill("a"), skill("a")],
    [skill("a"), dict(skill("b"), modules=["scripts/agent_a.py"])],
    [dict(skill("a"), modules=["scripts/../agent_a.py"])],
    [dict(skill("a"), version=True)],
    [dict(skill("a"), maturity="validated")],
    [dict(skill("a"), callable="os.system")],
])
def test_invalid_capability_metadata(skills):
    with pytest.raises(ValueError):
        c.registry(catalog(*skills))


def test_duplicate_json_fields_and_nonfinite_values():
    for content in (b'{"schema":1,"schema":1}', b'{"value":NaN}'):
        with pytest.raises(ValueError):
            c.parse(content)


@pytest.mark.parametrize("key", c.DENIED)
def test_privileged_permissions_cannot_be_enabled(key):
    caps = c.registry(catalog(skill("a")))
    value = policy("a")
    value[key] = True
    with pytest.raises(ValueError, match="remain denied"):
        c.permissions(raw(value), caps)


def test_operator_only_and_unknown_cannot_be_allowed():
    caps = c.registry(catalog(skill("a", mode="operator_only")))
    for name in ("a", "missing"):
        with pytest.raises(ValueError, match="cannot be planned"):
            c.permissions(raw(policy(name)), caps)

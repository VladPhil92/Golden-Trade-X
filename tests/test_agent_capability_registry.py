"""Capability audit is local metadata only, not module dispatch."""
import json
from pathlib import Path

import pytest

from scripts import agent_capability_registry as registry
from tests.test_agent_capability_contracts import catalog, policy, raw, skill


def run(root, caps, permissions, targets=(), **kwargs):
    return registry.report(root, caps, raw(permissions), targets,
                           python_version=(3, 12), system="Linux", **kwargs)


def files(root, *names):
    directory = root / "scripts"
    directory.mkdir(exist_ok=True)
    for name in names:
        # Any import would raise, proving the audit does not execute source.
        (directory / ("agent_" + name + ".py")).write_text("raise RuntimeError('never import')\n")


def test_real_catalog_covers_checkout():
    root = Path(registry.__file__).resolve().parents[1]
    result = registry.report(root, registry.read_config(root / registry.REGISTRY_PATH),
                             registry.read_config(root / registry.PERMISSIONS_PATH),
                             ["quantitative"], python_version=(3, 12), system="Linux",
                             lookup=lambda _: None)
    inv = result["inventory"]
    assert len(inv["capabilities"]) >= 16
    assert inv["registered_module_count"] >= 51
    assert not inv["missing_registered_modules"]
    assert not inv["uncatalogued_modules"]
    assert result["plan"]["status"] == "METADATA_PLAN_AVAILABLE"
    assert result["plan"]["prerequisite_order"] == ["comparative", "quantitative"]
    assert not result["module_execution_authorized"]
    assert not result["new_order_authorized"]
    assert not result["profitability_verified"]


def test_repeatable_inventory_and_no_module_import(tmp_path):
    files(tmp_path, "a", "b")
    caps = catalog(skill("a"), skill("b", ["a"]))
    p = policy("a", "b")
    first = run(tmp_path, caps, p, ["b"])
    assert first == run(tmp_path, caps, p, ["b"])
    assert first["plan"]["prerequisite_order"] == ["a", "b"]
    path = tmp_path / "scripts/agent_a.py"
    path.write_text("# changed\n")
    second = run(tmp_path, caps, p, ["b"])
    assert first["inventory"]["capabilities"]["a"]["modules"] != second["inventory"]["capabilities"]["a"]["modules"]
    assert not second["module_execution_authorized"]


def test_transitive_permission_denial(tmp_path):
    files(tmp_path, "a", "b")
    result = run(tmp_path, catalog(skill("a"), skill("b", ["a"])), policy("b"), ["b"])
    assert result["plan"]["status"] == "PLAN_BLOCKED"
    assert result["plan"]["prerequisite_order"] == []
    assert "PLANNING_DENIED:a" in result["plan"]["review_flags"]


def test_unregistered_or_missing_sources_block_planning(tmp_path):
    files(tmp_path, "a", "extra")
    result = run(tmp_path, catalog(skill("a"), skill("b")), policy("a"), ["a"])
    assert result["plan"]["status"] == "PLAN_BLOCKED"
    assert result["inventory"]["uncatalogued_modules"] == ["scripts/agent_extra.py"]
    assert result["inventory"]["missing_registered_modules"] == ["scripts/agent_b.py"]


def test_package_presence_and_platform_are_not_compatibility(tmp_path):
    files(tmp_path, "a")
    caps = catalog(dict(skill("a"), packages=["MetaTrader5"]))
    result = run(tmp_path, caps, policy("a"), ["a"], lookup=lambda _: "5.0.1")
    row = result["inventory"]["capabilities"]["a"]
    assert row["packages"]["MetaTrader5"]["version"] == "5.0.1"
    assert "WINDOWS_REQUIRED" in row["flags"]
    assert not result["inventory"]["package_compatibility_verified"]
    assert result["plan"]["status"] == "PLAN_BLOCKED"


def test_missing_package_blocks_affected_plan(tmp_path):
    files(tmp_path, "a")
    caps = catalog(dict(skill("a"), packages=["example"]))
    result = run(tmp_path, caps, policy("a"), ["a"], lookup=lambda _: None)
    assert result["plan"]["status"] == "PLAN_BLOCKED"
    assert "PACKAGE:example:MISSING" in result["inventory"]["capabilities"]["a"]["flags"]


def test_inventory_only_and_unknown_request(tmp_path):
    files(tmp_path, "a")
    caps = catalog(skill("a"))
    result = run(tmp_path, caps, policy())
    assert result["plan"]["status"] == "INVENTORY_ONLY"
    assert not result["broker_access_authorized"]
    with pytest.raises(ValueError, match="unknown capability"):
        run(tmp_path, caps, policy("a"), ["unknown"])


def test_symlinked_source_is_rejected(tmp_path):
    files(tmp_path, "a")
    path = tmp_path / "scripts/agent_a.py"
    path.unlink()
    target = tmp_path / "external.py"
    target.write_text("pass\n")
    try:
        path.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    result = run(tmp_path, catalog(skill("a")), policy("a"), ["a"])
    assert result["plan"]["status"] == "PLAN_BLOCKED"
    assert result["inventory"]["capabilities"]["a"]["modules"]["scripts/agent_a.py"]["status"] == "UNSAFE_PATH"


def test_cli_exclusive_output(tmp_path, monkeypatch):
    files(tmp_path, "a")
    config = tmp_path / "config/intelligence"
    config.mkdir(parents=True)
    (config / "capabilities.json").write_bytes(catalog(skill("a")))
    (config / "permissions.json").write_bytes(raw(policy("a")))
    output = tmp_path / "report.json"
    monkeypatch.setattr("sys.argv", ["registry", "--root", str(tmp_path), "--output", str(output)])
    registry.main()
    first = output.read_bytes()
    assert json.loads(first)["plan"]["status"] == "INVENTORY_ONLY"
    with pytest.raises(SystemExit) as exc:
        registry.main()
    assert exc.value.code == 2
    assert output.read_bytes() == first


def test_recovery_state_is_catalogued_but_not_granted_planning():
    root = registry.ROOT
    result = registry.report(root, registry.read_config(root / registry.REGISTRY_PATH),
                             registry.read_config(root / registry.PERMISSIONS_PATH),
                             ["native_mtf_recovery_state"], python_version=(3, 12),
                             system="Linux", lookup=lambda _: None)
    entry = result["inventory"]["capabilities"]["native_mtf_recovery_state"]
    assert entry["mode"] == "operator_only"
    assert entry["modules"]["scripts/agent_native_mtf_recovery_state.py"]["status"] == "PRESENT"
    assert not result["inventory"]["uncatalogued_modules"]
    assert "native_mtf_recovery_state" not in result["allowed_planning"]
    assert result["plan"]["status"] == "PLAN_BLOCKED"
    assert "PLANNING_DENIED:native_mtf_recovery_state" in result["plan"]["review_flags"]
    assert not result["module_execution_authorized"]
    assert not result["broker_access_authorized"]
    assert not result["new_order_authorized"]


def test_dual_pilot_audit_is_catalogued_without_planning_authority():
    root = registry.ROOT
    result = registry.report(root, registry.read_config(root / registry.REGISTRY_PATH),
                             registry.read_config(root / registry.PERMISSIONS_PATH),
                             ["capture"], python_version=(3, 12), system="Linux",
                             lookup=lambda _: None)
    entry = result["inventory"]["capabilities"]["capture"]
    assert entry["mode"] == "operator_only"
    assert entry["modules"]["scripts/agent_dual_pilot_audit.py"]["status"] == "PRESENT"
    assert not result["inventory"]["uncatalogued_modules"]
    assert "capture" not in result["allowed_planning"]
    assert result["plan"]["status"] == "PLAN_BLOCKED"
    assert "PLANNING_DENIED:capture" in result["plan"]["review_flags"]
    assert not result["module_execution_authorized"]
    assert not result["broker_access_authorized"]
    assert not result["new_order_authorized"]

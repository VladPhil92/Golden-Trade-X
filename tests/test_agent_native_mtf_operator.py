"""Operator CLI regressions, no live MT5 or Windows connection."""
import pytest

from scripts import agent_timeframe_registry as tf
from scripts import agent_native_mtf_operator as operator
from tests.test_agent_native_mtf_campaign import setup


def arguments(tmp_path):
    p, raw, sha, pr, cr, _ = setup()
    for name, data in (("plan.json", raw), ("profile.json", pr), ("calendar.json", cr)):
        (tmp_path/name).write_bytes(data)
    args = ["--plan", str(tmp_path/"plan.json"), "--plan-sha256", sha,
            "--profile", str(tmp_path/"profile.json"), "--calendar", str(tmp_path/"calendar.json")]
    return p, args


def test_preflight_init_status_offline(tmp_path):
    p, args = arguments(tmp_path)
    root = tmp_path/"runtime"
    r = operator.execute(operator.parser().parse_args(args+["preflight"]))
    assert r["status"] == "OFFLINE_PLAN_VALID"
    assert not root.exists() and not r["terminal_connected"]
    operator.execute(operator.parser().parse_args(args+["init", "--runtime", str(root)]),
                     clock=lambda: p["start_utc"]-1)
    s = operator.execute(operator.parser().parse_args(args+["status", "--runtime", str(root)]))
    assert s["status"] == "RETAINED_CHECKPOINT_ONLY"
    assert s["reconciliation"]["counts"]["NOT_DUE"] == p["slot_count"]
    assert not s["new_order_authorized"]


def test_bad_plan_pin_rejected(tmp_path):
    _, args = arguments(tmp_path)
    args[3] = "a"*64
    with pytest.raises(ValueError, match="digest mismatch"):
        operator.execute(operator.parser().parse_args(args+["preflight"]))


def test_run_requires_explicit_windows_confirmation_before_prompt(tmp_path, monkeypatch):
    _, args = arguments(tmp_path)
    monkeypatch.setattr(operator, "is_windows", lambda: False)
    a = operator.parser().parse_args(args+["run", "--runtime", str(tmp_path/"runtime"),
                                          "--terminal", "terminal64.exe",
                                          "--clock-reference", "BTCUSD",
                                          "--confirm-dedicated-demo"])
    def forbidden(_):
        pytest.fail("must not prompt")
    with pytest.raises(ValueError, match="requires Windows"):
        operator.execute(a, prompt=forbidden)
    monkeypatch.setattr(operator, "is_windows", lambda: True)
    a.confirm_dedicated_demo = False
    with pytest.raises(ValueError, match="requires Windows"):
        operator.execute(a, prompt=forbidden)


def test_lease_exclusion_and_failure_retention(tmp_path):
    path = tmp_path/"native-mtf-campaign.lock"
    sha = "a"*64
    with operator.operator_lease(tmp_path, sha):
        with pytest.raises(FileExistsError):
            with operator.operator_lease(tmp_path, sha):
                pytest.fail("duplicate lease")
    assert not path.exists()
    with pytest.raises(KeyboardInterrupt):
        with operator.operator_lease(tmp_path, sha):
            raise KeyboardInterrupt
    assert path.read_text().strip() == sha


def test_catalog_operator_only():
    from pathlib import Path
    from scripts import agent_capability_contracts as contracts

    config = Path(operator.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items() if "scripts/agent_native_mtf_operator.py" in v["modules"]] == ["capture"]
    assert "capture" not in allowed

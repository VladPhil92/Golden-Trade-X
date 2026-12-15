"""Operator CLI regressions, no live MT5 or Windows connection."""
import pytest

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


def audit_fixture(args):
    from scripts import agent_native_mtf_campaign as campaign

    root, raw, sha, pr, cr, _, _ = args
    plan = campaign.parse_plan(raw, sha, pr, cr)
    return operator.audit_terminal(root, raw, sha, pr, cr, plan)


def inventory(root):
    return {p.name: p.read_bytes() for p in root.iterdir()}


def test_terminal_audit_complete_reproducible_and_no_mutation(tmp_path):
    from scripts import agent_timeframe_registry as tf
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, foreground

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, mt5, start = args
    mt5.now = start
    foreground(root, raw, sha, pr, cr, mt5, lambda seconds: setattr(mt5, "now", mt5.now+seconds))
    before = inventory(root)
    calls = list(mt5.calls)
    report = audit_fixture(args)
    assert report["status"] == "TERMINAL_STRUCTURAL_SCREEN_COMPLETE"
    assert report["reconciliation"]["counts"]["COMPLETE_ARTIFACT"] == 3
    assert report["ledger_report_sha256"]
    assert all(v["witnesses"] == 3 for v in report["frame_counts"].values())
    assert all(0 < v["unique_origins"] <= v["witnesses"] for v in report["frame_counts"].values())
    assert not report["independent_acceptance_verified"]
    assert not report["operator_process_exit_verified"]
    assert not report["training_authorized"] and not report["new_order_authorized"]
    assert report["audit_sha256"] == tf.digest(tf.encoded(
        {k: v for k, v in report.items() if k != "audit_sha256"}))
    assert report == audit_fixture(args)
    assert before == inventory(root) and calls == mt5.calls


@pytest.mark.parametrize("retain", [False, True])
def test_terminal_audit_missing_evidence_never_accepted(tmp_path, retain):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, step

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, mt5, start = args
    if retain:
        mt5.now = start
        step(root, raw, sha, pr, cr, mt5)
    mt5.now = start+180
    step(root, raw, sha, pr, cr, mt5)
    report = audit_fixture(args)
    assert report["status"] == "TERMINAL_REVIEW_REQUIRED"
    assert report["reconciliation"]["counts"]["MISSING_EVIDENCE"] == 3-int(retain)
    assert bool(report["ledger_report_sha256"]) is retain
    assert all(v["witnesses"] == int(retain) for v in report["frame_counts"].values())
    assert not report["all_slots_complete_artifacts"]


def test_terminal_audit_rejects_active_and_locked_runtime(tmp_path):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup

    args = runtime_setup(tmp_path)
    root, _, _, _, _, mt5, _ = args
    before = inventory(root)
    with pytest.raises(ValueError, match="terminal cutoff"):
        audit_fixture(args)
    assert inventory(root) == before and not mt5.calls
    lock = root/".runtime.lock"
    lock.write_text("held")
    with pytest.raises(FileExistsError):
        audit_fixture(args)
    assert lock.read_text() == "held"


def test_terminal_audit_rejects_tampered_artifact(tmp_path):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, step

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, mt5, start = args
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    mt5.now = start+180
    step(root, raw, sha, pr, cr, mt5)
    artifact = root/"slot-001.artifact.json"
    artifact.write_bytes(artifact.read_bytes()+b" ")
    before = inventory(root)
    with pytest.raises(ValueError, match="byte length mismatch"):
        audit_fixture(args)
    assert before == inventory(root)


def test_audit_cli_routes_without_terminal_or_prompt(tmp_path):
    p, args = arguments(tmp_path)
    root = tmp_path/"runtime"
    operator.execute(operator.parser().parse_args(args+["init", "--runtime", str(root)]),
                     clock=lambda: p["start_utc"]-1)
    def forbidden(_):
        pytest.fail("must not prompt")
    with pytest.raises(ValueError, match="terminal cutoff"):
        operator.execute(operator.parser().parse_args(args+["audit", "--runtime", str(root)]),
                         prompt=forbidden)


def test_terminal_audit_partial_sweep_requires_review(tmp_path):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, step

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, mt5, start = args
    for i in range(3):
        mt5.now = start+60*i
        mt5.missing = "M1" if i == 1 else None
        step(root, raw, sha, pr, cr, mt5)
    mt5.now = start+180
    step(root, raw, sha, pr, cr, mt5)
    before = inventory(root)
    result = audit_fixture(args)
    assert result["status"] == "TERMINAL_REVIEW_REQUIRED"
    assert result["reconciliation"]["counts"]["PARTIAL_ARTIFACT"] == 1
    assert result["reconciliation"]["counts"]["COMPLETE_ARTIFACT"] == 2
    assert result["reconciliation"]["counts"]["MISSING_EVIDENCE"] == 0
    assert result["frame_counts"]["M1"]["rejected_sweeps"] == 1
    assert result["frame_counts"]["M1"]["witnesses"] == 2
    assert result["frame_counts"]["D1"]["witnesses"] == 3
    assert not result["conflict_detected"]
    assert not result["independent_acceptance_verified"]
    assert before == inventory(root)


def test_terminal_audit_conflicting_complete_sweeps_require_review(tmp_path):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, step

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, mt5, start = args
    original = mt5.copy_rates_from_pos

    def revised(symbol, native, position, count):
        rows = original(symbol, native, position, count)
        if native == mt5.TIMEFRAME_D1 and mt5.now >= start+60:
            rows[0]["close"] = 100.5
        return rows

    mt5.copy_rates_from_pos = revised
    for i in range(3):
        mt5.now = start+60*i
        step(root, raw, sha, pr, cr, mt5)
    mt5.now = start+180
    step(root, raw, sha, pr, cr, mt5)
    before = inventory(root)
    result = audit_fixture(args)
    assert result["reconciliation"]["counts"]["COMPLETE_ARTIFACT"] == 3
    assert result["all_slots_complete_artifacts"]
    assert result["status"] == "TERMINAL_REVIEW_REQUIRED"
    assert result["conflict_detected"]
    assert result["frame_counts"]["D1"]["unique_origins"] == 1
    assert result["frame_counts"]["D1"]["conflicted_origins"] == 1
    assert result["frame_counts"]["D1"]["witnesses"] == 3
    assert result["frame_counts"]["D1"]["fresh_witnesses"] == 3
    assert not result["independent_acceptance_verified"]
    assert not result["new_order_authorized"]
    assert before == inventory(root)


def inspect_fixture(args, confirmed=True):
    root, raw, sha, pr, cr, _, _ = args
    return operator.inspect_interruption(root, raw, sha, pr, cr,
                                         confirm_stopped_copy=confirmed)


def test_interruption_inspection_preserves_gap_lock_and_attempt(tmp_path):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, step
    from scripts import agent_native_mtf_runtime as runtime

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, mt5, start = args
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    runtime.advance_clock(root, sha, start+120)
    attempt, _, _ = runtime.paths(root, 3)
    runtime.put(attempt, {"schema": 1, "plan_sha256": sha, "slot": 3,
                          "attempted_at_utc": start+120})
    (root/".runtime.lock").write_text("retained crash marker")
    before = inventory(root)
    result = inspect_fixture(args)
    assert result["verified_triplets"] == 1
    assert result["absent_slots"] == [2]
    assert result["interrupted_slots"][0]["slot"] == 3
    assert result["retained_lock_present"]
    assert result["reconciliation"]["counts"]["MISSING_EVIDENCE"] == 1
    assert result["reconciliation"]["counts"]["OPEN_WINDOW"] == 1
    assert result["as_of_utc"] == start+120
    assert not result["resume_authorized"] and not result["training_authorized"]
    assert result == inspect_fixture(args)
    assert before == inventory(root)


def test_interruption_inspection_orphan_artifact_not_adopted(tmp_path):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, step

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, mt5, start = args
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    (root/"slot-001.receipt.json").unlink()
    before = inventory(root)
    result = inspect_fixture(args)
    assert result["verified_triplets"] == 0
    assert result["ledger_report_sha256"] is None
    assert result["interrupted_slots"][0]["missing"] == ["slot-001.receipt.json"]
    assert not result["resume_authorized"]
    assert before == inventory(root)


def test_interruption_inspection_rejects_tampered_complete_triplet(tmp_path):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, step

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, mt5, start = args
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    path = root/"slot-001.artifact.json"
    path.write_bytes(path.read_bytes()+b" ")
    before = inventory(root)
    with pytest.raises(ValueError, match="byte length mismatch"):
        inspect_fixture(args)
    assert before == inventory(root)


def test_interruption_inspection_requires_explicit_copy_confirmation(tmp_path):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup

    args = runtime_setup(tmp_path)
    before = inventory(args[0])
    with pytest.raises(ValueError, match="stopped-copy confirmation"):
        inspect_fixture(args, confirmed=False)
    assert before == inventory(args[0])


def test_interruption_inspection_unexpected_file_fails_closed(tmp_path):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup

    args = runtime_setup(tmp_path)
    (args[0]/"unknown.tmp").write_bytes(b"interrupted")
    before = inventory(args[0])
    with pytest.raises(ValueError, match="unexpected retained runtime entry"):
        inspect_fixture(args)
    assert before == inventory(args[0])


def test_interruption_inspection_detects_inventory_change(tmp_path, monkeypatch):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup

    args = runtime_setup(tmp_path)
    original = operator.campaign.reconcile

    def changed(*a):
        result = original(*a)
        (args[0]/".runtime.lock").write_text("changed during inspection")
        return result

    monkeypatch.setattr(operator.campaign, "reconcile", changed)
    with pytest.raises(ValueError, match="inventory changed"):
        inspect_fixture(args)
    assert (args[0]/".runtime.lock").read_text() == "changed during inspection"


def test_interruption_inspection_cli_no_prompt(tmp_path):
    p, args = arguments(tmp_path)
    root = tmp_path/"runtime"
    operator.execute(operator.parser().parse_args(args+["init", "--runtime", str(root)]),
                     clock=lambda: p["start_utc"]-1)

    def forbidden(_):
        pytest.fail("must not prompt")

    result = operator.execute(operator.parser().parse_args(args+[
        "inspect-interruption", "--runtime", str(root), "--confirm-stopped-copy"]),
        prompt=forbidden)
    assert result["verified_triplets"] == 0
    assert not result["resume_authorized"]
    assert result["status"] == "INTERRUPTION_REVIEW_REQUIRED"


@pytest.mark.parametrize("route", [
    "legacy-r1-session", "legacy-d1-orchestrator", "legacy-acquisition-runtime",
])
def test_legacy_and_native_share_windows_marker(tmp_path, monkeypatch, route):
    monkeypatch.setattr(operator, "is_windows", lambda: True)
    monkeypatch.setattr(operator, "lease_directory", lambda: tmp_path)
    marker = tmp_path/"native-mtf-campaign.lock"
    with operator.operator_lease(tmp_path, "a"*64):
        with pytest.raises(FileExistsError):
            with operator.legacy_cli_lease(route):
                pytest.fail("legacy admitted during native campaign")
        assert marker.read_text().strip() == "a"*64
    with operator.legacy_cli_lease(route):
        assert marker.read_text().strip() == route
        with pytest.raises(FileExistsError):
            with operator.operator_lease(tmp_path, "b"*64):
                pytest.fail("native admitted during legacy campaign")
    assert not marker.exists()


def test_legacy_marker_retained_on_abnormal_exit(tmp_path, monkeypatch):
    monkeypatch.setattr(operator, "is_windows", lambda: True)
    monkeypatch.setattr(operator, "lease_directory", lambda: tmp_path)
    with pytest.raises(KeyboardInterrupt):
        with operator.legacy_cli_lease("legacy-r1-session"):
            raise KeyboardInterrupt
    assert (tmp_path/"native-mtf-campaign.lock").read_text().strip() == "legacy-r1-session"
    with pytest.raises(FileExistsError):
        with operator.legacy_cli_lease("legacy-d1-orchestrator"):
            pytest.fail("stale marker must not be bypassed")


def test_legacy_non_windows_unchanged_and_unknown_route_rejected(monkeypatch):
    monkeypatch.setattr(operator, "is_windows", lambda: False)
    monkeypatch.setattr(operator, "lease_directory", lambda: pytest.fail("unexpected Windows lease"))
    with operator.legacy_cli_lease("legacy-r1-session"):
        pass
    with pytest.raises(ValueError, match="unknown cooperative"):
        with operator.legacy_cli_lease("training"):
            pytest.fail("unknown route")


@pytest.mark.parametrize("route", ["r1", "d1", "runtime"])
def test_legacy_run_cli_checks_lease_before_runner(tmp_path, monkeypatch, route):
    from scripts import agent_capture_session as r1
    from scripts import agent_capture_orchestrator as d1
    from scripts import agent_acquisition_runtime as acquisition

    monkeypatch.setattr(operator, "is_windows", lambda: True)
    monkeypatch.setattr(operator, "lease_directory", lambda: tmp_path)
    monkeypatch.setattr(r1, "run", lambda *a: pytest.fail("unexpected R1 run"))
    monkeypatch.setattr(d1, "run", lambda *a: pytest.fail("unexpected D1 run"))
    common = ["--login", "123", "--terminal", "terminal64.exe", "--acknowledge-read-only"]
    if route == "r1":
        module, args = r1, ["--db", "unused.sqlite", "run"] + common
    elif route == "d1":
        module, args = d1, ["--directory", "unused", "run", "--expected-plan-sha256", "a"*64] + common
    else:
        module, args = acquisition, ["run", "--campaign", "unused", "--expected-plan-sha256", "a"*64] + common
    monkeypatch.setattr("sys.argv", ["gtx"] + args)
    with operator.operator_lease(tmp_path, "b"*64):
        with pytest.raises(SystemExit) as exc:
            module.main()
        assert exc.value.code == 2
        assert (tmp_path/"native-mtf-campaign.lock").read_text().strip() == "b"*64


def test_shared_marker_blocks_an_actual_child_process(tmp_path):
    """Cross-process exclusive creation, offline on the CI filesystem."""
    import subprocess
    import sys

    code = (
        "from pathlib import Path; import sys; "
        "from scripts import agent_native_mtf_operator as op; "
        "op.is_windows = lambda: True; "
        "op.lease_directory = lambda: Path(sys.argv[1]); "
        "exec('try:\\n with op.legacy_cli_lease(\"legacy-r1-session\"):\\n  pass\\n"
        "except FileExistsError:\\n sys.exit(23)')"
    )
    marker = tmp_path/"native-mtf-campaign.lock"
    with operator.operator_lease(tmp_path, "a"*64):
        child = subprocess.run([sys.executable, "-c", code, str(tmp_path)],
                               capture_output=True, timeout=30, check=False)
        assert child.returncode == 23, child.stderr
        assert marker.read_text().strip() == "a"*64
    child = subprocess.run([sys.executable, "-c", code, str(tmp_path)],
                           capture_output=True, timeout=30, check=False)
    assert child.returncode == 0, child.stderr
    assert not marker.exists()


@pytest.mark.skipif(not operator.is_windows(), reason="actual Windows lease path required")
@pytest.mark.parametrize("route", [
    "legacy-r1-session", "legacy-d1-orchestrator", "legacy-acquisition-runtime",
])
def test_windows_native_lease_mutual_exclusion(tmp_path, monkeypatch, route):
    """Exercise actual Windows route selection and cross-process file creation."""
    import subprocess
    import sys

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    root = operator.lease_directory()
    assert root == tmp_path/"GoldenTradeX"
    marker = root/"native-mtf-campaign.lock"
    code = """
import sys
from scripts import agent_native_mtf_operator as op
assert op.is_windows()
try:
    if sys.argv[1] == "native":
        with op.operator_lease(op.lease_directory(), "b"*64):
            pass
    else:
        with op.legacy_cli_lease(sys.argv[1]):
            pass
except FileExistsError:
    sys.exit(23)
"""

    def child(mode):
        return subprocess.run([sys.executable, "-c", code, mode],
                              capture_output=True, timeout=30, check=False)

    with operator.operator_lease(root, "a"*64):
        result = child(route)
        assert result.returncode == 23, result.stderr
        assert marker.read_text().strip() == "a"*64
    with operator.legacy_cli_lease(route):
        result = child("native")
        assert result.returncode == 23, result.stderr
        assert marker.read_text().strip() == route
    assert not marker.exists()
    result = child(route)
    assert result.returncode == 0, result.stderr
    assert not marker.exists()


@pytest.mark.skipif(not operator.is_windows(), reason="actual Windows lease path required")
def test_windows_native_lease_abrupt_child_exit(tmp_path, monkeypatch):
    """An abrupt exit must retain the marker in an isolated fixture directory."""
    import subprocess
    import sys

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    root = operator.lease_directory()
    code = """
import os
from scripts import agent_native_mtf_operator as op
assert op.is_windows()
with op.legacy_cli_lease("legacy-r1-session"):
    os._exit(23)
"""
    result = subprocess.run([sys.executable, "-c", code],
                            capture_output=True, timeout=30, check=False)
    assert result.returncode == 23, result.stderr
    marker = root/"native-mtf-campaign.lock"
    assert marker.read_text().strip() == "legacy-r1-session"
    with pytest.raises(FileExistsError):
        with operator.operator_lease(root, "a"*64):
            pytest.fail("unexpected acquisition after abrupt exit")
    assert marker.read_text().strip() == "legacy-r1-session"


@pytest.mark.parametrize("kind,expected,exit_code", [
    ("typed","PARENT_TIMEOUT",2), ("generic","OPERATOR_REJECTED",2),
    ("interrupt","OPERATOR_INTERRUPTED",130),
])
def test_cli_failure_record_is_bounded_and_redacted(tmp_path, monkeypatch, capsys,
                                                    kind, expected, exit_code):
    import json

    _, args = arguments(tmp_path)
    def fail(_):
        if kind == "typed":
            raise operator.worker.DiagnosticError("PARENT_TIMEOUT")
        if kind == "interrupt":
            raise KeyboardInterrupt("PRIVATE")
        raise ValueError("PRIVATE account and path")
    monkeypatch.setattr(operator, "execute", fail)
    assert operator.main(args+["preflight"]) == exit_code
    captured = capsys.readouterr()
    assert not captured.out
    assert "PRIVATE" not in captured.err and len(captured.err) < 1024
    record = json.loads(captured.err)
    assert record["code"] == expected
    assert record["status"] == "OPERATOR_REVIEW_REQUIRED"
    assert all(record[k] is False for k in ("root_cause_verified", "retry_authorized",
                                            "acquisition_authorized", "training_authorized",
                                            "new_order_authorized"))


@pytest.mark.parametrize("error_type", [RuntimeError, KeyError, AttributeError])
def test_unexpected_cli_failure_redacts_and_retains_lease(tmp_path, monkeypatch, capsys, error_type):
    import json

    _, args = arguments(tmp_path)
    marker = tmp_path/"native-mtf-campaign.lock"
    calls = []

    def fail(_):
        calls.append(1)
        with operator.operator_lease(tmp_path, "a"*64):
            raise error_type("PRIVATE account path")

    monkeypatch.setattr(operator, "execute", fail)
    assert operator.main(args+["preflight"]) == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert "PRIVATE" not in captured.err and "Traceback" not in captured.err
    assert len(captured.err) < 1024
    assert json.loads(captured.err) == operator.worker.failure_record("OPERATOR_UNEXPECTED")
    assert calls == [1]
    assert marker.read_text().strip() == "a"*64


def r0_inputs(tmp_path):
    from scripts import agent_native_mtf_campaign as campaign
    from tests.test_agent_native_mtf_campaign import prepare_fixture

    pr, cr, options = prepare_fixture(slot_count=3)
    raw, report = campaign.prepare_plan(pr, cr, **options)
    paths = [tmp_path/name for name in ("plan.json", "profile.json", "calendar.json")]
    for path, data in zip(paths, (raw, pr, cr)):
        path.write_bytes(data)
    argv = ["--plan", str(paths[0]), "--plan-sha256", report["plan_sha256"],
            "--profile", str(paths[1]), "--calendar", str(paths[2]),
            "review-preregistration",
            "--profile-sha256", options["expected_profile_sha256"],
            "--calendar-sha256", options["expected_calendar_sha256"]]
    return paths, argv, options


def test_r0_review_offline_reproducible_and_no_authority(tmp_path, monkeypatch):
    from scripts import agent_timeframe_registry as tf

    paths, argv, options = r0_inputs(tmp_path)
    before = inventory(tmp_path)

    def forbidden(*args, **kwargs):
        pytest.fail("R0 must not acquire a lease, connect, initialize or prompt")

    monkeypatch.setattr(operator, "lease_directory", forbidden)
    monkeypatch.setattr(operator.worker, "collect", forbidden)
    monkeypatch.setattr(operator.runtime, "initialize", forbidden)
    def clock():
        return options["declared_at_utc"]

    args = operator.parser().parse_args(argv)
    result = operator.execute(args, clock=clock, prompt=forbidden)
    assert result["status"] == "R0_OFFLINE_REVIEW_REQUIRED"
    assert result["seconds_until_start"] == 1
    assert result["slot_count"] == 3
    assert result["maximum_frame_witnesses"] == 21
    assert result["plan_sha256"] == tf.digest(paths[0].read_bytes())
    assert result["profile_sha256"] == tf.digest(paths[1].read_bytes())
    assert result["calendar_sha256"] == tf.digest(paths[2].read_bytes())
    assert not any(value for key, value in result.items()
                   if key.endswith(("_verified", "_authorized", "_accepted"))
                   or key == "terminal_connected")
    assert result == operator.execute(args, clock=clock, prompt=forbidden)
    assert result["report_sha256"] == tf.digest(tf.encoded(
        {k: v for k, v in result.items() if k != "report_sha256"}))
    assert before == inventory(tmp_path)


@pytest.mark.parametrize("when", ["before_declaration", "at_start", "after_start"])
def test_r0_review_rejects_invalid_review_time(tmp_path, when):
    _, argv, options = r0_inputs(tmp_path)
    now = {"before_declaration": options["declared_at_utc"]-1,
           "at_start": options["start_utc"],
           "after_start": options["start_utc"]+60}[when]
    before = inventory(tmp_path)
    with pytest.raises(ValueError, match="R0 review must"):
        operator.execute(operator.parser().parse_args(argv), clock=lambda: now)
    assert before == inventory(tmp_path)


@pytest.mark.parametrize("flag", ["--profile-sha256", "--calendar-sha256"])
def test_r0_review_rejects_wrong_independent_pin(tmp_path, flag):
    _, argv, options = r0_inputs(tmp_path)
    argv[argv.index(flag)+1] = "f"*64
    before = inventory(tmp_path)
    with pytest.raises(ValueError):
        operator.execute(operator.parser().parse_args(argv),
                         clock=lambda: options["declared_at_utc"])
    assert before == inventory(tmp_path)


@pytest.mark.parametrize("change", ["expired", "noncanonical"])
def test_r0_review_rejects_repinned_invalid_plan(tmp_path, change):
    import json
    from scripts import agent_timeframe_registry as tf

    paths, argv, options = r0_inputs(tmp_path)
    p = json.loads(paths[0].read_bytes())
    if change == "expired":
        schedule = json.loads(paths[2].read_bytes())
        p["start_utc"] = schedule["coverage_end_utc"]//60*60+10
        p["declared_at_utc"] = p["start_utc"]-1
    raw = tf.encoded(p) if change == "expired" else tf.encoded(p)+b" "
    paths[0].write_bytes(raw)
    argv[argv.index("--plan-sha256")+1] = tf.digest(raw)
    before = inventory(tmp_path)
    # Legacy preflight remains a structural inspection, not R0 acceptance.
    legacy = argv[:8]+["preflight"]
    assert operator.execute(operator.parser().parse_args(legacy))["status"] == "OFFLINE_PLAN_VALID"
    with pytest.raises(ValueError, match="does not cover|canonical"):
        operator.execute(operator.parser().parse_args(argv),
                         clock=lambda: p["declared_at_utc"])
    assert before == inventory(tmp_path)


@pytest.mark.parametrize("complete_temp", [False, True])
def test_interruption_inspection_retains_uncommitted_clock_bytes(tmp_path, complete_temp):
    from scripts import agent_native_mtf_runtime as runtime
    from scripts import agent_timeframe_registry as tf
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, step

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, mt5, start = args
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    temp = root/".clock-abcdefgh.tmp"
    temp.write_bytes(tf.encoded(runtime.clock_record(sha, start+180)) if complete_temp else b"")
    before = inventory(root)
    calls = list(mt5.calls)
    report = inspect_fixture(args)
    assert report["verified_triplets"] == 1
    assert report["as_of_utc"] == start
    assert report["reconciliation"]["counts"]["NOT_DUE"] == 2
    assert report["interrupted_clock_publication"] == {
        "file": temp.name, "status": "UNCOMMITTED_BYTES_ONLY", "checkpoint_adopted": False}
    assert report["inventory"][temp.name]["sha256"] == tf.digest(before[temp.name])
    assert report["inventory"][temp.name]["bytes"] == len(before[temp.name])
    assert not report["resume_authorized"]
    assert report == inspect_fixture(args)
    mt5.now = start+60
    with pytest.raises(ValueError, match="unexpected runtime file"):
        step(root, raw, sha, pr, cr, mt5)
    assert inventory(root) == before and mt5.calls == calls


@pytest.mark.parametrize("case", ["multiple", "oversize", "directory", "wrong_name"])
def test_interruption_inspection_bounds_clock_temp_exception(tmp_path, case):
    from scripts import agent_native_mtf_runtime as runtime
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup

    args = runtime_setup(tmp_path)
    root = args[0]
    temp = root/".clock-abcdefgh.tmp"
    if case == "multiple":
        temp.write_bytes(b"")
        (root/".clock-ijklmnop.tmp").write_bytes(b"")
    elif case == "oversize":
        temp.write_bytes(b"x"*(runtime.MAX_RECORD_BYTES+1))
    elif case == "directory":
        temp.mkdir()
    else:
        (root/".clock-invalid-name.tmp").write_bytes(b"")
    with pytest.raises(ValueError, match="unexpected retained|byte budget|missing or invalid"):
        inspect_fixture(args)
    assert len(list(root.glob(".clock-*"))) == (2 if case == "multiple" else 1)


def test_interruption_inspection_detects_clock_temp_change(tmp_path, monkeypatch):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup

    args = runtime_setup(tmp_path)
    temp = args[0]/".clock-abcdefgh.tmp"
    temp.write_bytes(b"before")
    original = operator.campaign.reconcile

    def changed(*a):
        result = original(*a)
        temp.write_bytes(b"after")
        return result

    monkeypatch.setattr(operator.campaign, "reconcile", changed)
    with pytest.raises(ValueError, match="inventory changed"):
        inspect_fixture(args)
    assert temp.read_bytes() == b"after"

def local_resilience_xml():
    from xml.etree import ElementTree as ET

    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", tests="15", failures="0", errors="0", skipped="0")
    for module, names in operator.LOCAL_RESILIENCE_CASES.items():
        for name in names:
            ET.SubElement(suite, "testcase", classname=module, name=name)
    return root


def review_local_fixture(root, **overrides):
    from xml.etree import ElementTree as ET
    from scripts import agent_timeframe_registry as tf

    raw = ET.tostring(root, encoding="utf-8")
    options = {"expected_sha256": tf.digest(raw),
               "checkout_revision": operator.LOCAL_RESILIENCE_BASE}
    options.update(overrides)
    return operator.review_local_resilience_report(raw, **options)


def test_review_local_resilience_exact_inventory_is_not_acceptance():
    from scripts import agent_timeframe_registry as tf

    root = local_resilience_xml()
    report = review_local_fixture(root)
    assert report["expected_cases"] == report["reported_passing_cases"] == 15
    assert report["reported_cases_by_group"] == {"R1": 4, "R2_R3": 11}
    assert report["case_inventory_matches"]
    assert report["status"] == "TEST_REPORT_STRUCTURE_REVIEW_REQUIRED"
    assert not any(report[k] for k in (
        "execution_provenance_verified", "operator_process_exit_verified",
        "windows_host_verified", "independent_acceptance_verified",
        "runtime_continuity_verified", "training_authorized",
        "acquisition_authorized", "new_order_authorized"))
    assert report == review_local_fixture(root)
    pin = report.pop("report_sha256")
    assert pin == tf.digest(tf.encoded(report))


@pytest.mark.parametrize("change", ["wrong_case", "duplicate", "missing", "failure",
                                     "error", "skipped", "counts", "extra_suite",
                                     "wrong_revision", "wrong_pin"])
def test_review_local_resilience_rejects_false_positive_inventory(change):
    from xml.etree import ElementTree as ET

    root = local_resilience_xml()
    suite = root[0]
    options = {}
    if change == "wrong_case":
        suite[0].set("name", "test_unrelated")
    elif change == "duplicate":
        suite[0].attrib.update(suite[1].attrib)
    elif change == "missing":
        suite.remove(suite[0])
    elif change in ("failure", "error", "skipped"):
        ET.SubElement(suite[0], change)
    elif change == "counts":
        suite.set("tests", "14")
    elif change == "extra_suite":
        ET.SubElement(root, "testsuite")
    elif change == "wrong_revision":
        options["checkout_revision"] = "f"*40
    else:
        options["expected_sha256"] = "f"*64
    with pytest.raises(ValueError):
        review_local_fixture(root, **options)


@pytest.mark.parametrize("raw", [
    b'<!DOCTYPE testsuites [<!ENTITY x "test">]><testsuites/>',
    b"<testsuites>",
    b"\xff",
    b"x"*(256*1024+1),
])
def test_review_local_resilience_rejects_unsafe_or_invalid_xml(raw):
    from scripts import agent_timeframe_registry as tf

    with pytest.raises(ValueError):
        operator.review_local_resilience_report(
            raw, tf.digest(raw), checkout_revision=operator.LOCAL_RESILIENCE_BASE)

def test_review_local_resilience_accepts_leaf_pytest_metadata():
    from xml.etree import ElementTree as ET

    root = local_resilience_xml()
    suite = root[0]
    case = suite[0]
    for owner in (suite, case):
        props = ET.SubElement(owner, "properties")
        ET.SubElement(props, "property", name="example", value="value")
    ET.SubElement(case, "system-out").text = "Captured stdout"
    ET.SubElement(case, "system-err").text = "Captured stderr"
    assert review_local_fixture(root)["reported_passing_cases"] == 15


@pytest.mark.parametrize("location,tag", [
    ("suite_properties", "testcase"),
    ("suite_properties", "failure"),
    ("case_properties", "skipped"),
    ("case_properties", "testsuite"),
    ("suite_property", "error"),
    ("case_property", "testcase"),
    ("system-out", "failure"),
    ("system-err", "testcase"),
])
def test_review_local_resilience_rejects_hidden_test_metadata(location, tag):
    from xml.etree import ElementTree as ET

    root = local_resilience_xml()
    suite = root[0]
    case = suite[0]
    if location.startswith(("suite_", "case_")):
        owner = suite if location.startswith("suite_") else case
        parent = ET.SubElement(owner, "properties")
        if location.endswith("_property"):
            parent = ET.SubElement(parent, "property", name="example", value="value")
    else:
        parent = ET.SubElement(case, location)
    hidden = ET.SubElement(parent, tag)
    if tag == "testcase":
        hidden.set("classname", "hidden")
        hidden.set("name", "test_unreported")
        ET.SubElement(hidden, "failure")
    with pytest.raises(ValueError, match="nested"):
        review_local_fixture(root)

@pytest.mark.parametrize("lead", [61, 324])
@pytest.mark.parametrize("existing_marker", [False, True])
def test_premature_run_rejected_before_runtime_prompt_and_lease(tmp_path, monkeypatch,
                                                        lead, existing_marker):
    p, argv = arguments(tmp_path)
    root = tmp_path/"runtime"
    marker = tmp_path/"native-mtf-campaign.lock"
    if existing_marker:
        marker.write_bytes(b"retained original marker")
    monkeypatch.setattr(operator, "is_windows", lambda: True)

    def forbidden(*a, **kw):
        pytest.fail("premature run must not inspect runtime, prompt or acquire lease")

    monkeypatch.setattr(operator, "status", forbidden)
    monkeypatch.setattr(operator, "lease_directory", forbidden)
    monkeypatch.setattr(operator.worker, "terminal_path", forbidden)
    monkeypatch.setattr(operator.runtime, "run_foreground", forbidden)
    args = operator.parser().parse_args(argv+[
        "run", "--runtime", str(root), "--terminal", "terminal64.exe",
        "--clock-reference", "BTCUSD", "--confirm-dedicated-demo"])
    with pytest.raises(operator.worker.DiagnosticError) as error:
        operator.execute(args, clock=lambda: p["start_utc"]-lead, prompt=forbidden)
    assert error.value.code == "OPERATOR_START_TOO_EARLY"
    assert not root.exists()
    if existing_marker:
        assert marker.read_bytes() == b"retained original marker"
    else:
        assert not marker.exists()


@pytest.mark.parametrize("second_lead", [60, 61])
def test_launch_window_rechecked_after_identity_prompt(tmp_path, monkeypatch, second_lead):
    p, argv = arguments(tmp_path)
    root = tmp_path/"runtime"
    marker = tmp_path/"native-mtf-campaign.lock"
    args = operator.parser().parse_args(argv+[
        "run", "--runtime", str(root), "--terminal", "terminal64.exe",
        "--clock-reference", "BTCUSD", "--confirm-dedicated-demo"])
    _, _, _, _, profile = operator.inputs(args)
    calls = []
    monkeypatch.setattr(operator, "is_windows", lambda: True)
    monkeypatch.setattr(operator, "status", lambda *a: calls.append("status"))
    monkeypatch.setattr(operator.worker, "terminal_path", lambda path: path)
    monkeypatch.setattr(operator.capture, "account_binding",
                        lambda server, login: profile["source"]["account_binding_sha256"])
    monkeypatch.setattr(operator, "lease_directory", lambda: tmp_path)

    def fake_run(*a, **kw):
        assert marker.exists()
        calls.append("run")
        return {"status": "SYNTHETIC_ONLY"}

    monkeypatch.setattr(operator.runtime, "run_foreground", fake_run)
    times = iter([p["start_utc"]-60, p["start_utc"]-second_lead])
    if second_lead == 61:
        with pytest.raises(operator.worker.DiagnosticError) as error:
            operator.execute(args, clock=lambda: next(times), prompt=lambda _: "123")
        assert error.value.code == "OPERATOR_START_TOO_EARLY"
        assert calls == ["status"]
    else:
        result = operator.execute(args, clock=lambda: next(times), prompt=lambda _: "123")
        assert result == {"status": "SYNTHETIC_ONLY"}
        assert calls == ["status", "run"]
    assert not marker.exists()


def test_premature_launch_diagnostic_does_not_authorize_retry():
    report = operator.worker.failure_record("OPERATOR_START_TOO_EARLY")
    assert report["code"] == "OPERATOR_START_TOO_EARLY"
    assert report["status"] == "OPERATOR_REVIEW_REQUIRED"
    assert not any(report[k] for k in ("root_cause_verified", "retry_authorized",
                                     "acquisition_authorized", "training_authorized",
                                     "new_order_authorized"))

def local_regression_xml():
    from xml.etree import ElementTree as ET

    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", tests="41", failures="0", errors="0", skipped="0")
    for module, names in operator.LOCAL_REGRESSION_CASES.items():
        for name in names:
            ET.SubElement(suite, "testcase", classname=module, name=name)
    return root


def review_regression_fixture(root, **overrides):
    from xml.etree import ElementTree as ET
    from scripts import agent_timeframe_registry as tf

    raw = ET.tostring(root, encoding="utf-8")
    options = dict(expected_sha256=tf.digest(raw),
                   checkout_revision=operator.LOCAL_REGRESSION_BASE,
                   expected_marker_sha256="a"*64,
                   marker_before_sha256="a"*64, marker_after_sha256="a"*64)
    options.update(overrides)
    return operator.review_local_regression_report(raw, **options)


def test_review_41_local_regression_inventory_not_operational_acceptance():
    from scripts import agent_timeframe_registry as tf

    root = local_regression_xml()
    report = review_regression_fixture(root)
    assert report["expected_cases"] == report["reported_passing_cases"] == 41
    assert report["reported_cases_by_group"] == {
        "launch_guard": 7, "report_integrity": 24, "campaign_pair": 10}
    assert report["case_inventory_matches"] and report["declared_marker_digests_match"]
    assert not any(report[k] for k in (
        "original_marker_observed", "execution_provenance_verified",
        "operator_process_exit_verified", "windows_host_verified",
        "independent_acceptance_verified", "runtime_continuity_verified",
        "marker_release_authorized", "resume_authorized", "training_authorized",
        "acquisition_authorized", "new_order_authorized"))
    assert report == review_regression_fixture(root)
    pin = report.pop("report_sha256")
    assert pin == tf.digest(tf.encoded(report))


@pytest.mark.parametrize("change", [
    "wrong_revision", "wrong_report_pin", "wrong_before", "wrong_after",
    "same_wrong_marker", "invalid_marker_pin", "duplicate", "wrong_module",
    "missing", "hidden_failure", "skip",
])
def test_review_41_local_regression_rejects_invalid_claims(change):
    from xml.etree import ElementTree as ET

    root = local_regression_xml()
    suite = root[0]
    options = {}
    if change == "wrong_revision":
        options["checkout_revision"] = operator.LOCAL_RESILIENCE_BASE
    elif change == "wrong_report_pin":
        options["expected_sha256"] = "f"*64
    elif change == "wrong_before":
        options["marker_before_sha256"] = "b"*64
    elif change == "wrong_after":
        options["marker_after_sha256"] = "b"*64
    elif change == "same_wrong_marker":
        options.update(marker_before_sha256="b"*64, marker_after_sha256="b"*64)
    elif change == "invalid_marker_pin":
        options["expected_marker_sha256"] = "not a digest"
    elif change == "duplicate":
        suite[0].attrib.update(suite[1].attrib)
    elif change == "wrong_module":
        suite[0].set("classname", "wrong")
    elif change == "missing":
        suite.remove(suite[0])
    elif change == "hidden_failure":
        ET.SubElement(ET.SubElement(suite[0], "system-out"), "failure")
    else:
        ET.SubElement(suite[0], "skipped")
    with pytest.raises(ValueError):
        review_regression_fixture(root, **options)


def test_review_41_local_regression_does_not_replace_15_case_contract():
    with pytest.raises(ValueError, match="totals"):
        review_regression_fixture(local_resilience_xml())
    with pytest.raises(ValueError, match="totals"):
        review_local_fixture(local_regression_xml())
    assert review_local_fixture(local_resilience_xml())["reported_passing_cases"] == 15

def test_review_41_local_regression_exact_expanded_parameter_alias():
    from xml.etree import ElementTree as ET

    root = local_regression_xml()
    suite = root[0]
    case = next(c for c in suite if c.get("name", "").endswith("[raw3]"))
    prefix = case.get("name").removesuffix("raw3]")
    case.set("name", prefix+"x"*(256*1024+1)+"]")
    assert review_regression_fixture(root)["reported_passing_cases"] == 41
    # A different expanded payload must never be silently normalized.
    case.set("name", prefix+"x"*(256*1024)+"]")
    with pytest.raises(ValueError, match="identity"):
        review_regression_fixture(root)
    case.set("name", prefix+"x"*(256*1024+1)+"]")
    suite.append(ET.Element("testcase", classname=case.get("classname"), name=prefix+"raw3]"))
    with pytest.raises(ValueError, match="duplicate"):
        review_regression_fixture(root)


def test_review_41_local_regression_has_separate_bounded_budget():
    from scripts import agent_timeframe_registry as tf

    raw = b"x"*(512*1024+1)
    with pytest.raises(ValueError, match="byte budget"):
        operator.review_local_regression_report(
            raw, tf.digest(raw), checkout_revision=operator.LOCAL_REGRESSION_BASE,
            expected_marker_sha256="a"*64, marker_before_sha256="a"*64,
            marker_after_sha256="a"*64)


def test_review_41_local_regression_actual_pytest_xml(tmp_path):
    """Run the original selection using installed pytest, not our inventory fixture."""
    import os
    from pathlib import Path
    import subprocess
    import sys
    from scripts import agent_timeframe_registry as tf

    root = Path(__file__).resolve().parents[1]
    xml = tmp_path/"actual.xml"
    appdata = tmp_path/"isolated-appdata"
    appdata.mkdir()
    env = dict(os.environ, LOCALAPPDATA=str(appdata))
    env.pop("PYTEST_ADDOPTS", None)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_agent_native_mtf_operator.py",
         "tests/test_agent_native_mtf_campaign.py", "-o", "addopts=",
         "-k", "premature_run_rejected or launch_window_rechecked or "
         "premature_launch_diagnostic or review_local_resilience or test_campaign_pair_",
         "--basetemp", str(tmp_path/"fixtures"), "--junitxml", str(xml), "-q"],
        cwd=root, env=env, capture_output=True, timeout=120, check=False)
    assert result.returncode == 0
    raw = xml.read_bytes()
    report = operator.review_local_regression_report(
        raw, tf.digest(raw), checkout_revision=operator.LOCAL_REGRESSION_BASE,
        expected_marker_sha256="a"*64, marker_before_sha256="a"*64,
        marker_after_sha256="a"*64)
    assert report["reported_passing_cases"] == 41

def stopped_incident_fixture(tmp_path, transport="utf-8"):
    from scripts import agent_timeframe_registry as tf
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, _, _ = args
    report = inspect_fixture(args)
    report_raw = tf.encoded(report).decode("utf-8").encode(transport)
    marker = (sha+"\r\n").encode("ascii")
    options = dict(report_raw=report_raw, expected_report_sha256=tf.digest(report_raw),
                   marker_raw=marker, expected_marker_sha256=tf.digest(marker),
                   confirm_stopped_copy=True)
    return (root, raw, sha, pr, cr), options


@pytest.mark.parametrize("transport", ["utf-8", "utf-8-sig", "utf-16"])
def test_stopped_incident_crosscheck_retains_original_bytes(tmp_path, transport):
    from scripts import agent_timeframe_registry as tf

    args, options = stopped_incident_fixture(tmp_path, transport)
    before = inventory(args[0])
    result = operator.review_stopped_incident(*args, **options)
    assert result["stopped_copy_report_matches"]
    assert result["retained_report_sha256"] == options["expected_report_sha256"]
    assert result["preserved_marker_sha256"] == options["expected_marker_sha256"]
    assert result["verified_triplets"] == 0
    assert result["status"] == "STOPPED_COPY_MATCH_REVIEW_REQUIRED"
    assert not any(result[k] for k in (
        "original_runtime_verified", "live_marker_observed", "operator_process_exit_verified",
        "independent_acceptance_verified", "marker_release_authorized", "resume_authorized",
        "training_authorized", "acquisition_authorized", "new_order_authorized"))
    assert before == inventory(args[0])
    assert result == operator.review_stopped_incident(*args, **options)
    pin = result.pop("report_sha256")
    assert pin == tf.digest(tf.encoded(result))


@pytest.mark.parametrize("change", [
    "wrong_marker_pin", "wrong_plan_marker", "wrong_report_pin", "modified_report",
    "boolean_as_integer", "duplicate_key", "invalid_encoding", "overbudget", "unconfirmed",
    "changed_copy",
])
def test_stopped_incident_crosscheck_rejects_discrepancy(tmp_path, change):
    import json
    from scripts import agent_timeframe_registry as tf

    args, options = stopped_incident_fixture(tmp_path)
    raw = options["report_raw"]
    if change == "wrong_marker_pin":
        options["expected_marker_sha256"] = "f"*64
    elif change == "wrong_plan_marker":
        marker = b"f"*64+b"\n"
        options.update(marker_raw=marker, expected_marker_sha256=tf.digest(marker))
    elif change == "wrong_report_pin":
        options["expected_report_sha256"] = "f"*64
    elif change in ("modified_report", "boolean_as_integer"):
        report = json.loads(raw)
        report["resume_authorized"] = True if change == "modified_report" else 0
        report.pop("report_sha256")
        report["report_sha256"] = tf.digest(tf.encoded(report))
        raw = tf.encoded(report)
    elif change == "duplicate_key":
        raw = b'{"schema":1,'+raw[1:]
    elif change == "invalid_encoding":
        raw = b"\xff"
    elif change == "overbudget":
        raw = b"x"*(operator.MAX_INTERRUPTION_REPORT_BYTES+1)
    elif change == "unconfirmed":
        options["confirm_stopped_copy"] = False
    elif change == "changed_copy":
        (args[0]/".runtime.lock").write_bytes(b"new retained lock")
    if raw != options["report_raw"]:
        options.update(report_raw=raw, expected_report_sha256=tf.digest(raw))
    before = inventory(args[0])
    with pytest.raises(ValueError):
        operator.review_stopped_incident(*args, **options)
    assert before == inventory(args[0])


def restore_fixture(tmp_path):
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, step
    from scripts import agent_native_mtf_runtime as runtime

    args = runtime_setup(tmp_path)
    root, raw, sha, pr, cr, mt5, start = args
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    runtime.advance_clock(root, sha, start+120)
    attempt, _, _ = runtime.paths(root, 3)
    runtime.put(attempt, {"schema": 1, "plan_sha256": sha, "slot": 3,
                          "attempted_at_utc": start+120})
    (root/".runtime.lock").write_bytes(b"retained lock")
    result = inspect_fixture(args)
    options = dict(expected_inspection_sha256=result["report_sha256"],
                   confirm_stopped_copy=True, confirm_offline_restore=True)
    return (root, raw, sha, pr, cr), result, options


def test_restore_evidence_preserves_complete_and_partial_bytes(tmp_path):
    from scripts import agent_timeframe_registry as tf

    args, report, options = restore_fixture(tmp_path)
    source, raw, sha, pr, cr = args
    original = inventory(source)
    target = tmp_path/"restored"
    result = operator.restore_stopped_evidence(source, target, raw, sha, pr, cr, **options)
    assert result["status"] == "OFFLINE_EVIDENCE_RESTORED_REVIEW_REQUIRED"
    assert result["verified_triplets"] == 1
    assert result["interrupted_slots"][0]["slot"] == 3
    assert result["retained_lock_present"]
    assert result["restored_bytes_verified"]
    assert result["inspection_sha256"] == report["report_sha256"]
    assert original == inventory(source)
    for name, entry in report["inventory"].items():
        copied = (target/("retained-"+name)).read_bytes()
        assert copied == (source/name).read_bytes()
        assert tf.digest(copied) == entry["sha256"]
    assert (target/"restore-complete.json").read_bytes() == tf.encoded(result)
    assert not (target/"manifest.json").exists()
    assert not (target/"clock.json").exists()
    assert not (target/"slot-003.receipt.json").exists()
    assert not any(result[k] for k in (
        "operator_process_exit_verified", "independent_acceptance_verified",
        "operational_restart_verified", "marker_release_authorized",
        "resume_authorized", "training_authorized", "acquisition_authorized",
        "new_order_authorized"))
    plan = operator.campaign.parse_plan(raw, sha, pr, cr)
    with pytest.raises(ValueError):
        operator.runtime.recover(target, plan, sha, report["as_of_utc"])


@pytest.mark.parametrize("case", ["wrong_pin", "unconfirmed_copy", "unconfirmed_restore",
                                  "same", "inside", "existing", "changed_source"])
def test_restore_evidence_rejects_before_output(tmp_path, case):
    args, _, options = restore_fixture(tmp_path)
    source, raw, sha, pr, cr = args
    target = tmp_path/"restored"
    if case == "wrong_pin":
        options["expected_inspection_sha256"] = "a"*64
    elif case == "unconfirmed_copy":
        options["confirm_stopped_copy"] = False
    elif case == "unconfirmed_restore":
        options["confirm_offline_restore"] = False
    elif case == "same":
        target = source
    elif case == "inside":
        target = source/"restored"
    elif case == "existing":
        target.mkdir()
        (target/"untouched").write_bytes(b"original")
    elif case == "changed_source":
        (source/".runtime.lock").write_bytes(b"changed")
    before = inventory(source)
    with pytest.raises((ValueError, FileExistsError)):
        operator.restore_stopped_evidence(source, target, raw, sha, pr, cr, **options)
    assert before == inventory(source)
    if case == "existing":
        assert list(target.iterdir()) == [target/"untouched"]
        assert (target/"untouched").read_bytes() == b"original"
    elif case != "same":
        assert not target.exists()


@pytest.mark.parametrize("case", ["write_failure", "source_change", "target_change"])
def test_restore_evidence_failure_never_seals(tmp_path, monkeypatch, case):
    from scripts import agent_report_publication as publication

    args, _, options = restore_fixture(tmp_path)
    source, raw, sha, pr, cr = args
    target = tmp_path/"restored"
    before = inventory(source)
    original = publication.publish_bytes

    def changed(out, data, limit):
        if out.name == "inspection.json" and case == "write_failure":
            raise OSError("injected write failure")
        original(out, data, limit)
        if out.name == "inspection.json":
            if case == "source_change":
                (source/".runtime.lock").write_bytes(b"external change")
            elif case == "target_change":
                (target/"retained-clock.json").write_bytes(b"external change")

    monkeypatch.setattr(publication, "publish_bytes", changed)
    with pytest.raises((ValueError, OSError)):
        operator.restore_stopped_evidence(source, target, raw, sha, pr, cr, **options)
    assert target.is_dir()
    assert not (target/"restore-complete.json").exists()
    assert not (target/"manifest.json").exists()
    if case != "source_change":
        assert before == inventory(source)


def test_restore_evidence_cli_never_connects(tmp_path, monkeypatch):
    p, args = arguments(tmp_path)
    root = tmp_path/"runtime"
    operator.execute(operator.parser().parse_args(args+["init", "--runtime", str(root)]),
                     clock=lambda: p["start_utc"]-1)
    report = operator.execute(operator.parser().parse_args(
        args+["inspect-interruption", "--runtime", str(root), "--confirm-stopped-copy"]))

    def forbidden(*a, **kw):
        pytest.fail("offline restore must not prompt, connect or acquire lease")

    monkeypatch.setattr(operator.worker, "collect", forbidden)
    monkeypatch.setattr(operator, "operator_lease", forbidden)
    target = tmp_path/"restored"
    result = operator.execute(operator.parser().parse_args(args+[
        "restore-evidence", "--runtime", str(root), "--destination", str(target),
        "--inspection-sha256", report["report_sha256"], "--confirm-stopped-copy",
        "--confirm-offline-restore"]), prompt=forbidden, clock=forbidden)
    assert result["restored_bytes_verified"]
    assert (target/"restore-complete.json").is_file()


@pytest.mark.parametrize("interrupted_third", [False, True])
def test_r3_restoration_then_independent_synthetic_restart(tmp_path, interrupted_third):
    """Exercise the full synthetic transition, not a real marker release."""
    from scripts import agent_timeframe_registry as tf
    from scripts import agent_native_mtf_runtime as runtime
    from tests.test_agent_native_mtf_runtime import setup as runtime_setup, step
    from tests.test_agent_native_mtf_capture import FakeMT5

    source, raw, sha, pr, cr, mt5, start = runtime_setup(tmp_path)
    # This is a disposable lease directory, never LOCALAPPDATA.
    lease_root = tmp_path/"fixture-lease"
    lease_root.mkdir()
    marker = lease_root/"native-mtf-campaign.lock"
    with pytest.raises(KeyboardInterrupt):
        with operator.operator_lease(lease_root, sha):
            for i in range(2):
                mt5.now = start+i*60
                assert step(source, raw, sha, pr, cr, mt5)["status"] == "SLOT_RETAINED"
            if interrupted_third:
                runtime.advance_clock(source, sha, start+120)
                attempt, _, _ = runtime.paths(source, 3)
                runtime.put(attempt, {"schema": 1, "plan_sha256": sha, "slot": 3,
                                      "attempted_at_utc": start+120})
            raise KeyboardInterrupt
    assert len(mt5.calls) == 14
    marker_bytes = marker.read_bytes()
    source_before = inventory(source)
    report = operator.inspect_interruption(source, raw, sha, pr, cr,
                                           confirm_stopped_copy=True)
    assert report["verified_triplets"] == 2
    assert len(report["interrupted_slots"]) == int(interrupted_third)
    target = tmp_path/"offline-archive"
    restored = operator.restore_stopped_evidence(
        source, target, raw, sha, pr, cr,
        expected_inspection_sha256=report["report_sha256"],
        confirm_stopped_copy=True, confirm_offline_restore=True)
    assert restored["verified_triplets"] == 2
    assert not restored["operational_restart_verified"]
    assert not restored["resume_authorized"]
    archive_before = inventory(target)
    assert marker.read_bytes() == marker_bytes
    assert source_before == inventory(source)

    # A prospective distinct plan begins after the old plan's end.
    old_plan = operator.campaign.parse_plan(raw, sha, pr, cr)
    new_start = start+240
    new_plan = dict(old_plan, declared_at_utc=start+180,
                    start_utc=new_start, slot_count=1)
    new_raw = tf.encoded(new_plan)
    new_sha = tf.digest(new_raw)
    assert new_sha != sha
    assert new_start >= start+old_plan["slot_count"]*60
    fresh = tmp_path/"new-runtime"
    runtime.initialize(fresh, new_raw, new_sha, pr, cr, now=new_start-1)
    fresh_before = inventory(fresh)
    fresh_mt5 = FakeMT5(new_start)
    # Restoration alone must not clear the old exclusion marker.
    with pytest.raises(FileExistsError):
        with operator.operator_lease(lease_root, new_sha):
            pytest.fail("new acquisition must remain blocked")
    assert not fresh_mt5.calls
    assert fresh_before == inventory(fresh)
    assert marker.read_bytes() == marker_bytes

    # Fixture-only stand-in for a separately approved manual archive.
    # This is NOT a production archive procedure or independent attestation.
    saved_marker = tmp_path/"fixture-marker-archive"
    assert not saved_marker.exists()
    marker.rename(saved_marker)
    assert saved_marker.read_bytes() == marker_bytes
    with operator.operator_lease(lease_root, new_sha):
        outcome = step(fresh, new_raw, new_sha, pr, cr, fresh_mt5)
        assert outcome["status"] == "SLOT_RETAINED"
        assert outcome["reconciliation"]["counts"]["COMPLETE_ARTIFACT"] == 1
        assert not outcome["new_order_authorized"]
        assert not outcome["training_authorized"]
        fresh_mt5.now = new_start+60
        final = step(fresh, new_raw, new_sha, pr, cr, fresh_mt5)
        assert final["status"] == "CAMPAIGN_ELAPSED"
    assert len(fresh_mt5.calls) == 7
    assert not marker.exists()
    assert saved_marker.read_bytes() == marker_bytes
    assert source_before == inventory(source)
    assert archive_before == inventory(target)
    assert report == operator.inspect_interruption(source, raw, sha, pr, cr,
                                                     confirm_stopped_copy=True)
    assert not (source/"slot-003.receipt.json").exists()

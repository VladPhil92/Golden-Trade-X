"""Offline CLI publication regressions; no financial data or broker access."""
import json

import pytest

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_integrated_economic_replay as econ
from scripts import agent_report_publication as publication


@pytest.fixture
def command(tmp_path, monkeypatch):
    bundle = tmp_path/"bundle"
    bundle.mkdir()
    argv = ["gtx", "--bundle", str(bundle), "--expected-request-sha256", "a"*64]
    retained = {}
    for key in ("request", *econ.INPUTS):
        path = tmp_path/(key+".json")
        path.write_bytes(b"{}")
        retained[path] = b"{}"
        argv += ["--"+key, str(path)]
    result = {"status": "RESEARCH_REVIEW_REQUIRED", "report_sha256": "b"*64,
              "new_order_authorized": False}
    monkeypatch.setattr(econ, "build", lambda *args: result)

    def run(output):
        monkeypatch.setattr("sys.argv", argv+["--output", str(output)])
        econ.main()

    return run, bundle, retained, result


def test_complete_publication_and_exclusive_retry(command, tmp_path, capsys):
    run, _, retained, result = command
    output = tmp_path/"report.json"
    run(output)
    assert output.read_bytes() == preserve.encoded(result)
    assert json.loads(capsys.readouterr().out) == result
    with pytest.raises(SystemExit) as exc:
        run(output)
    assert exc.value.code == 2
    assert output.read_bytes() == preserve.encoded(result)
    assert all(p.read_bytes() == raw for p, raw in retained.items())
    assert not list(tmp_path.glob(".gtx-research-*"))


def test_reject_retained_destinations_before_reconstruction(command, monkeypatch):
    run, bundle, retained, _ = command

    def never(*args):
        pytest.fail("invalid output reached replay reconstruction")

    monkeypatch.setattr(econ, "build", never)
    for path in (bundle/"new.json", *retained):
        with pytest.raises(SystemExit) as exc:
            run(path)
        assert exc.value.code == 2
    assert not (bundle/"new.json").exists()
    assert all(p.read_bytes() == raw for p, raw in retained.items())


def test_parent_alias_change_cannot_redirect_report(command, tmp_path, monkeypatch):
    run, bundle, _, result = command
    safe = tmp_path/"safe"
    safe.mkdir()
    alias = tmp_path/"alias"
    try:
        alias.symlink_to(safe, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks unavailable")

    def changed(*args):
        alias.unlink()
        alias.symlink_to(bundle, target_is_directory=True)
        return result

    monkeypatch.setattr(econ, "build", changed)
    run(alias/"report.json")
    assert (safe/"report.json").read_bytes() == preserve.encoded(result)
    assert not (bundle/"report.json").exists()


def test_publication_failure_leaves_no_partial_report_and_allows_retry(
        command, tmp_path, monkeypatch, capsys):
    run, _, retained, result = command
    output = tmp_path/"report.json"

    def failed(*args):
        raise OSError("simulated link failure")

    with monkeypatch.context() as patch:
        patch.setattr(publication.os, "link", failed)
        with pytest.raises(SystemExit) as exc:
            run(output)
        assert exc.value.code == 2
        assert "simulated link failure" in capsys.readouterr().err
    assert not output.exists()
    assert not list(tmp_path.glob(".gtx-research-*"))
    run(output)
    assert output.read_bytes() == preserve.encoded(result)
    assert all(p.read_bytes() == raw for p, raw in retained.items())


def test_output_limit_applies_at_publication(command, tmp_path, monkeypatch):
    run, _, _, _ = command
    output = tmp_path/"report.json"
    monkeypatch.setattr(econ, "MAX_OUTPUT", 1)
    with pytest.raises(SystemExit) as exc:
        run(output)
    assert exc.value.code == 2
    assert not output.exists()
    assert not list(tmp_path.glob(".gtx-research-*"))


def test_dangling_destination_rejected(command, tmp_path):
    run, _, _, _ = command
    link = tmp_path/"report.json"
    target = tmp_path/"missing"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    with pytest.raises(SystemExit) as exc:
        run(link)
    assert exc.value.code == 2
    assert link.is_symlink() and not target.exists()

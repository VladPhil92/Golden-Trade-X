"""Publication regressions for three offline GTX 14.3 commands."""
import pytest

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_integrated_campaign_registration as campaign
from scripts import agent_integrated_decision_engine as decision
from scripts import agent_integrated_signed_parity as parity
from scripts import agent_report_publication as publication
from tests.test_agent_causal_data_intelligence import SOURCE
from tests.test_agent_semantic_memory import NOW


def test_exclusive_complete_bytes_and_budget(tmp_path):
    path = publication.output_path(tmp_path/"report.json", ())
    publication.publish_bytes(path, b"complete", 8)
    assert path.read_bytes() == b"complete"
    with pytest.raises(FileExistsError):
        publication.publish_bytes(path, b"changed", 8)
    assert path.read_bytes() == b"complete"
    with pytest.raises(ValueError, match="budget"):
        publication.publish_bytes(tmp_path/"oversize", b"long", 3)
    assert not (tmp_path/"oversize").exists()
    assert not list(tmp_path.glob(".gtx-research-*"))


def test_failed_publication_leaves_no_final_or_temporary_file(tmp_path, monkeypatch):
    def unavailable(*args):
        raise OSError("hard links unavailable")

    monkeypatch.setattr(publication.os, "link", unavailable)
    path = publication.output_path(tmp_path/"report.json", ())
    with pytest.raises(OSError, match="hard links unavailable"):
        publication.publish_bytes(path, b"data", 4)
    assert not path.exists()
    assert not list(tmp_path.glob(".gtx-research-*"))


def test_path_rejects_retained_inputs_and_dangling_link(tmp_path):
    retained = tmp_path/"retained"
    retained.mkdir()
    with pytest.raises(ValueError, match="outside retained inputs"):
        publication.output_path(retained/"report.json", (retained,))
    link = tmp_path/"link"
    try:
        link.symlink_to(tmp_path/"missing")
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation unavailable")
    with pytest.raises(FileExistsError):
        publication.output_path(link, ())
    assert not (tmp_path/"missing").exists()


@pytest.mark.parametrize("module,builder", [
    (campaign, "registration"), (decision, "build"), (parity, "report"),
])
def test_cli_uses_validated_parent_and_preserves_input(module, builder, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    bundle = tmp_path/"bundle"
    bundle.mkdir()
    destination = tmp_path/"destination"
    destination.mkdir()
    alias = tmp_path/"alias"
    try:
        alias.symlink_to(destination, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation unavailable")
    for name in ("request", "campaign", "decision", "trust-policy", "receipts"):
        (tmp_path/(name+".json")).write_bytes(b"{}")
    if module is campaign:
        raw = preserve.encoded({"schema": 1, "source": SOURCE,
                                "declared_source_type": "SYNTHETIC",
                                "training_cutoff_utc": NOW,
                                "window_start_utc": NOW+2*campaign.DAY,
                                "window_end_utc": NOW+10*campaign.DAY,
                                "preservation_manifest_sha256": ["a"*64],
                                "trust_policy_sha256": "b"*64})
        (tmp_path/"campaign.json").write_bytes(raw)
        argv = ["gtx", "register", "--training-bundle", "bundle",
                "--campaign", "campaign.json", "--expected-campaign-sha256", preserve.digest(raw)]
    else:
        argv = ["gtx", "--bundle", "bundle", "--request", "request.json",
                "--expected-request-sha256", "a"*64]
        if module is parity:
            argv += ["--decision", "decision.json", "--trust-policy", "trust-policy.json",
                     "--receipts", "receipts.json", "--expected-policy-sha256", "b"*64]
    argv += ["--output", "alias/report.json"]
    monkeypatch.setattr("sys.argv", argv)
    result = {"model": "SYNTHETIC", "status": "REVIEW_REQUIRED",
              "report_sha256": "c"*64, "shadow_action": "NO_TRADE",
              "new_order_authorized": False}

    def build(*args):
        # Simulate an alias change after validation, not an adversarial
        # rename of the already-resolved directory itself.
        alias.unlink()
        alias.symlink_to(bundle, target_is_directory=True)
        return result

    monkeypatch.setattr(module, builder, build)
    module.main()
    assert (destination/"report.json").read_bytes() == preserve.encoded(result)
    assert not (bundle/"report.json").exists()


def test_short_write_never_publishes_and_allows_retry(tmp_path, monkeypatch):
    original = publication.tempfile.NamedTemporaryFile

    def short_file(*args, **kwargs):
        stream = original(*args, **kwargs)
        write = stream.write
        monkeypatch.setattr(stream, "write", lambda raw: write(raw[:-1]))
        return stream

    path = publication.output_path(tmp_path/"report.json", ())
    with monkeypatch.context() as patch:
        patch.setattr(publication.tempfile, "NamedTemporaryFile", short_file)
        with pytest.raises(OSError, match="incomplete research report write"):
            publication.publish_bytes(path, b"complete", 8)
    assert not path.exists()
    assert not list(tmp_path.glob(".gtx-research-*"))
    publication.publish_bytes(path, b"complete", 8)
    assert path.read_bytes() == b"complete"


def test_fsync_failure_never_publishes_and_allows_retry(tmp_path, monkeypatch):
    def unavailable(*args):
        raise OSError("sync unavailable")

    path = publication.output_path(tmp_path/"report.json", ())
    with monkeypatch.context() as patch:
        patch.setattr(publication.os, "fsync", unavailable)
        with pytest.raises(OSError, match="sync unavailable"):
            publication.publish_bytes(path, b"complete", 8)
    assert not path.exists()
    assert not list(tmp_path.glob(".gtx-research-*"))
    publication.publish_bytes(path, b"complete", 8)
    assert path.read_bytes() == b"complete"


def test_concurrent_publication_keeps_exactly_one_complete_report(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = publication.output_path(tmp_path/"report.json", ())
    barrier = Barrier(2, timeout=10)
    original_link = publication.os.link

    def simultaneous_link(source, target):
        barrier.wait()
        return original_link(source, target)

    monkeypatch.setattr(publication.os, "link", simultaneous_link)

    def attempt(raw):
        try:
            publication.publish_bytes(path, raw, 8)
        except FileExistsError:
            return None
        return raw

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, (b"first", b"second")))
    winners = [raw for raw in results if raw is not None]
    assert len(winners) == 1
    assert path.read_bytes() == winners[0]
    assert not list(tmp_path.glob(".gtx-research-*"))

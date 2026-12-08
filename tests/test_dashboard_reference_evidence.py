"""Synthetic local fixtures; no owner files or GUI required."""
import hashlib
import json

import pytest

from dashboard.design.verify_references import MANIFEST, main, verify


def item(name="reference.png", data=b"test"):
    return {"name": name, "sha256": hashlib.sha256(data).hexdigest()}


def test_match_missing_mismatch(tmp_path):
    (tmp_path / "reference.png").write_bytes(b"test")
    assert verify(tmp_path, [item()])[0]["status"] == "MATCH"
    assert verify(tmp_path, [item("missing.png")])[0]["status"] == "MISSING"
    assert verify(tmp_path, [item(data=b"changed")])[0]["status"] == "MISMATCH"


@pytest.mark.parametrize("name", ["../outside", "sub/file", "sub" + chr(92) + "file", ".."])
def test_invalid_names(tmp_path, name):
    with pytest.raises(ValueError):
        verify(tmp_path, [item(name)])


def test_manifest_is_provisional():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["status"] == "REFERENCE_ONLY_NOT_APPROVED"
    assert len(manifest["artifacts"]) == 4
    assert all(len(x["sha256"]) == 64 for x in manifest["artifacts"])


def test_cli_missing_fails_closed(tmp_path, capsys):
    assert main([str(tmp_path)]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["ui_03_authorized"] is False
    assert result["approval"] == "NOT_EVALUATED"
    assert all(x["status"] == "MISSING" for x in result["results"])


def test_symlink_rejected(tmp_path):
    target = tmp_path / "target.png"
    target.write_bytes(b"test")
    try:
        (tmp_path / "reference.png").symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink unavailable on this host")
    assert verify(tmp_path, [item()])[0]["status"] == "SYMLINK_REJECTED"

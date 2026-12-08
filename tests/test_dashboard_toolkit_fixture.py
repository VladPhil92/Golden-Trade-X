"""Regression tests for the shared synthetic toolkit benchmark fixture."""
import hashlib
import json

import pytest

from dashboard.benchmark.fixture import VIEWS, digest, frame, payload, serialized


def test_shared_workload_shape_and_scope():
    data = payload()
    assert data["schema_version"] == 1
    assert len(VIEWS) == len(set(VIEWS)) == 12
    assert len(data["frames"]) == 2
    for snapshot in data["frames"]:
        assert snapshot["scope"] == "SYNTHETIC"
        assert snapshot["permissions"] == {"demo_orders": False, "real_orders": False}
        assert len(snapshot["rows"]) == 100
        assert len({row["id"] for row in snapshot["rows"]}) == 100
        assert len(snapshot["points"]) == 1000
        assert all(type(p) is int and 0 <= p <= 100 for p in snapshot["points"])


def test_deterministic_independent_frames_and_digest():
    assert serialized() == serialized()
    assert json.loads(serialized()) == payload()
    assert digest() == hashlib.sha256(serialized().encode("ascii")).hexdigest()
    first, second = frame(0), frame(1)
    assert first["rows"] != second["rows"]
    assert first["points"] != second["points"]
    first["rows"][0]["value"] = -1
    assert frame(0)["rows"][0]["value"] == 0


@pytest.mark.parametrize("value", [-1, 2, True, None, 0.0, "0"])
def test_invalid_frame_rejected(value):
    with pytest.raises(ValueError):
        frame(value)

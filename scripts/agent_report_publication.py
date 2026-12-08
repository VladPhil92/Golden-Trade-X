"""Exclusive publication of bounded research artifacts on a local filesystem.

Never replace an existing path. Do not claim durability across power loss
or protection against adversarial concurrent directory renames.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path


def output_path(path, inputs):
    """Resolve the parent once, reject the final link and retained inputs."""
    path = Path(path)
    out = path.parent.resolve() / path.name
    if out.is_symlink() or out.exists():
        raise FileExistsError("output already exists")
    if any(Path(p).resolve() == out or Path(p).resolve() in out.parents for p in inputs):
        raise ValueError("output must be outside retained inputs")
    return out


def publish_bytes(output, raw, limit):
    """Write complete bytes before exclusive same-filesystem publication."""
    output = Path(output)
    if not output.is_absolute():
        raise ValueError("validated absolute output path required")
    if type(raw) is not bytes or len(raw) > limit:
        raise ValueError("research report exceeds output budget")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=output.parent,
                                         prefix=".gtx-research-", suffix=".tmp",
                                         delete=False) as stream:
            temporary = Path(stream.name)
            if stream.write(raw) != len(raw):
                raise OSError("incomplete research report write")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

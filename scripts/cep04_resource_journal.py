"""Bounded append-only resource evidence candidate. No host or MT5 integration."""
import hashlib
import json
import math
import os

MAX_ROWS = 90
MAX_BYTES = 256 * 1024
MAX_LINE = 2048
ZERO = "0" * 64


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(value):
    if (type(value) is not str or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value)):
        raise ValueError("invalid pin")
    return value


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("invalid integer")
    return value


def sample_valid(row, previous):
    if type(row) is not dict or set(row) != {
        "utc_ns", "cpu_percent", "memory_bytes", "disk_bytes",
    }:
        raise ValueError("invalid sample fields")
    now = integer(row["utc_ns"], 1, 2**63-1)
    if previous is not None and now <= previous:
        raise ValueError("non-increasing sample clock")
    cpu = row["cpu_percent"]
    if cpu is not None and (
        type(cpu) not in (int, float) or not math.isfinite(cpu) or not 0 <= cpu <= 100
    ):
        raise ValueError("invalid cpu")
    for key in ("memory_bytes", "disk_bytes"):
        if row[key] is not None:
            integer(row[key], 0, 2**63-1)
    return now


def line(kind, seq, previous, payload):
    record = {"kind": kind, "seq": seq, "previous": previous, "payload": payload}
    record["sha256"] = digest(encode(record))
    raw = encode(record) + b"\n"
    if len(raw) > MAX_LINE:
        raise ValueError("line budget exceeded")
    return raw, record["sha256"]


class ResourceJournal:
    """Exclusive new file, one owning writer, fsync before acknowledging a row.

    A failed write poisons the instance. Closing never seals or resumes it.
    Use only in a new dedicated evidence directory; no runtime integration.
    """
    def __init__(self, path, plan_sha256, requested_samples):
        pin(plan_sha256)
        self.requested = integer(requested_samples, 1, MAX_ROWS)
        self.count = 0
        self.previous = ZERO
        self.last = None
        self.poisoned = False
        self.sealed = False
        self.stream = open(path, "xb", buffering=0)
        try:
            self._write("header", 0, {
                "schema": 1, "plan_sha256": plan_sha256,
                "requested_samples": self.requested,
            })
        except BaseException:
            self.stream.close()
            raise

    def _write(self, kind, seq, payload):
        if self.poisoned or self.sealed or self.stream.closed:
            raise ValueError("journal unavailable")
        raw, checksum = line(kind, seq, self.previous, payload)
        self.poisoned = True
        if self.stream.write(raw) != len(raw):
            raise OSError("short journal write")
        os.fsync(self.stream.fileno())
        self.previous = checksum
        self.poisoned = False

    def append(self, row):
        if self.count >= self.requested:
            raise ValueError("sample budget exhausted")
        row = dict(row)
        stamp = sample_valid(row, self.last)
        self._write("sample", self.count + 1, row)
        self.count += 1
        self.last = stamp
        return self.previous

    def seal(self):
        if self.count != self.requested:
            raise ValueError("incomplete sample inventory")
        self._write("seal", self.count + 1, {"sample_count": self.count})
        self.sealed = True
        return self.previous

    def close(self):
        self.stream.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def inspect_bytes(raw, expected_plan_sha256, *, expected_transport_sha256=None):
    """Review stopped-copy bytes. Never repair or adopt an unfinished record."""
    pin(expected_plan_sha256)
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("journal byte budget")
    transport = digest(raw)
    if expected_transport_sha256 is not None and transport != pin(expected_transport_sha256):
        raise ValueError("transport pin mismatch")
    chunks = raw.split(b"\n")
    tail = chunks.pop()
    if len(tail) >= MAX_LINE or len(chunks) > MAX_ROWS + 2:
        raise ValueError("journal bounds exceeded")
    previous, last, requested = ZERO, None, None
    rows = []
    sealed = False
    for seq, chunk in enumerate(chunks):
        if not chunk or len(chunk) >= MAX_LINE or sealed:
            raise ValueError("invalid journal framing")
        record = json.loads(chunk.decode("ascii"))
        if type(record) is not dict or set(record) != {
            "kind", "seq", "previous", "payload", "sha256",
        }:
            raise ValueError("invalid record")
        kind, payload = record["kind"], record["payload"]
        expected, checksum = line(kind, seq, previous, payload)
        if expected != chunk + b"\n":
            raise ValueError("noncanonical or altered record")
        if seq == 0:
            if (kind != "header" or type(payload) is not dict
                    or set(payload) != {"schema", "plan_sha256", "requested_samples"}
                    or type(payload["schema"]) is not int or payload["schema"] != 1
                    or payload["plan_sha256"] != expected_plan_sha256):
                raise ValueError("invalid journal header")
            requested = integer(payload["requested_samples"], 1, MAX_ROWS)
        elif kind == "sample":
            if len(rows) >= requested:
                raise ValueError("sample budget exceeded")
            last = sample_valid(payload, last)
            rows.append(payload)
        elif kind == "seal":
            if (len(rows) != requested or type(payload) is not dict
                    or set(payload) != {"sample_count"}
                    or type(payload["sample_count"]) is not int
                    or payload["sample_count"] != requested):
                raise ValueError("invalid seal")
            sealed = True
        else:
            raise ValueError("unexpected record kind")
        previous = checksum
    if requested is None or (sealed and tail):
        raise ValueError("missing header or data after seal")
    return {
        "status": "SEALED_REVIEW_REQUIRED" if sealed else "INCOMPLETE_REVIEW_REQUIRED",
        "sample_count": len(rows), "requested_samples": requested,
        "samples": rows, "last_record_sha256": previous,
        "transport_sha256": transport, "transport_pin_supplied": expected_transport_sha256 is not None,
        "uncommitted_tail_bytes": len(tail),
        "source_authenticated": False, "continuous_coverage_verified": False,
        "acquisition_authorized": False, "training_authorized": False,
        "new_order_authorized": False,
    }

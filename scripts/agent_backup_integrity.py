"""Operator-run verified local backup and recovery of GTX research journals.

No broker access, replacement of existing files, automatic recovery or trading.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
import time
from pathlib import Path

try:
    from scripts.agent_memory import SCHEMA, _verify, strict_json, canonical
    from scripts import agent_capture_session as session
    from scripts import agent_risk_reservation as risk
    from scripts import agent_execution_state as execution
    from scripts.agent_runtime import validate_config
    from scripts.agent_semantic_memory import archived_observations
except ModuleNotFoundError:
    from agent_memory import SCHEMA, _verify, strict_json, canonical
    import agent_capture_session as session
    import agent_risk_reservation as risk
    import agent_execution_state as execution
    from agent_runtime import validate_config
    from agent_semantic_memory import archived_observations

MODEL = "VERIFIED_RESEARCH_BACKUP_V1"
DB_NAME = "journal.sqlite"
MANIFEST = "manifest.json"
MAX_DB_BYTES = 128*1024**2
MAX_MANIFEST_BYTES = 16384
BACKUP_SECONDS = 30


def connect_read(path, immutable=False):
    suffix = "?mode=ro&immutable=1" if immutable else "?mode=ro"
    conn = sqlite3.connect(Path(path).resolve(strict=True).as_uri()+suffix, uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    conn.execute("PRAGMA trusted_schema=OFF")
    return conn


def checkpoint_check(events, expected):
    if expected is None:
        return
    seq, digest = expected
    if (type(seq) is not int or not 1 <= seq <= len(events)
            or not isinstance(digest, str) or events[seq-1]["event_hash"] != digest):
        raise ValueError("external checkpoint mismatch or truncated journal")


def schema_rows(conn):
    return [tuple(row) for row in conn.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master "
        "WHERE substr(name,1,7) != 'sqlite_' ORDER BY type,name")]


def check_schema(conn):
    reference = sqlite3.connect(":memory:")
    try:
        reference.executescript(SCHEMA)
        if schema_rows(conn) != schema_rows(reference):
            raise ValueError("unexpected journal schema or append-only guards")
    finally:
        reference.close()


def domain(events):
    genesis = events[0]["input"]
    if not isinstance(genesis, dict):
        raise ValueError("invalid journal configuration")
    if genesis.get("model") == risk.VERSION:
        risk.validate_history(events)
        return "SIMULATED_RISK", "SEMANTIC_REPLAY"
    if genesis.get("model") == execution.VERSION:
        execution.validate_history(events)
        return "SIMULATED_EXECUTION", "SEMANTIC_REPLAY"
    validate_config(genesis)
    markers = [e for e in events[1:] if e["event_id"] == "session-open"
               or (isinstance(e["input"], dict) and e["input"].get("model") == session.MODEL)]
    if markers:
        session.validate_history(events)
        return "CAPTURE_SESSION", "SEMANTIC_REPLAY"
    _, rejected = archived_observations(events)
    if rejected:
        raise ValueError("invalid archived research observation")
    return "RESEARCH", "CONFIG_AND_ARCHIVE_VALIDATION"


def no_sidecars(path):
    if any(Path(str(path)+suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("backup must be a standalone database without sidecars")


def digest_file(path):
    size = Path(path).stat().st_size
    if not 0 < size <= MAX_DB_BYTES:
        raise ValueError("database size outside backup limit")
    h = hashlib.sha256()
    count = 0
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            count += len(chunk)
            if count > MAX_DB_BYTES:
                raise ValueError("database exceeds backup limit")
            h.update(chunk)
    if count != size:
        raise ValueError("database size changed during read")
    return size, h.hexdigest()


def inspect_snapshot(path, expected=None):
    """Only use immutable mode on a private, closed, standalone snapshot."""
    no_sidecars(path)
    size, digest = digest_file(path)
    conn = connect_read(path, immutable=True)
    try:
        check_schema(conn)
        if [r[0] for r in conn.execute("PRAGMA integrity_check")] != ["ok"]:
            raise ValueError("SQLite physical integrity check failed")
        events = _verify(conn)
        checkpoint_check(events, expected)
        kind, verification = domain(events)
    finally:
        conn.close()
    no_sidecars(path)
    if digest_file(path) != (size, digest):
        raise ValueError("snapshot changed during verification")
    return {"db_bytes": size, "db_sha256": digest, "event_count": len(events),
            "checkpoint": {"seq": events[-1]["seq"], "event_hash": events[-1]["event_hash"]},
            "journal_kind": kind, "domain_validation": verification,
            "sqlite_integrity": "ok", "hash_chain_verified": True}


def snapshot(source, dest):
    """SQLite online backup, including committed WAL data. Never raw-copy live source."""
    source = Path(source)
    if not source.is_file():
        raise ValueError("source journal must exist")
    src = connect_read(source)
    dst = None
    try:
        check_schema(src)
        page_size = src.execute("PRAGMA page_size").fetchone()[0]
        if src.execute("PRAGMA page_count").fetchone()[0]*page_size > MAX_DB_BYTES:
            raise ValueError("source exceeds backup limit")
        dst = sqlite3.connect(dest, timeout=5)
        deadline = time.monotonic()+BACKUP_SECONDS

        def progress(code, remaining, total):
            if time.monotonic() > deadline or total*page_size > MAX_DB_BYTES:
                raise ValueError("backup deadline or size limit exceeded")

        src.backup(dst, pages=128, progress=progress, sleep=.05)
        # The destination is private. Normalize the copied DB to standalone DELETE mode.
        if dst.execute("PRAGMA journal_mode=DELETE").fetchone()[0].lower() != "delete":
            raise ValueError("cannot create standalone backup")
    finally:
        if dst is not None:
            dst.close()
        src.close()
    no_sidecars(dest)


def copy_bounded(source, dest):
    """Copy a closed backup, not a live database. Exclusive destination."""
    no_sidecars(source)
    count = 0
    with Path(source).open("rb") as src, Path(dest).open("xb") as dst:
        for chunk in iter(lambda: src.read(1024*1024), b""):
            count += len(chunk)
            if count > MAX_DB_BYTES:
                raise ValueError("backup exceeds size limit")
            dst.write(chunk)
        dst.flush()
        os.fsync(dst.fileno())
    no_sidecars(source)


def manifest_for(info, now):
    if type(now) is not int or now <= 0:
        raise ValueError("invalid backup time")
    return {"schema": 1, "model": MODEL, "created_at_utc": now, **info,
            "source_authentication_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False, "automatic_restore_authorized": False}


def read_manifest(bundle):
    with (Path(bundle)/MANIFEST).open("rb") as f:
        raw = f.read(MAX_MANIFEST_BYTES+1)
    if not 0 < len(raw) <= MAX_MANIFEST_BYTES:
        raise ValueError("invalid manifest size")
    result = strict_json(raw.decode("utf-8"))
    if not isinstance(result, dict):
        raise ValueError("invalid manifest")
    return result


def publish(private, directory, manifest):
    # Publication marker is written last. Incomplete directories are never
    # accepted or automatically deleted. Existing paths are never replaced.
    directory = Path(directory)
    directory.mkdir(mode=0o700, exist_ok=False)
    dest = directory/DB_NAME
    copy_bounded(private, dest)
    if digest_file(dest) != (manifest["db_bytes"], manifest["db_sha256"]):
        raise ValueError("published database digest mismatch")
    with (directory/MANIFEST).open("x", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    return manifest


def create(source, directory, now, expected=None):
    if Path(directory).exists():
        raise FileExistsError("destination directory already exists")
    with tempfile.TemporaryDirectory(prefix="gtx-backup-") as folder:
        private = Path(folder)/DB_NAME
        snapshot(source, private)
        info = inspect_snapshot(private, expected)
        return publish(private, directory, manifest_for(info, now))


def checked_copy(bundle, private, expected=None):
    declared = read_manifest(bundle)
    copy_bounded(Path(bundle)/DB_NAME, private)
    info = inspect_snapshot(private, expected)
    verified = manifest_for(info, declared.get("created_at_utc"))
    if canonical(declared) != canonical(verified):
        raise ValueError("backup manifest or digest mismatch")
    return verified


def verify(bundle, expected=None):
    with tempfile.TemporaryDirectory(prefix="gtx-verify-") as folder:
        return checked_copy(bundle, Path(folder)/DB_NAME, expected)


def restore(bundle, directory, expected=None):
    if Path(directory).exists():
        raise FileExistsError("destination directory already exists")
    with tempfile.TemporaryDirectory(prefix="gtx-restore-") as folder:
        private = Path(folder)/DB_NAME
        manifest = checked_copy(bundle, private, expected)
        return publish(private, directory, manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("create", "verify", "restore"):
        p = sub.add_parser(command)
        p.add_argument("--source" if command == "create" else "--bundle", required=True, type=Path)
        if command != "verify":
            p.add_argument("--destination-dir", required=True, type=Path)
        p.add_argument("--checkpoint-seq", type=int)
        p.add_argument("--checkpoint-hash")
    args = parser.parse_args()
    try:
        if (args.checkpoint_seq is None) != (args.checkpoint_hash is None):
            raise ValueError("provide both external checkpoint fields")
        expected = None if args.checkpoint_seq is None else (args.checkpoint_seq, args.checkpoint_hash)
        if args.command == "create":
            result = create(args.source, args.destination_dir, int(time.time()), expected)
        elif args.command == "restore":
            result = restore(args.bundle, args.destination_dir, expected)
        else:
            result = verify(args.bundle, expected)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError) as exc:
        parser.exit(2, "Backup diagnostic rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

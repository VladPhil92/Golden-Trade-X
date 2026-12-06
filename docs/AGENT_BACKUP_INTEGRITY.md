# Operational Resilience R3 — Backup & Integrity Manager

Operator-run local backup, verification and recovery of GTX research journals.
No new dependencies, broker connection, order authorization or automatic restore.
Do not use to replace the running journal. Prefer a separate copy after the
current collection ends.

Create uses SQLite's online backup API with read-only source, not a raw file
copy: committed WAL content is included in the consistent snapshot. The
snapshot may include commits made during backup; its actual checkpoint is
reported, not an assumed start-time checkpoint. A cooperative 30-second
backup progress deadline and 128 MiB database limit bound normal backup
work; SQLite calls and validation are not hard real-time or constant-memory.
The private destination is closed in DELETE mode. Verify requires a
standalone backup without WAL/SHM/rollback sidecars.

Validation includes expected schema and append-only triggers, SQLite
integrity_check, hash-chain integrity, and domain replay for R1 sessions,
simulated reservation and execution ledgers. Legacy research verifies
configuration and accepted/rejected archive contracts, not full replay
of all historical runtime decisions. Rejected archives prevent a verified
backup; preserve original damaged files for separate manual investigation.
Hash-chain verification does not authenticate a writer with full access.

A bundle is a NEW directory containing journal.sqlite and manifest.json
(written last). Manifest records byte size, SHA-256, checkpoint, validation
scope and creation time. It is not a signature. Verify and restore copy
bounded standalone bytes to a private temporary location, then validate
the actual copied bytes against the manifest. Optionally provide an
independently retained checkpoint sequence/hash to detect truncation or
prefix substitution. Without it a self-consistent rewritten bundle may
pass. No encryption or off-site replication. Treat files as private.

    python scripts/agent_backup_integrity.py create --source research.sqlite --destination-dir backup-001
    python scripts/agent_backup_integrity.py verify --bundle backup-001
    python scripts/agent_backup_integrity.py restore --bundle backup-001 --destination-dir recovered-001

All commands accept --checkpoint-seq SEQ --checkpoint-hash HASH together.
Restore publishes a verified copy in a new directory, preserving the
original manifest and checkpoint. It does not activate the recovered
journal, migrate configuration or resume collection. Never point active
programs at a backup bundle; it is an archival artifact, not a writable
working DB. Publication uses exclusive creation and manifest-last; a
crash can leave an incomplete directory, which must be inspected manually.
No automatic deletion or overwrite. Tests use synthetic SQLite files.

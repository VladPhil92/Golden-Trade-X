# GTX 11.1 — Capture Recovery & Evidence Preservation

Operator-run handoff of a research/capture SQLite journal. Reuses the
existing 8-series backup and 10.1 empirical audit instead of replacing
them. No automatic recovery, resume, repair, backfill, or journal merge.
Prefer running after the active capture ends. Never copy a live SQLite
file with ordinary file-copy commands.

## Capture and continuity

Use the read-only SQLite online backup API to capture a consistent
private standalone snapshot, including committed WAL data. Reuse
physical integrity, exact schema, hash chain and domain checks.
Simulated risk/execution ledgers are not accepted. Reject invalid
schema, chain, configuration or semantic archives without publishing
a new bundle; preserve the original for separate forensic review.
Cross-archive conflicting closed bars can be preserved with an
explicit review-required audit if the individual archives pass
domain validation. No repair or inferred missing records.

Optional previous_checkpoint is a previously retained seq/event_hash
pair, not an inferred counter. Verify that exact prefix; report same
checkpoint or verified extension and the actual counts of additional
events and archive events. Truncation or divergence rejects the bundle.
Absence of a prior checkpoint is recorded explicitly. This does not
independently prove history authenticity or capture completion.

Source may be null: resolve from the validated durable session config
or exactly one archived server/symbol/offset tuple. Multiple or zero
legacy sources require an explicit source; no guessed broker or clock.
A declared source must match the session or, if valid archived sources
exist, one of them. Legacy schedule is null unless independently known
and declared (start_at_utc, slots, original 10.1 rules); it never proves
attempt history and cannot override a durable schedule.

## Bundle and verification

New directory contains journal.sqlite, preservation-request.json
(original bytes), audit-request.json (actual snapshot tip/source),
empirical-audit.json (recomputed 10.1 report), and manifest.json
(written last as the publication marker). The manifest binds bytes,
SHA-256 values, source, checkpoint, continuity and sample-screen
diagnostics. Retain the printed exact-byte manifest hash independently.
Verify by copying the closed snapshot privately, repeating the checks
and audit, and comparing every artifact byte-for-byte. A missing,
extra, symlinked or modified file rejects verification. Local hashes
are not a digital signature or trusted timestamp.

## Usage

Example request JSON (only if the archived source is unique):

    {"schema":1,"source":null,"previous_checkpoint":null,"legacy_schedule":null}

    python -m scripts.agent_capture_evidence_preservation create --source PATH-TO-ACTUAL-JOURNAL.sqlite --request preservation-request.json --destination evidence-pilot

    python -m scripts.agent_capture_evidence_preservation verify --bundle evidence-pilot --expected-manifest-sha256 RETAINED-DIGEST

Replace the path and retained digest with the actual values. Do not
overwrite or edit the package. Use a separate research copy for later
experiments. Original backup limits (128 MiB database and bounded
online backup), 10,000 events, 16 KiB request, 8 MiB audit and 32 KiB
manifest apply. No runtime/memory guarantee. Source database may
require normal SQLite read locks; no broker access or journal writes.
An incomplete destination is never treated as valid; choose a new
directory after diagnosing a failed publication.

Eight synthetic regression tests cover committed WAL, continuity,
source ambiguity, conflicting bars, durable slots, tampering,
exclusive output and legacy schedule handling.

Next: 11.2 Unified Empirical Research Pipeline, consuming a verified
handoff and producing a scoped analysis without assuming sample
sufficiency or authorizing execution.

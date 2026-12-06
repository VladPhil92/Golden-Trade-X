# GTX-QRL 8B.2 — Evidence Extraction Engine

Read-only deterministic export from the existing semantic and fixed-rule
comparison engines. A single full hash-verified journal read is explicitly
sliced at a requested checkpoint (or latest event). R1 session contracts
are replayed when present. Legacy PowerShell archives have no inferred
schedule. The original journal is never written.

Output directory must be new. Contains:
- features.jsonl: row identity, observation and archive times, target
  window, original perception digest, selected as-of M15/H1/H4 features
  and hypothesis, fixed-rule candidates recomputed from original bars.
- labels.jsonl: same row_id, original semantic status, future outcome
  direction, availability, witness hash, target candle return and
  separate comparator outcome fields. Nulls remain null.
- exclusions.jsonl: duplicate observations and rejected archives.
- manifest.json: checkpoint, cutoff, counts, SHA-256, byte lengths and
  scope. Written last; no automatic cleanup of incomplete directories.

Fixed-rule candidates are offline recomputations, not proof that those
strategies emitted live signals. A direction label is only eligible
when resolved under the semantic contract. Do not use labels, their
availability, or post-observation fields as predictors. No automatic
training, no time split, no claim of OOS, no actual fills or P&L. Later
conflicts may revise labels in newer datasets; earlier pinned datasets
remain reproducible. Local hashes do not authenticate source data.

    python -m scripts.agent_evidence_extraction --db research.sqlite --directory dataset-001 create
    python -m scripts.agent_evidence_extraction --db research.sqlite --directory dataset-001 verify

Both commands accept --checkpoint-seq and --checkpoint-hash together.
Verify recomputes exact file bytes from the original journal prefix,
not just the bundle's self-declared hashes. Output is bounded to 10,000
accepted rows, 10,000 rejected archives and 64 MiB per JSONL file;
whole-journal verification and intermediate computations are not hard
memory/time bounded. Use a verified copy after collection. Eight tests
cover causal labels, prefix stability, conflict, duplicates, late data,
tampering, empty inputs and limits. No new dependencies.

# GTX 9.2 — Evidence Gateway

The first typed evidence adapter binds a historical market observation to
an explicitly pinned local research journal prefix. It reuses the existing
journal, semantic archive verification and market perception contracts.
No broker connection, dispatcher, order, training, journal writes or
modification of the running capture.

## Input contract

Use a verified copy of the journal after collection. Keep a checkpoint
(seq and event_hash) independently from the journal. A request is a
UTF-8 JSON object with exactly:

- schema: integer 1
- checkpoint: object with seq and event_hash (64 lowercase hex characters)
- observation_seq: explicit archived CYCLE sequence within that prefix
- decision_at_utc: positive UTC Unix seconds, not earlier than the checkpoint
- server: exact archived broker-server label
- offset_seconds: exact archived clock offset, bounded and M15 aligned
- symbols: sorted unique exact broker symbols (one to four)

The selected observation must be no more than 120 seconds old at the declared
decision. This is a conservative design ceiling, not a market-validated
parameter. The original report must reproduce, the archive must satisfy
the existing semantic checks, all requested M15/H1/H4 series must be valid
again at decision time, and pinned lifecycle state must be RESEARCH.
Future bars, stale bars, expired context and unreleased macro values are
rejected by existing perception validators. No label or outcome is exported.

Compare overlapping closed OHLC and tick-volume records in earlier or
other visible archives within the pinned prefix of the same declared server
and clock offset. Receipt timestamps may legitimately differ. Conflicting
closed values reject the entire request. Malformed archives claiming the
same server reject the request; other servers and valid distinct offsets
are not equated. This does not establish cross-source consistency, clock
authenticity, or absence of all contradictory news or macro data.

## Run

    python -m scripts.agent_evidence_gateway --db research-copy.sqlite --request evidence-request.json --output market-evidence.json

The output must be new. On rejection the CLI exits nonzero; it does not
emit a successful report. The output binds the exact request bytes, local
checkpoint and archived event hash, canonical perception and capture
manifest hashes, decision-time recomputed world model, and overlapping
comparison count. evidence_sha256 hashes the canonical report body excluding
that digest field. It is not a signature or externally witnessed timestamp.

The report is deterministic for a stable verified prefix; later valid
events are excluded from historical evaluation. Journal.history still
verifies the entire local chain before slicing. Later corruption may
therefore invalidate an earlier read. The request limits the prefix to
10,000 events, but inherited whole-journal verification is not hard bounded
by that count. Use a trusted stable copy, not the active journal.

Historical RESEARCH state is not proof of current authorization: a later
STOP does not rewrite the past, but the resulting historical artifact
cannot authorize any future action. Source authentication, independent
timestamp attestation, current live status, profitability, OOS validation,
module execution, orders, broker access, journal mutation, promotion and
resource acquisition all remain false.

No replay CSV, external macro-feed or account-ledger adapter is implemented
here. Additional typed evidence families need separate contracts; do not
treat market perception as trade outcomes or financial performance.

## Tests and next phase

    python -m pytest tests/test_agent_evidence_gateway.py -q

Synthetic regression tests cover exact repeatability, read-only history,
later-prefix isolation, checkpoint tampering, freshness, source mismatch,
protective state, overlapping conflicts, invalid archives, expired context,
strict request schema and exclusive output. No actual market validity or
returns are established.

The capability registry includes this adapter as operator-only. Phase 9.3
can introduce a bounded static research orchestrator that independently
recomputes gateway evidence and uses reviewed typed adapters rather than
trusting arbitrary report files, callable names or a supplied digest.

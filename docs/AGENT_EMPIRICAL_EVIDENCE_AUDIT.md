# GTX 10.1 — Empirical Evidence Audit

Read-only, pinned audit of a stable research journal copy. This is the
first empirical preparation phase after GTX 9, not a training or economic
validation release. Never run against an active capture or reconstruct
historical attempts from console counters alone.

## Count reconciliation

Verify the local journal hash chain with an explicitly supplied checkpoint,
then slice the verified prefix. Count all event kinds and reasons, archived
market events, semantically accepted archive events across sources, and
accepted events for the exact server/symbol/UTC offset. Reject inconsistent
archive metadata using the existing semantic validator. Group selected
observations by latest M15 closed candle and retain the earliest observation
per key for descriptive counts. Report duplicates, regime distributions,
first and last observed close, elapsed span and archive lags. Compare all
repeated closed OHLC/tick-volume keys across the selected source and offset,
excluding receipt time from equality. Report conflicts with first and
conflicting event sequences. No replacement, interpolation or backfill.

A gap between observed decision candles is not proof of missing market
candles, a failed capture attempt or an exchange closure. Repeated candle
history is not an independent sample. The genesis and other noncapture
events count in the journal but are not capture observations.

## Schedule reconciliation

For a durable BOUNDED_CAPTURE_SESSION_V1 journal, replay the original
session validator and report recorded, missed, IPC exhausted, blocked and
unrecorded slots at the checkpoint. This proves consistency of recorded
slot outcomes, not independent evidence of all actual process attempts.
Do not override a durable schedule.

For a legacy journal (including an interrupted PowerShell loop), the
schedule is unknown unless explicitly declared by the operator. Optional
legacy_schedule has start_at_utc (quarter-hour plus ten seconds) and slots
(1–96). Associate accepted selected archives with a slot only when the
observation and archival timestamps fall within its 120-second window
and the latest M15 close matches the expected boundary. Multiple matches
are explicit. An expired slot with no matching archive is not a verified
failed attempt; no claimed consumed count or actual attempt success rate.
The declared schedule is not authenticated. Use the checkpoint event time,
not the current wall clock, to classify open or future slots.

## Sample sufficiency

Use the original 9.6 scenario cohort reconstruction and nonoverlapping
four-M15-bar horizons. Conflicting closed values or potentially relevant
invalid archives suppress cohort screening. Report resolved/unresolved
origins, exclusions, per-class and binary expansion counts/deficits and
time-span deficits against the experimental 200-observation, 30-per-class,
seven-day training floor. This screen uses all resolved origins, not a
chronological train/test split, and cannot prove sufficient independent
samples. The 100-observation holdout, 24-hour embargo, monitor window,
bid/ask replay, statistical validation and forward DEMO remain separate.
An initial 96-attempt session cannot by itself satisfy these floors.

## Usage

After the ongoing capture finishes, preserve the original journal and
obtain a consistent separate SQLite copy and the actual checkpoint. Use
the actual source contract. Example request structure (placeholders):

    {"schema":1,"checkpoint":{"seq":123,"event_hash":"<actual lowercase SHA256>"},
     "source":{"server":"EXACT-SERVER","symbol":"BTCUSD","offset_seconds":7200},
     "legacy_schedule":null}

    python -m scripts.agent_empirical_evidence_audit --db research-copy.sqlite --request audit-request.json --output empirical-audit.json

No guessed server, offset, start or checkpoint. The request is <=16 KiB,
prefix <=10,000 events and output <=8 MiB. Whole-chain verification and
cohort reconstruction inherit existing resource limits; no hard runtime
guarantee. Exclusive new JSON output. No broker access, journal writes,
automatic repair, order authorization, source attestation, profitability
or calibration claims.

    python -m pytest tests/test_agent_empirical_evidence_audit.py -q

Eight synthetic regression tests cover count reconciliation, declared
legacy slots, durable slot history, conflicting or invalid archives,
late arrivals, pinned isolation, empty evidence and exclusive output.
Next: 10.2 high-performance market replay with independently verified
bid/ask data, explicit coverage and resource budgets.

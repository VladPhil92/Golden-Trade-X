# GTX 14.1 — Native seven-frame acquisition pilot

The isolated adapter consumes the canonical #257 profile and #262 retained
D1 calendar. It accepts an already connected dedicated DEMO terminal object
with exact server/login pins and external Python trading disabled. The
account binding is SHA-256 of canonical JSON {"server": ..., "login": ...};
this binds the declared identity, not account ownership or secrecy.

It reads exactly position 1, count 1 per native M1/M5/M15/M30/H1/H4/D1 frame,
never position 0. It checks the account before and after each read,
observes actual host receipt, checks clock reference before/after and
rejects regressing host time. Each returned native bar includes raw
timestamp, OHLC, volume and spread; D1 end comes from exact retained
calendar membership. Intraday fixed phase, close and cutoff are validated
separately. Missing/invalid rows are explicit, stale or unknown frames
make the pilot partial, and changed terminal identity aborts entirely.

The scope is deliberately one native closed bar per frame, not 128-bar
history, training readiness or continuous minute capture. No initialization,
login, background scheduler, second collector, data migration, automatic
publication or order function. Fixed offset is a candidate checked against
a current reference, not attested historical timezone; the existing 14-day
defensive span remains. Calendar authenticity/completeness, market
completeness, historical receipt, source authentication and authority
are not asserted. Fake MT5 tests do not establish real XM behavior.

Next: validated operator-facing artifact publication and a bounded
multi-frame prospective collection protocol with explicit opt-in and
coordination with the existing capture. Only then build causal cohorts
and assess per-frame sample sufficiency. No legacy capture edits.


## Main integration and exclusive publication

PR #265 was merged into the auxiliary calendar branch, not main. This
integration carries its three files onto current main without overwriting
the M1 pilot or UI changes; catalog ownership remains operator-only capture.
The added capture_to_file function preflights an unused destination,
performs the same one-shot capture and publishes one bounded JSON envelope
using the existing exclusive report writer. It embeds the exact UTF-8
profile and calendar bytes, their pins, the capture and an envelope payload
digest; the returned receipt includes a SHA-256 of the final bytes.
Partial sweeps retain their diagnostic status. Fatal acquisition errors
publish nothing. No existing file is replaced; no claim of power-loss
durability, cryptographic source authentication or continuous collection.
Inputs are supplied as bytes; the caller must preserve originals and use
a dedicated output directory. A future verifier must independently replay
the retained contract, and a bounded continuous protocol must separately
handle duplicate origins, conflicting bar revisions, restarts and gaps.

## Native boundary and publication regression follow-up

A malformed non-null rates container is now treated as invalid frame data
rather than aborting an otherwise valid sweep solely because its length
cannot be inspected. Absent or non-singleton containers retain the existing
unavailable classification. Native call exceptions, identity and clock
failures still fail closed; no fabricated receipts or retries. The output
parent must exist before requesting native data. Five additional synthetic
regression cases exercise malformed containers, M1 staleness at the final
sweep cutoff and missing output parents. This is not a filesystem race
guarantee or evidence of live MT5 performance.

## Native identifier parity

The producer now checks exact MT5 constants against the canonical registry
before any rate read. The independent verifier uses the same immutable
contract, never trusts the artifact or terminal-provided identifiers.
Fake-terminal tests exercise real enum values and producer-to-verifier-to-
ledger roundtrips for complete and partial artifacts.

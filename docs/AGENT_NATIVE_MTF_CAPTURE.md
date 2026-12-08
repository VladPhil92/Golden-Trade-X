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

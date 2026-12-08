# GTX 14.1 — Retained daily candle calendar

This operator-only, offline component extends the pinned timeframe profile
with a separate, exact-byte broker daily candle interval calendar. It
requires the seven-frame profile, matching source, calendar digest,
declaration timestamp, bounded coverage, sorted nonoverlapping explicit
start/end intervals, and a receipt no earlier than the declared calendar
availability. The provided intervals describe daily candle boundaries, not
a verified intraday trading-hours schedule. A gap is never filled with
an invented candle. Variable-length and shortened declared intervals are
accepted within the existing 48-hour defensive bound. A 24-hour duration
is not inferred from D1.

The D1 validation function requires exact interval membership and rejects
an unregistered daily candle even with a plausible nominal duration.
Staleness is measured against the most recent declared completed interval,
only inside the declared coverage; otherwise it is unknown. Weekend,
holiday and daylight-saving treatment depends on the retained calendar
provided by the operator; no claim of actual holiday or DST correctness.
The declaration time and supplied bar receipt are claims, not independent
attestations. Source authentication, market completeness, true historical
receipt and acquisition/order authority remain false. Calendar completeness
is not inferred from a valid SHA-256 or a successful membership check.

All existing legacy capture, perception and M15 validation remain unchanged.
The new module is listed only under the existing operator-only capture
capability, without additional planning permissions. Next: isolated
read-only acquisition adapter, checking retained calendar membership for D1,
native MT5 timeframe identity, observed receipt and bounded queries. No
automatic launch, migration, credentials or new orders.

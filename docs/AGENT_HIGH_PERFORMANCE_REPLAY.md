# GTX 10.2 — High-Performance Market Replay

An opt-in, offline indexed replay using the existing strict shadow CSV,
bid/ask quote CSV, policy and byte-bound provenance contract. No new
dependencies. The original build_report API, replay economics and report
shape remain unchanged; validation and report assembly are shared helpers.

## Work reduction without changing economics

The existing parser requires all four strategies of a scan to share
exactly the same server, account, magic, symbol, decision, observation,
causal context and quote snapshot. The reference replay function depends
on these fields and direction, not strategy identity. Replay each unique
scan/direction once and reuse its immutable Outcome for every matching
arm. Preserve all original arm identities and summary populations.
Never reuse across decisions, symbols or directions; no mutable cache
between input files or policies.

Build a timestamp array per symbol. Binary search for the first eligible
entry quote, then for the first tick at or after the holding deadline,
including that final tick. A gap, stop, target, window limit or end of
data can terminate earlier. The resulting count is a conservative
upper bound on actual loop visits, not measured runtime. Preflight
sum the bound only for unique replay calls. Report the old full-series
scan bound, the reference horizon bound and the deduplicated bound
separately. The reference loop is unchanged and already terminates early.
Do not interpret ratios of work bounds as measured acceleration.

--verify-reference computes every original arm independently and compares
the complete canonical reference report, including outcome status, prices,
times, net R, summaries and provenance. Include the additional reference
work in the budget; mismatch rejects the entire result. It shares the
same replay arithmetic and is an equivalence regression, not independent
economic validation.

## Quote quality and limits

Report first/last quote, tick count, maximum observed inter-tick gap,
gaps above policy tolerance, per-symbol outcome status counts and resolved
count. Missing/censored paths stay unresolved; no interpolation, invented
quotes, guaranteed SL/TP fills, or actual feed completeness assertion.
The original provenance validates bytes and declared metadata, not
independent broker identity or historical clock attestation.

Fixed experimental bounds: 32 MiB per input, 20,000 unique observations,
250,000 unique ticks, 30 million conservative replay loop visits
(including optional verification), and 32 MiB output body. Parsing,
sorting, report assembly and bootstrap work are not captured by the loop
visit bound; no hard runtime or memory guarantee. The original
comparative, selection and stress modules keep their existing budgets
and reference execution paths. No automatic integration or migration.

## Use

    python -m scripts.agent_high_performance_replay --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --verify-reference --output indexed-replay.json

New exclusive JSON output. Original input files are read-only. Use an
actual shadow/tick export, not candle snapshots converted into fictitious
quotes. No connection to MetaTrader or trading authority. No actual
account P&L, profitability, official OOS or portfolio execution claims.

    python -m pytest tests/test_agent_high_performance_replay.py -q

Ten synthetic test cases cover reference parity, actual call reuse,
holding deadline boundaries, gap censoring, byte provenance, work budgets
and exclusive export. Runtime throughput has not been benchmarked against
large empirical datasets.

Next: 10.3 Historical Training Dataset Engineering, with separately
pinned evidence, reproducible feature/label provenance and chronological
partition controls.

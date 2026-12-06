# Phase 7C.1 — Research Performance Intelligence

One-shot local research report. Uses one hash-verified journal snapshot for
the semantic evidence and fixed-rule directional comparison. Reports
confusion matrix, directional precision/recall, balanced accuracy, always-up,
always-down and fair-coin reference on the same resolved nonflat windows.
Reports each source/server, symbol and UTC offset independently, and M15/H1/H4
regime groups. Repeated targets within a source are excluded before regime
stratification. Pending, late, flat and conflicting labels are not errors
or hits. Directional metrics are fractions, not percentages.

Daily variability and initial sample floor (100 resolved, 20 per observed
class, 7-day span) are descriptive only; neither a confidence interval nor
a significance test. No independence, calibration, model promotion or
out-of-sample certification claimed. Existing fixed strategy comparator
retains its own opportunity and pairing rules. Do not compare unmatched
raw accuracy across different populations.

Optional isolated cost sensitivity replay consumes four independently
provided original inputs and validates them through the existing replay
engine. BASE/MODERATE/SEVERE net R metrics retain their original assumptions.
They are not linked to the journal checkpoint, account returns, or portfolio
equity. No actual account P&L or trades inferred from candles. No network
or broker access. No new dependencies.

    python scripts/agent_performance_intelligence.py --db research.sqlite --output performance-001.json

Optional flags: --observations --ticks --policy --provenance (all required
together, max 32 MiB each). Output is exclusive. Use a verified copy of the
journal after collection. No changes to the source. Seven regression cases.

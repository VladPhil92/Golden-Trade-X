# GTX 9.12 — Institutional Command Center

A local, operator-run, read-only supervisory report for the GTX 9 research
pipeline. It complements rather than replaces the earlier desktop and
command-center modules. No live service, broker connection, order submission,
background refresh, process control, model promotion or journal mutation.

## Evidence and scopes

The center recomputes the capability registry and rejects missing or
uncatalogued agent modules. Inventory readiness describes source and
declared package metadata only, not successful CI or runtime readiness.
Optional panels are recomputed from original inputs rather than imported
reports:

- Market: pinned 9.2 evidence, 9.3 static workflow, 9.4 dynamic world and
  9.5 unweighted scenario contracts.
- Probability: 9.6 chronological holdout scores and frozen model identity.
- Strategy: 9.7 matched historical net-R and cumulative closed-R drawdown.
- Adversarial: 9.8 paired stress summaries and review flags.
- Decision: 9.9 descriptive criteria and outstanding independent gates.
- Learning: 9.10 separate historical monitoring window and review proposals.
- Execution: 9.11 independently synthetic sizing and lifecycle drills.

The market request and replay plan can refer to different checkpoints.
They are explicitly separate historical scopes, not a shared live snapshot.
The execution panel is synthetic regardless of the historical replay source.
The economic group is all-or-nothing: provide the original plan, shadow
observations, bid/ask ticks, replay policy and provenance together. An
optional monitor checkpoint requires those same inputs. When monitoring is
requested, the experience module exposes its exact recomputed reference
reports so that the center does not repeat the economic replay.
Component and report digests and cross-report bindings are checked; these
are local consistency checks, not external attestation. Missing inputs show
NOT_PROVIDED and missing metrics stay null. Invalid supplied evidence
rejects the report instead of silently replacing it with a successful panel.

## Operator usage

Inventory-only HTML (no journal or other data necessary):

    python -m scripts.agent_institutional_command_center --output institutional-inventory.html

Market and scenarios, on a stable journal copy:

    python -m scripts.agent_institutional_command_center --db research-copy.sqlite --market-request evidence-request.json --output institutional-market.html

Historical economic and monitoring panels (inputs as defined in 9.7 and 9.10):

    python -m scripts.agent_institutional_command_center --db research-copy.sqlite --plan selection-plan.json --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --monitor-checkpoint monitor.json --output institutional-research.html

Add --market-request evidence-request.json and/or --execution-request
synthetic-request.json to the last command if those independent inputs
are available. The execution request follows 9.11. Select a new .json
output path for machine-readable evidence, or .html for a static local
browser view. No automatic opening of files, external scripts, images or
network requests. HTML uses escaped text, a restrictive content security
policy, responsive layout, summary tables and expandable evidence.
A local report may contain sensitive original source metadata; review it
before sharing.

Reports contain the inventory, component evidence or scoped summaries,
review flags and local hashes. No real equity, P&L, actual margin, broker
reconciliation or execution authorization is inferred. The report is a
summary; retain the original replay inputs and detailed component reports
for audit. The inherited replay and journal limits apply. JSON report body
is bounded to 8 MiB, rendered output to 32 MiB, and new outputs are exclusive.
No hard runtime or memory guarantee.

## Validation

    python -m pytest tests/test_agent_institutional_command_center.py -q

Seven synthetic regression cases cover missing inputs, independent market
and execution scopes, insufficient economic evidence, shared reference
recomputation, input rejection, digest/authority rejection, HTML escaping
and exclusive output. CI must pass before integration. Neither synthetic
tests nor a favorable historical review proves profitability or readiness
to trade with real capital.

This completes implementation of the planned GTX 9 research architecture.
The next priority is empirical reconciliation of the capture, scalable
chronological simulation and independent prospective validation, not
automatic order execution.

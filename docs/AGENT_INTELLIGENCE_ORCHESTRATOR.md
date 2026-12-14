# GTX 9.3 — Intelligence Orchestrator

A first bounded static offline research workflow. Reuses the 9.1 registry,
9.2 evidence gateway and existing cognition engine. Not the 7D report
assembler, a live coordinator, LLM, autonomous service or order dispatcher.

## Workflow

1. Parse exact gateway request and optional scenario-assumption bytes.
2. Recompute the local registry and permission plan from the trusted checkout.
   Only the exact perception plan, or perception followed by cognition, is
   accepted. Gateway and orchestrator source inventory must also be ready.
3. Recompute pinned evidence directly from a verified local journal copy.
   Do not accept previously supplied reports or self-declared evidence hashes.
4. Produce the descriptive perception stage from the verified world model.
5. Only if explicitly supplied, evaluate scenario assumptions with the existing
   ResearchCandidate and rank_candidates contracts. Use a causal M15 closed
   price fact for the same symbol, conservative archive receipt timestamp,
   and expiry at the earlier of the next M15 boundary or the gateway ceiling.
6. Bind exact request, assumption, registry and policy hashes, local source
   fingerprints, stage hashes and full cycle digest in an exclusive JSON report.

No automatic execution follows a metadata plan. Fixed reviewed function calls
are compiled into this script; no arbitrary task names, callable resolution,
network, shell, dynamic imports, order submission or journal writes. A rejected
stage aborts the entire cycle before reporting success. No automatic retries,
parallel workers, general failure isolation or background scheduler.

## Operator workflow

From a trusted checkout with Python 3.12, use a verified journal copy after
collection and the explicit pinned request documented in phase 9.2.

    python -m scripts.agent_intelligence_orchestrator --db research-copy.sqlite --request evidence-request.json --output cycle-001.json

Optional cognition requires a separate explicit assumptions JSON:

    python -m scripts.agent_intelligence_orchestrator --db research-copy.sqlite --request evidence-request.json --assumptions assumptions.json --output cycle-002.json

Assumptions schema (illustrative only, not a market estimate):

    {"schema":1,"candidates":[{"id":"example_long","symbol":"BTCUSD","strategy":"example",
      "direction":1,"scenarios":[{"id":"gain","probability":0.55,"gross_r":2},
      {"id":"loss","probability":0.45,"gross_r":-1}],
      "cost_r":0.1,"uncertainty_r":0.2,"tail_r":0.1}]}

All candidate IDs and strategy IDs are lowercase identifiers. Direction is
1 or -1. One to 16 candidates, two to eight unique scenarios per candidate;
probabilities must sum to one. Payoffs are bounded to +/-100 R; costs and
penalties to 0–100 R. Symbols must match the pinned evidence. These are
software input limits, not a trading policy. Assumptions are not inferred
from the market fact, and an exact input hash is not a prospective attestation.
The ranking compares only supplied scenario distributions within the same
symbol, without selecting a strategy; the zero-utility abstention reference
is displayed separately. No claim of calibrated probabilities or positive
economic edge follows from a positive assumed utility.

Input assumptions <=32 KiB; inherited gateway limits apply. Output body
<=4 MiB. These limits do not bound the legacy journal verification's memory
or execution time. Local source fingerprints are not a full dependency
closure, signed release attestation or sandbox. Trust the checkout and use
a stable copy of the journal.

Every output denies privileged authority, verified profitability, official
OOS and live state verification. A historical RESEARCH cycle cannot override
current protective state. No actual account equity or P&L is calculated.

## Tests and next steps

    python -m pytest tests/test_agent_intelligence_orchestrator.py -q

Thirteen synthetic test cases exercise stage order, exact input and result
binding, read-only evidence, invalid inputs, registry denial, gateway failure,
historical prefix isolation, and exclusive output. CI does not establish
market performance.

The next phase, 9.4 Dynamic World Model, should extend the descriptive state
with explicitly causal, reproducible multi-dimensional features and validity
diagnostics, without inventing predictive probabilities. Additional replay,
macro and account adapters require separate evidence contracts.


## Explicit event routing — owner-requested offline preparation

The existing orchestrator gains a bounded event envelope, not a second
orchestrator or autonomous process. Nine fixed routes cover eight functional
groups. Only bar_closed (perception, dynamic world, unweighted scenarios)
and research_assumptions (perception and supplied cognition) can invoke
the existing static historical cycle. The seven remaining event types are
descriptive deferred routes; no RSS fetch, risk reservation, recovery,
execution or journal mutation follows from routing.

Example route-only envelope (timestamp illustrative):
    
    {"schema":1,"event_type":"news_published","decision_at_utc":1797000000,
     "request_sha256":null,"assumptions_sha256":null}

    python -m scripts.agent_intelligence_orchestrator --event event.json --route-only --output route.json

For a bar_closed event supply SHA-256 of the original gateway request and
the identical decision_at_utc; assumptions_sha256 must be null. For
research_assumptions bind the original assumptions bytes too. Invoke with
--event event.json --db research-copy.sqlite --request evidence-request.json
--output event-cycle.json (and --assumptions assumptions.json for cognition).
The existing registry, evidence gateway and fixed adapters still validate
the cycle. No arbitrary adapter names, automatic subscription, retries,
scheduler, network access or order permission. Event labels are operator
assertions, not authenticated events. Route-only status is not registry
approval. The envelope binds the original event and existing cycle digest.
The original non-event CLI remains available.

This isolated offline preparation does not change the Plan Maestro,
14.1/W02 acceptance, sequential gates, permissions or horizon 15.10.
Full regression, exact-head checks and independent review remain required.


## Bounded event batch planning (offline)

A metadata-only batch accepts 1–32 original event envelopes, each at most
4 KiB, within a 128 KiB aggregate budget. The operator supplies explicit
integer budgets of 1–32 candidate cycles and 1–96 candidate adapter calls.
Every input is validated before planning. Repeated identical bytes collapse
to one route with an occurrence count; differently encoded envelopes are
not deduplicated, and no source identity or exactly-once processing is
claimed. Chronological decision cutoff is primary; a fixed diagnostic
event-type priority breaks ties, followed by the exact event digest.
A budget-blocked eligible event blocks all later eligible events, without
skipping to fill remaining capacity. Deferred contracts remain deferred.
The report records planned counts, zero actual adapter calls and a digest.

Use a JSON object containing schema: 1, events (array of original event
JSON strings), max_cycles and max_stage_calls:

    python -m scripts.agent_intelligence_orchestrator --event-batch batch.json --output batch-plan.json

This plan is not a durable queue, scheduler, execution token, resource
reservation, RAM/CPU limit, authenticated event stream or approval. It
does not execute the research cycle, access a journal, connect to MT5 or
call any adapter. The existing explicit one-event research entrypoint is
unchanged. No permission, acceptance criterion or roadmap change.


## Selective capability preflight (offline)

The optional --screen-batch switch recomputes the batch plan from original
event strings, reads the existing catalog and permission policy, and takes
one fresh inventory snapshot. It screens each planned static route against
its exact prerequisite order, allowed planning IDs, source and dependency
readiness, and the evidence gateway/orchestrator. An invalid earlier
eligible event blocks later eligible events in the same batch. Deferred
routes are never promoted. The report binds catalog/policy hashes and
selected source fingerprints, counts selected stage calls and records zero
actual adapter calls. Unselected capabilities are not dispatched.

    python -m scripts.agent_intelligence_orchestrator --event-batch batch.json --screen-batch --output selection.json

The inventory still scans the registered source catalog. Reuse is limited
to this single metadata invocation; no claim of lower RAM, CPU or measured
latency, persistent queue, live resource enforcement or execution authority.
A subsequent explicit research cycle must independently revalidate its
inputs, registry and evidence. No permission or gate changes.


## Explicit fundamental publication review (offline)

An operator-only news review calls the existing official publication ledger
with 1–4 retained snapshot directories and independently retained manifest
SHA-256 pins. The news_published envelope supplies the decision cutoff and
the operator supplies an exact rss- publication ID. The ledger reparses
original RSS bytes, checks complete manifests and rejects snapshots that
were not complete at the cutoff. Exact repeated observations and potential
URL variants remain distinct. Source-based topics are monetary policy,
inflation and employment; this is not article-content or sentiment inference.

    python -m scripts.agent_intelligence_orchestrator --event news-event.json --news-snapshot COPY_DIR MANIFEST_SHA256 --publication-id RSS_ID --output review.json

The review binds the event and recomputed ledger digest, selected publication,
receipt/availability ages and source status. Output is exclusive and must
be outside all evidence directories. No network request, model training,
price impact, asset relevance, surprise, or technical fusion is inferred.
The event label and local pins do not authenticate a market event. The
general event batch route remains deferred; only this explicit read-only
operator command is added. No registry permission, gate or roadmap change.


## Aligned technical and fundamental context (offline)

An explicit operator review recomputes the existing bar_closed research
cycle and official publication review at the same decision cutoff. It
requires original pinned gateway request bytes, both event envelopes,
a stable historical journal copy, 1–4 original RSS snapshot directories
with retained manifest pins, and a selected observed publication ID.
A mismatched cutoff or request pin is rejected before either adapter.
A snapshot completed after the decision cutoff is rejected. A publication
first observed after the market observation but by the decision cutoff
is marked as such, never backdated into the market features.

    python -m scripts.agent_intelligence_orchestrator --db research-copy.sqlite --request evidence-request.json --market-event market-event.json --event news-event.json --news-snapshot COPY_DIR MANIFEST_SHA256 --publication-id RSS_ID --output aligned-context.json

The output binds the original event and request hashes and embeds both
recomputed reports. The existing technical cycle is unchanged; news is
not injected into features, model scores or hypotheses. A shared cutoff
does not establish causal price effects, asset relevance, calibrated
sentiment, source authenticity, news completeness or predictive value.
No network retrieval, training, scheduler, trade, or change to permissions
or gates. This is isolated offline preparation, not 14.2/14.3 acceptance.


## Explicit session memory review (offline)

The operator may request a read-only semantic experience report at one
retained journal checkpoint and the matching session_closed decision
cutoff. The request contains schema:1, checkpoint (seq and event_hash),
decision_at_utc, server, symbol, offset_seconds and max_rows (1–100).
The journal verifies its entire local chain; only the pinned prefix
enters the existing semantic evaluator. The selection is restricted to
the exact source/symbol/offset. The report counts all matching statuses,
resolved hits and misses, and returns at most the requested number of
recent observations. Pending and conflicting outcomes are not scored.

    python -m scripts.agent_intelligence_orchestrator --db research-copy.sqlite --event session-event.json --memory-review memory-query.json --output memory-review.json

The new output binds the query, route, semantic report and checkpoint.
It is not a new journal entry, an independently authenticated session
boundary, a learned model, an actual trade or a measure of net P&L. The
semantic evaluator's M15 directional hypotheses are not the integrated
scenario engine's full predictive contract. Prefix limits and output
row limits do not bound the legacy full-chain verification's RAM/CPU.
No automatic dispatch, training, model promotion or risk/authority change.


## Explicit frozen-model drift review (offline)

The orchestrator exposes the existing 12.2 same-model drift review via
one operator-only command. It requires original preserved evidence,
the original dataset request, and retained manifest, request and 11.5
experiment digests. Three chronological checkpoints are mandatory.
The adapter reconstructs the existing historical experiment and checks
its retained digest, verifies source and checkpoint binding, and retains
the canonical drift report. It maps blocked evidence, configured drift
alerts and no configured alert to three descriptive review dispositions.
No alert is not validation. The existing sample floors, thresholds and
model policy are unchanged.

    python -m scripts.agent_intelligence_orchestrator --drift-bundle evidence-pilot --request dataset-request.json --expected-manifest-sha256 MANIFEST_PIN --expected-request-sha256 REQUEST_PIN --expected-experiment-sha256 EXPERIMENT_PIN --output drift-review.json

Reconstruction may reproduce historical model fits in memory if the
existing experiment permits them; this is not incremental retraining or
automatic adaptation. Do not run on an active capture computer. The
session memory's directional hypotheses and the 12.2 probability models
remain separate populations. No new candidate, promotion, model write,
training authorization or live execution. Champion–Challenger remains
a separate reviewed contract. Output is exclusive outside the bundle.
No automatic event dispatch, change to permissions, gates or roadmap.


## Explicit Champion–Challenger review (offline)

An operator-only adapter reuses the existing 12.5 paired historical
comparison. Supply original and later preserved bundles with retained
manifest pins, original dataset request and comparison request with
their retained byte digests. The comparison request binds the original
experiment report and a later checkpoint. Existing sample floors,
embargo, frozen pair, loss thresholds and block checks remain unchanged.

    python -m scripts.agent_intelligence_orchestrator --original-bundle evidence-original --original-sha256 ORIGINAL_PIN --later-bundle evidence-later --later-sha256 LATER_PIN --request dataset-request.json --expected-request-sha256 DATASET_PIN --comparison-request comparison-request.json --comparison-request-sha256 COMPARISON_PIN --output paired-review.json

The adapter validates component digest, source, retained pins,
checkpoint, fixed policy and denial flags. A bounded summary contains
sample, loss metrics and review checks, not the full paired ledger;
its digest references the underlying report. For the full ledger use
the existing 12.5 command with the same retained inputs. Blocked or
insufficient evidence stays blocked; a review candidate remains an
operator review, not model promotion. Historical reconstruction may
reproduce original fits, never fit on the comparison window. No
automatic dispatch, strategy change, network, live execution or gate
changes. Do not run on an active capture host.

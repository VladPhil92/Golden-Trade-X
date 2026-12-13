# GTX-FIO Phase 4C — Official publication context

One-shot, optional public RSS ingestion from the Federal Reserve monetary-policy press-release feed and BLS CPI/employment situation feeds. Source registry is fixed to the official published HTTPS URLs:
- https://www.federalreserve.gov/feeds/press_monetary.xml (listed at https://www.federalreserve.gov/feeds/feeds.htm)
- https://www.bls.gov/feed/cpi.rss
- https://www.bls.gov/feed/empsit.rss (listed at https://www.bls.gov/feed/)

No accounts, keys, subscriptions, external model inference or broker access. This module is not a scheduler and has no order interface. Existing MT5 capture, journal and approved historical calendar are unchanged. It does not affect the running Windows research session.

## Operation

Run manually from the project root, after testing the module. Use new paths; existing outputs are never overwritten.

    python scripts/agent_official_context.py capture --output-dir official-context-001
    python scripts/agent_official_context.py report --snapshot-dir official-context-001 --as-of UTC_EPOCH_SECONDS --output official-context-report.json
    python scripts/agent_official_context.py enrich --snapshot-dir official-context-001 --market-bundle NEW_CAPTURE/market-bundle.json --as-of CAPTURE_EPOCH_SECONDS --output enriched-world-report.json
    python scripts/agent_official_context.py calendar-status --contract config/economic_calendar.v1.json --as-of UTC_EPOCH_SECONDS --output calendar-status.json

Replace the placeholder epochs with actual Unix seconds. Capture the context first, then obtain fresh market data. The as-of time must be at or after the completed news snapshot, with fresh market series and receipt times no later than as-of. Do not attach newly retrieved news to an earlier archived decision. The enriched output is a separate research artifact; do not overwrite an existing market-bundle, world-report or capture manifest. This phase does not automatically write the enriched output to the episodic journal or semantic evaluator.

## Evidence and quality

Each response is retrieved with normal HTTPS certificate validation, no redirects, a 10-second socket timeout and a 1 MB response limit. The fixed registry rejects other item origins; article URLs are metadata, never followed. Raw response bytes and hashes, receipt times and parser counts are retained; manifest is written last. Incomplete folders are not valid snapshots. Reparse and verify on read. XML is UTF-8, RSS 2-style; DTD/entities and unsupported formats fail closed. A provider may change its format or deny access. No live provider response is asserted by unit tests. Source failures and malformed individual items are represented separately. Each feed may be stale after an hour; older publication metadata expires after seven days. An empty feed is not evidence of absence of news, and even three healthy feeds do not prove coverage.

The feed timestamp is a publication time, not the date of the underlying economic observation or a proven original release vintage. The event_at field represents publication of the announcement itself. RSS headlines and article URLs are retained separately from context entries. No external text is executed, no inferred sentiment or economic surprise is produced, and no number is inferred from a headline. This module exports NEWS_EVENT entries in the existing perception schema with null values. It cannot attest historical release vintages, source authenticity against a local writer, or live sentiment. A fixed headline classification does not change price-based hypotheses. Revisions may have new identities; do not count different publications as statistically independent.

Calendar status checks the approved contract's declared coverage, not schedule authenticity or upcoming announcements. The existing 2021–2025 contract is historical; no extrapolation or schedule fabrication. New verified calendar snapshots require the existing review/freeze workflow. No changes to official campaign contracts.

## Next gates

Verify actual provider responses from the operator environment, add release-specific numerical parsing with vintage and revision provenance, obtain a current future calendar via official sources, add source freshness and cross-source conflict monitoring, and integrate a separately versioned context observation into the memory pipeline. Then use causally aligned features for frozen out-of-sample calibration. No trading permission, model training or automatic promotion is implemented.

## CMI-02.1 — Separate bounded foreground campaign

See [scheduled official publication capture pilot](AGENT_OFFICIAL_CONTEXT_CAMPAIGN.md). The original one-shot adapter remains unchanged. No automatic service or operational permission is introduced.


## CMI-02 — Preparatory isolated RSS worker

A new explicit library function, capture_snapshot_isolated, runs the
existing fixed-source capture CLI as a separate Python process, without
shell, standard input or captured output. It requires a new destination
under an existing caller-owned parent and an explicit UTC deadline.
The subprocess timeout is at most 120 seconds and also bounded by the
remaining deadline (one-second reserve); Python subprocess.run kills
and waits for the direct child after a timeout. This does not bound
OS process creation, arbitrary filesystem delays, or descendants.
The parent rechecks exact manifest and raw-source bytes, inventory,
parse results and chronology through the existing publication ledger,
then checks the deadline again. No failed/partial artifact is adopted
as a successful observation; no retry, deletion or silent repair.
The caller must preserve incomplete evidence for inspection.

Thirteen regression instances are defined: eleven simulated subprocess
cases and two offline tests launching an actual Python child. The latter
exercise direct-child timeout/confirmed exit and canonical fixture snapshot
verification. CI must still execute these tests; they do not demonstrate
real provider availability or a hard deadline for process creation. The worker is now connected to the schema-2 campaign scheduler through
an explicit --isolated-worker option on step/run, retaining the existing
--acknowledge-public-rss requirement. The parent passes the smaller of
slot end and attempt start + 121 seconds as an exclusive deadline,
checks again after snapshot verification, persists the clock and only
then commits a receipt. The child timeout is also limited to 90 seconds
by default. A failed attempt blocks subsequent acquisition; preserve
original files and do not retry or remove locks automatically. Legacy
mode remains the default and schema-1 campaigns cannot use isolation.
Four additional scheduler regression cases cover three-slot deadlines,
failed attempts, verification overrun and schema-1 rejection. No campaign
is started here. Exact-head and post-merge checks and review remain
required before any separately approved real-provider pilot.
No change to MT5, sources, credentials, quotas, training or orders.


## CMI-02 — Local persistence failure isolation

Transport and parser failures remain source-level UNAVAILABLE observations.
A failure opening, writing, flushing, syncing or closing a retained RSS
file instead aborts the whole snapshot: preserve the incomplete directory
and previously written bytes, do not retry or treat it as a finalized
snapshot. The producer checks write length and syncs each successful
response before publishing the manifest exclusively through the existing
local report publication helper. Publication uses a temporary file and
same-filesystem hard link, with no overwrite; failure is explicit and
the raw observations remain retained. This is not a power-loss durability
guarantee or recovery authorization. Use a supported local filesystem.
No provider, timeout, cadence, parser, permission or source registry
change. Seven offline regression instances cover storage failure modes,
manifest publication failure and successful replay with the existing
ledger. Real provider and Windows/MT5 resource acceptance remain separate.


## CMI-02 — HTTP transport framing

The existing fixed HTTPS sources remain unchanged. The reader rejects
duplicate or malformed Content-Length, declared empty/oversized bodies,
unsupported content encodings and ambiguous transfer framing before
reading. Identity content and ordinary chunked transfer are supported;
a declared length must match the returned bytes. Reads remain bounded
to MAX_BYTES+1 with the existing socket timeout. HTTP protocol exceptions
are classified as source-level failures, not a successfully captured
empty feed; no retry, URL expansion or automatic activation is added.
Eighteen offline fixture cases cover valid framing, header rejection,
body size mismatch and source isolation on an incomplete HTTP read.
They do not demonstrate live endpoint availability, actual network
framing coverage, quotas or resource acceptance on Windows/MT5.

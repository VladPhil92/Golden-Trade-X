# GTX CMI-02.1 — Scheduled official publication capture pilot

Owner phase 14.1, preparatory to [CMI proposal PR #285](https://github.com/VladPhil92/Golden-Trade-X/pull/285). Independent of the MT5 worker and active capture. Reuses [official context](AGENT_OFFICIAL_CONTEXT.md) and its fixed three-source HTTPS allowlist. No external provider expansion, article following, paid data, broker connection or trading authority.

An operator explicitly initializes a dedicated directory and future UTC-aligned five-minute plan (1–144 slots, at most 12 nominal hours). Retain the exact plan hash separately. Each step attempts at most one current slot, with at least 120 seconds remaining. It writes an attempt marker before network access, retains the existing raw snapshot, verifies the manifest and records a receipt. A completed attempt may contain zero available feeds; OBSERVED means attempted/retained, not market coverage. Expired windows are MISSED; no backfill or retry. A partial attempt, stale cooperative lock, manifest mismatch or time regression relative to retained observations blocks subsequent reads. Reconstruct and reparse original snapshots on each step. Retain receipt/manifest hashes separately if independent integrity is required.

The optional finite foreground loop sleeps to the next boundary, stops on errors or operator interruption, and returns the full slot inventory. Launch within five minutes of the planned start or explicitly resume a reviewed complete directory. No automatic restart, Windows task installation, daemon, process-wide lock across different directories or hard HTTP deadline: the adapter has socket timeouts, not a total wall-time bound; an overrun is rejected only after return. No protection against privileged local rewrites, untrusted clock changes before a first retained attempt or power-loss durability. Do not run concurrent campaigns or interfere with active capture. Long-term persistent scheduling, process isolation, resource measurements and real provider tests are still required. At most three bounded responses per attempted slot; review storage and provider terms before live use.

CLI (replace the placeholders; do not run against active evidence):

    python -m scripts.agent_official_context_campaign init --directory NEW-DIR --start-utc FUTURE-UTC-EPOCH --slots 12
    python -m scripts.agent_official_context_campaign run --directory NEW-DIR --expected-plan-sha256 RETAINED-PIN --acknowledge-public-rss

Use step instead of run for a single explicit invocation. No external requests happen during initialization or synthetic tests. Tests cover scheduled execution, missing and late slots, duplicates, incomplete attempts, tampering, locks, rollback, overruns, unavailable feeds and invalid plans. Exact-head CI and independent review required; no real provider test is claimed. Next CMI package: retained external source registry and a causal publication ledger (deduplication/vintages), followed by numerical release parsing and technical/fundamental fusion. Preserve GTX 15.10, permissions and gates.

## CMI-02.3 — Offline publication ledger

Use stable copies of retained completed snapshots and separately retained manifest hashes with [the publication memory reader](AGENT_OFFICIAL_PUBLICATION_LEDGER.md). No changes to capture cadence or active journals.

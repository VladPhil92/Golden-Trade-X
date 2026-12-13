# Offline audit of the retrospective fundamental seed
Date: 2026-12-13. Auxiliary research package associated with 14.1/CMI, not a new numbered phase. PR #334 is merged. The existing official RSS adapter already supports three fixed official sources, a bounded campaign, a descriptive registry, and a causal publication ledger; see AGENT_OFFICIAL_CONTEXT.md and PRs #286–289, #304, #307, #333, #335, #336. Do not build a duplicate acquisition stack.

## Run only as an offline development check
From the repository root:
```text
python -m scripts.audit_fundamental_research_seed
python -m pytest -q tests/test_audit_fundamental_research_seed.py
```
The audit reads only the committed research seed, emits deterministic counts and SHA-256 to stdout, and does not contact the internet or write a database. It reuses strict JSON validation from agent_memory. No MarketFact or trading candidate is emitted; no import into the causal ledger is provided. The allowed metadata schema is deliberately specific to this seed version, not an authorization allowlist for HTTP retrieval. Unknown sources or fields require review rather than automatic acceptance.

Expected seed inventory: 10 quarantined records; 3 without declared publication dates; 7 records each mentioning XAUUSD, BTCUSD and BTCUSDT (overlapping labels, not 21 independent observations); 0 eligible for causal replay. This is structural validation, not verification of factual accuracy, actual provider availability, source rights, timestamp authenticity, original release vintage or economic relevance. The three missing dates are not filled in. Even dates present do not prove information was actually observed at that time. A monthly reference period is not a release date.

The test cases cover duplicate IDs/keys, malformed chronology, missing or fabricated availability metadata, schema changes, source origin mismatches, malformed facts, non-finite values and attempted promotion. CI and review of the exact candidate remain required. No new provider or local campaign is initiated, no schedule or active capture is modified, and no dependent phase is unfrozen.

## Next conditional step
Once appropriate owner approval and the governing acceptance gates permit it, review the actual source documents and usage terms, collect an independently retained public RSS pilot using the existing 14.1 adapter, and distinguish source metadata from numeric releases and archival vintages. Use the existing ledger and registry rather than new schedulers. A later causal research dataset must have independently established availability and receipt provenance; it must not promote this retrospective file by editing flags. Preserve 14.1/W02/#302 acceptance requirements and horizon 15.10.

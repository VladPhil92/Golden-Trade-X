# GTX 14.3 — Offline retained scale evidence screen (A2/A3)

Independent reader for the two-file ZIP produced by #240. Does not require
extracting the archive, invoking pytest, accessing MetaTrader, or importing
the production trading stack. Requires the ZIP's independently retained
SHA-256 plus expected checkout SHA (the actual merge checkout on a PR,
not automatically its head), run ID, attempt, and explicit 4 or 100 mode.

    python -m scripts.agent_campaign_scale_evidence_verify --artifact scale.zip --expected-zip-sha256 PIN --checkout-sha SHA --run-id ID --attempt 1 --scale 100

Exit 0 means the retained bytes and claimed identity passed the local
structural screen, not CI authenticity or campaign acceptance. Exit 2
means rejected evidence. No automatic order authorization or promotion.
The two exact JUnit test identities must be present without skips, errors,
or failures. The reader binds the XML bytes to their declared digest,
rejects extra files, limits sizes before reading, and distinguishes 4
from 100. Reviewers must independently confirm the run and checkout in
GitHub, preserve the associated log (which includes actual report digests
and adversarial case count), and inspect the full-scale resource budget,
same-policy replay, and independent review. The ZIP alone cannot prove
the number of actual tested origins or authenticate the GitHub source.

Twelve lightweight regression cases include wrong SHA/scale, repinned
bad XML, failed resource observations, archive inventory and byte limits.
No production logic, thresholds, permissions or workflow edits. Separate
from pending #239–241. Full 100-origin execution remains operator action.


## Retained reconciliation summary (producer PR #245)

The optional JUnit property `gtx_scale_reconciliation_v1` is checked when
present, even without a strict flag. For new-format artifacts use
`--require-reconciliation` to reject absent summaries. Older artifacts
remain readable in the default structural mode, which does not claim
reconciliation verification. The property must occur exactly once in
the original-evidence scale test case, have bounded strict JSON, and
match the expected mode: observed, signed and resolved counts equal the
declared scale; one missing commitment preserves the denominator and
suppresses conditional scores; four adversarial cases and receipt
tampering rejection are recorded; repeat report digests agree; and no
authority or acceptance is claimed. The four-origin status must remain
review-required, whereas the 100-origin synthetic status is predictive
screen scored. Unknown fields, duplicate keys, invalid digests and
contradictory claims are rejected even if the enclosing ZIP is repinned.

These checks validate internal consistency, not CI origin or actual
reconstruction of the reported digest. They do not substitute for the
full independently reviewed 100-origin run or economic evidence.
The verifier works independently on older artifacts; strict mode for
real new-format artifacts requires integration of the producer #245.
New regressions use synthetic ZIPs, not a claimed scale execution.


## Strict evidence envelope and test hierarchy

For the existing V1 producer contract the outer evidence record and
resource profile must each contain exactly the fields emitted by the
producer. Unexpected fields, including claims of economic acceptance or
profitability, are rejected rather than returned inside a successful
screen. Missing fields are also rejected. No valid V1 producer field is
removed and existing required values and bounds are unchanged. Future
schema evolution requires an explicit versioned contract.

The two expected JUnit cases must be direct children of the one suite;
nested suites, nested cases and arbitrary wrappers around cases cannot
stand in for the producer's two test results. Existing checks for the
reconciliation property, failures, skips, identities, digests and byte
limits remain in force. Nine additional negative synthetic regressions
exercise unknown/missing fields and nested structures with recomputed
archive and XML digests. These controls establish structural consistency
only, not independent authentication, actual execution or profitability.


## Explicit economic evidence mode (producer #253)

Use the same command with `--economic` to screen the separate V2
economic workflow's artifact. This mode requires the distinct economic
resource model, exact economic test identities and one mandatory
`gtx_economic_scale_reconciliation_v1` property on the scale case.
The predictive mode remains the default; its legacy artifact support
is unchanged. A property from the other mode is rejected. The expected
mode must be selected by the reviewer, never inferred from ZIP contents.

Economic 4 must remain blocked; economic 100 must claim a scored
synthetic comparison. The missing-quote case must retain the observed
denominator, report exactly one missing group, suppress aggregates and
retain the same cost policy. Both report digests must be distinct valid
non-placeholder SHA-256 values. These are retained test claims, not
independently reconstructed economic reports. No new financial,
acceptance or order authority is inferred. Synthetic ZIP regressions
cover contradictory counts, statuses, policy, digests, missing or
misplaced properties and cross-mode confusion. Existing byte limits,
strict envelopes and JUnit hierarchy remain unchanged.

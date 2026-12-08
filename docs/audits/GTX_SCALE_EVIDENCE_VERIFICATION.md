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

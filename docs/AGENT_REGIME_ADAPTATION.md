# GTX-QRL 8B.6 — Market Regime Adaptation

Frozen offline directional selector from the verified SQLite journal and
the existing archived strategy comparator. Context is the ordered M15,
H1, H4 regime triple (up/down/range or transition/volatility spike).
Keep broker server, instrument and offset separate. Do not interpret
context as a future regime or an authenticated market classification.

Training uses only resolved nonflat comparator targets available by the
pinned checkpoint. Scores on identical opportunities are +1 hit, -1
miss, 0 abstention. Choose a positive static rule on training evidence
and override only when an eligible contextual rule strictly improves its
training utility on the same context. Unknown or insufficient contexts
fall back to the frozen static rule. No static rule means no selection.
Training requires 200 resolved opportunities, 30 each direction, 30
signals and seven days of span. Context requires 50 opportunities,
10 each direction, 20 signals and three days. These provisional floors
are not statistical power calculations.

Evaluation reproduces the exact frozen artifact, reconciles every used
training row against later evidence, and fails closed if evidence changed.
Apply a 24-hour embargo from training cutoff. Require 100 resolved
holdout opportunities, 20 per class and seven days of span before showing
matched adaptive/static/world-model baseline utility and accuracy.
Per-context results are descriptive. Unknown, late, flat, conflicting,
and missing outcomes are never counted as zero. No inference of missing
legacy session slots. R1 schedule validated when present.

Commands from the repository root, using a verified copy after collection:

    python -m scripts.agent_regime_adaptation --db research.sqlite --output frozen-regime.json --checkpoint-seq SEQ --checkpoint-hash HASH freeze
    python -m scripts.agent_regime_adaptation --db research.sqlite --output regime-evaluation.json --checkpoint-seq LATER_SEQ --checkpoint-hash LATER_HASH evaluate --artifact frozen-regime.json

Explicit pins and exclusive new output. Limits: 10,000 comparison
windows and 16 MiB artifact; whole journal verification is not hard
memory/time bounded. Eight synthetic tests. No new dependencies.
This is a directional benchmark, not the economic matched tick
comparison of 8B.4/8B.5, not an executable EA, and not proof of
profitability, significance, historical source authenticity or live
strategy adaptation. No automatic promotion, orders or terminal access.

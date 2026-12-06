# Phase 4B — Semantic evidence from the existing local memory

This PR also integrates the four MT5 connector changes from PR #109. That PR merged into the phase-3b development branch after the parent PR #108 merged into main; its changes were not on main at the time this branch was created. No MT5 order logic is changed.

The existing four-attempt local session archives capture_manifest, perception and original_report in the CYCLE journal events with reason MARKET_OBSERVATION_ARCHIVED. This reader consumes the same schema, without migration, writes to SQLite or simulated accounting. It verifies the journal chain, reproducibility of each original report, capture completeness, server labels and recorded clock checks. It cannot authenticate the broker or guarantee historical candle completeness. It does not read credentials or connect to a terminal.

Run with the existing journal path and a new output filename:

    python scripts/agent_semantic_memory.py --db agent-memory.sqlite --output semantic-report.json

The first full M15 candle beginning strictly after as_of is the fixed research target. Its open-to-close direction is compared with the supported CONTINUATION_UP or CONTINUATION_DOWN hypothesis. This is not entry-to-exit P&L, an executable price or a test of the legacy strategies. The observation must have been archived strictly before target start. The target bar must be received in a later archive from the same server, symbol and clock offset, after target close. Earlier partial candles do not qualify. Conflicting later OHLC observations exclude the target. Flat targets, non-directional hypotheses, retrospective imports and pending observations are reported separately and excluded from the directional-accuracy denominator. Exact archived events are identified by their journal IDs and hashes, and repeated observations of the same latest M15 bar are excluded.

The report contains evidence rows, target/availability times, grouped counts and descriptive accuracy, plus the journal checkpoint. No fit, probability calibration, model update, trading, real performance estimate or automatic promotion is implemented. All sample sufficiency flags remain false regardless of count. Overlapping contexts and selection bias mean observations are not independent. The experiment is exploratory; do not tune the target or thresholds against these results and claim out-of-sample evidence. Gaps, broker timestamps and historical receipts remain unverified. The initial capture imported after its target start is explicitly retrospective.

The reader can inspect history after a stop without changing state; it does not resume market collection. Use an explicit output path that does not exist. Keep the data local and do not commit journal or captured account data. The full journal is validated on every report and is suitable for bounded research; indexed, externally anchored archival remains future work.

Next: independent data provenance and normalized broker ticks, predeclared labeling policies, purged rolling training/calibration and frozen OOS, cost-aware baseline comparisons and risk reservation/reconciliation. Macro/news data ingestion and authenticated external sources remain separate work. Human-approved model promotion only.

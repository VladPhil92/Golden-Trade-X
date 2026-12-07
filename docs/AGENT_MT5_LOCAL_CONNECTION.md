# Phase 4A — Local XM DEMO data connection

Run on the operator's Windows computer with the intended XM DEMO terminal open. Python IPC uses the current terminal account; no credentials are supplied, and no order functions are present. MetaTrader initialize may launch a terminal when necessary. Use an explicit terminal path when multiple installations exist. Keep external Python automatic trading disabled in Tools > Options > Expert Advisors. Do not enable DLL imports or WebRequest for this connector.

From the repository root:

    py -3.12 -m pip install MetaTrader5
    py -3.12 scripts/agent_mt5_capture.py diagnose

The diagnostic checks account type, connection, disabled external Python trading, symbol presence and last tick time; prints only the last four account digits. If necessary use --terminal with full terminal64.exe path before diagnose. Show exact broker symbols in Market Watch; override using --symbols GOLD BTCUSD before the subcommand.

Capture after confirming the intended account, replacing placeholders locally:

    py -3.12 scripts/agent_mt5_capture.py --server YOUR_DEMO_SERVER --login YOUR_DEMO_NUMBER capture --server-offset-seconds 0 --output-dir capture-001

The output directory must not exist. Files: market-bundle.json, world-report.json, capture-manifest.json. Use only closed bars (position 1 onward), actual receipt times and explicitly normalized timestamps. Broker alignment and session gaps are not independently attested. Gaps are counted in schema 2, not filled with artificial data; stale latest bars remain rejected. A Saturday capture may have stale GOLD and available BTCUSD depending on broker hours. Partial data is not a complete capture or permission to trade.

No macro/news provider connection is implemented in this phase. Future: explicit public HTTPS feeds and FRED/ALFRED releases, original vintage and publication timestamp provenance, reconciled financial snapshot, schema-2 runtime ingestion, actual quote replay, independent model calibration and memory learning. No scheduled process or execution permission. The capture outputs are local files; do not commit account or raw financial data. Do not share credentials. CI uses a fake terminal, not actual XM authentication.

## Observed XM clock discrepancy

On 2026-12-05, the local XMGlobal-MT5 6 DEMO diagnostic observed BTCUSD raw tick time 1796523134 versus PC epoch 1796515935, difference +7199 seconds. This is consistent with a +7200 second raw offset and a one-second-old tick, not proof of a permanent server offset. For this session only, use capture --server-offset-seconds 7200 --bars 32 --output-dir capture-001. The connector checks a fresh BTCUSD reference tick before and after capture, rejects corrected ticks outside 0–60 seconds age, and records both observations. Other servers may require zero or a different offset. Do not infer offset from stale quotes or apply a fixed offset across daylight saving transitions. Nonzero-offset captures are restricted to a 14-day window, still not historically attested. Verify host UTC independently and broker timezone/calendar before historical validation. Schema 2 allows consistent shifted candle grids, including H4; schema 1 retains the UTC-aligned contract. No resampling or missing bar fabrication.


### Capture-wide clock chronology (GTX 14.1 corrective maintenance)

The bounded one-second reference retry never accepts a future quote. In
addition, one nondecreasing integer-second host-clock sequence now spans
the initial reference check (including retries), every market-series
receipt, the final reference check and the final capture timestamp.
A sampled regression at any stage aborts the capture before publishing
an artifact; equal timestamps remain valid. This is a local sampled
chronology check, not independent UTC attestation or proof that no
unobserved clock jump occurred between reads. The manifest schema, strict
offset/freshness contract, read-only DEMO permissions and existing
journals are unchanged.

Four parameterized rejection cases cover regressions across the initial
check, inter-series reads, final reference and publication boundaries;
one positive case covers equal/increasing samples. Synthetic fixtures
do not establish actual Windows/MT5 stability.

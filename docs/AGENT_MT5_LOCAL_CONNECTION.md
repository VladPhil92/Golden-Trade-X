# Phase 4A — Local XM DEMO data connection

Run on the operator's Windows computer with the intended XM DEMO terminal open. Python IPC uses the current terminal account; no credentials are supplied, and no order functions are present. MetaTrader initialize may launch a terminal when necessary. Use an explicit terminal path when multiple installations exist. Keep external Python automatic trading disabled in Tools > Options > Expert Advisors. Do not enable DLL imports or WebRequest for this connector.

From the repository root:

    py -3.12 -m pip install MetaTrader5
    py -3.12 scripts/agent_mt5_capture.py diagnose

The diagnostic checks account type, connection, disabled external Python trading, symbol presence and last tick time; prints only the last four account digits. If necessary use --terminal with full terminal64.exe path before diagnose. Show exact broker symbols in Market Watch; override using --symbols GOLD BTCUSD before the subcommand.

Capture after confirming the intended account, replacing placeholders locally:

    py -3.12 scripts/agent_mt5_capture.py --server YOUR_DEMO_SERVER --login YOUR_DEMO_NUMBER capture --output-dir capture-001

The output directory must not exist. Files: market-bundle.json, world-report.json, capture-manifest.json. Use only closed bars (position 1 onward), actual receipt times and UTC timestamps from the official API. Broker alignment and session gaps are not independently attested. Gaps are counted in schema 2, not filled with artificial data; stale latest bars remain rejected. A Saturday capture may have stale GOLD and available BTCUSD depending on broker hours. Partial data is not a complete capture or permission to trade.

No macro/news provider connection is implemented in this phase. Future: explicit public HTTPS feeds and FRED/ALFRED releases, original vintage and publication timestamp provenance, reconciled financial snapshot, schema-2 runtime ingestion, actual quote replay, independent model calibration and memory learning. No scheduled process or execution permission. The capture outputs are local files; do not commit account or raw financial data. Do not share credentials. CI uses a fake terminal, not actual XM authentication.

# UI-02 — Assemble Windows benchmark evidence

GTX 15.7. Baseline c92cffaa6e6dac75c0de6a072bd557d65af7e7c1. The existing collector and evaluator are integrated. This package joins their local outputs, not a measurement or native shell. PRs #273–276 were open at inspection.

Use an isolated checkout and do not interfere with active capture. Follow [Windows collection](WINDOWS_COLLECTION.md) and [evidence intake](EVIDENCE.md). The optional Qt dependency still needs separate version/license approval. Start with the existing evidence template, fill environment, both toolkit versions, exact Python versions and actual rendered-frame cold-start and navigation timings, but leave status NOT_MEASURED and all four resource arrays empty in the working metadata file. That partial file is not evaluable on its own.

Once all four actual collector outputs exist, with correct operator-verified candidate and mode assignments:

    py -3.12 -m dashboard.benchmark.assemble metadata.json --tkinter-idle tk-idle.json --tkinter-refresh tk-refresh.json --pyside6-idle qt-idle.json --pyside6-refresh qt-refresh.json --output assembled.json

The assembler requires distinct regular files, rejects reuse, identical validated sample arrays even with different JSON formatting, and populated resource arrays, validates the result with the existing evaluator, writes a new file exclusively and prints the diagnostic report. A malformed or incomplete input does not create an output. It does not authenticate measurements, distinguish mislabeled candidate/mode files, verify the workstation, select a toolkit, or accept UI-02. Identical arrays are conservatively rejected even if independently collected; retain the originals, review the cause and recollect rather than modifying samples to pass. Nonidentical arrays do not establish independent provenance. The collector arrays lack candidate/mode metadata; the operator must verify file assignment against retained logs. Numeric targets are diagnostic only. Keep all operator metadata and raw measurements local; no secrets or capture data.

    python -m pytest tests/test_dashboard_benchmark_assembly.py tests/test_dashboard_benchmark_evidence.py -q

Twelve new synthetic test cases are defined. Windows runtime, actual performance, original asset approval, native accessibility/DPI, license review and independent acceptance remain pending. No changes to production dependencies, capture, trading, workflows, permissions or roadmap.

## Native full envelopes

The collector can now emit RESOURCE_RUN_COMPLETE native envelopes. Use four native files from the same protocol; the assembler checks candidate/mode, scope, processor count, timing consistency and extra memory observations, then validates the ordinary sample arrays. Diagnostic-only and incomplete envelopes are rejected. Legacy arrays remain supported only as a separate all-legacy campaign. Record the native GUI-process-only scope (launcher excluded) in the measurement method and preserve raw envelopes; assembled records do not include their extra counters or attest provenance. Do not label the GUI-only results as total deployment footprint or substitute them for independent acceptance.

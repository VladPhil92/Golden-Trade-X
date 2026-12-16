# CEP-04C — Offline monitor adapter candidate

Base 6b62f49a68ad2db9b4645bdfa9b949293bc63f1a (#371 merged; postmerge
workflows pending at initial inspection). The adapter binds canonical
resource_trace to the CEP-04B append-only journal with injected probe,
clock and sleep, a fixed five-second cadence and a maximum of 90 samples.
It publishes a sample acknowledgement only after the journal append
returns successfully. Missing or out-of-policy values are retained then
raise a review-required error; this does not terminate a collector.
A failed probe, write, acknowledgement or final verification leaves an
unsealed prefix. No resume, retries, automatic cleanup or process control.
Full completion verifies the canonical report and cross-checks each
receipt and metric before sealing. A seal does not authenticate the host
or certify continuous coverage or physical durability.

Eleven synthetic test instances prepared, including interruption,
resource alerts, fsync failure, callback failure and no overwrite.
Run: python -m pytest -q tests/test_cep04_monitor_adapter.py

The candidate is not wired into any CLI, real host probe, runtime or
collector. No new acquisition, orders, training or authority. #302 / 14.1
remains DEFERRED. Require prior postmerge success, exact-head CI, review,
Windows tests and a separate process-control contract before activation.

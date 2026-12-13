# UI-03 — Diagnostic Center preparation

Independent offline UX preparation associated with GTX 15.7; not a new numbered phase or an operational integration. 14.1/W02/#302 remains the active critical-path phase. PR #339 is separate and this package does not depend on its files.

The existing scripts/agent_system_health.py is the authority for the LOCAL_SYSTEM_HEALTH_V1 descriptive flags. The new dashboard/diagnostic_guidance.py provides 15 typed bilingual synthetic examples with a title, interpretation, and conservative review guidance. It does not import the monitor, parse actual reports, sample resources, detect MT5 connectivity, classify actual incidents, restart processes or change risk. Examples are explicitly marked synthetic with unknown connection, null observation time and all recovery, resource and order permissions false.

The examples distinguish missing CPU/RAM/disk measurements from zero; brief CPU samples from sustained load; unknown process identity from confirmed collector exit; journal integrity from source authentication; blocked sessions from stopped processes; late and missing observations from confirmed disconnection. Preserve original evidence and never automatically delete locks, retry, fill gaps or terminate the collector.

Run from repository root:

    python -m pytest -q tests/test_dashboard_diagnostic_guidance.py

50 cases defined: 30 example/language combinations, 15 translation checks, one isolation check, three invalid-input checks, one parity test against the existing pure assess function using synthetic inputs. No probes are invoked. CI and independent review required; no actual incident or Windows performance result claimed.

Future actual report ingestion requires source-specific validation, timestamp and checkpoint reconciliation, UI-02 acceptance, and relevant operational gates. No changes to runtime, capture, workflows, credentials, external dependencies, permissions or horizon 15.10.

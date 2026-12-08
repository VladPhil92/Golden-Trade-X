# Native GUI functional smoke — UI-02

GTX 15.7 independent preparation, baseline eb36c1bc37c538f78ff60fff3416ccc22bb5ab56. Optional explicit diagnostics added to the two existing benchmark candidates; no new dependency or framework selection. Neither command connects to MT5 or reads account or capture data.

From the separate test checkout, once this change is integrated and reviewed:

    py -3.12 -m dashboard.benchmark.tk_candidate --smoke

For the optional Qt candidate only after isolated dependency approval and installation:

    <isolated-python.exe> -m dashboard.benchmark.qt_candidate --smoke

The Tk diagnostic invokes each of the 12 navigation buttons, checks the table item count, refreshes the two fixture frames and verifies the chart coordinate count. The QML diagnostic verifies the repeater items and title bindings, both list model frames and the fixture chart point count, then requests chart repaint. It does not verify physical paint completion. Successful diagnostics print a JSON summary with a full fixture digest, no framework selection and no operational authority. Failure exits nonzero. The default interactive launch is unchanged. Use the original visual operator check as well.

These are functional software diagnostics, not a resource benchmark, accessibility audit, render verification, 72-hour test or evidence of Windows acceptance. No process is launched by the other candidate, no persistent settings or files are written. No actual native GUI run was performed at this commit. Headless CI and existing fixture tests cannot substitute for the local run. Run in the separate checkout only if it does not interfere with capture.

Continue the [benchmark protocol](README.md) for actual measurements, the manual rendered-frame timing method, packaging and licenses. The owner and independent reviewer must review brand and toolkit evidence before dependent UI-03 integration. No new GTX phase.

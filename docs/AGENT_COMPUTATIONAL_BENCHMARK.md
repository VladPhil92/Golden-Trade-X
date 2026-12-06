# GTX 11.4 — Computational Performance Benchmarking

Offline, operator-run profiling on existing immutable research inputs.
Do not run while the capture is active on the same computer. No broker
connection, live journal writes, external package installation or orders.

## Workloads

Replay: provide the four original observation, quote, policy and provenance
files. Validate the original byte-bound input and indexed work estimate
before measuring. Compare the reference report and indexed report on the
same data; require canonical equality of the indexed reference body and
the original report on every trial, including the optional traced pass.
Alternate order across trials. Report measured median reference/indexed
wall-time ratio, not a guaranteed acceleration. Both measurements include
their respective parsing and report generation; the indexed report adds
diagnostics, so this is not an isolated replay-loop microbenchmark.

Research: provide a verified 11.1 preservation bundle, independently
retained manifest digest and original 10.3 dataset request. Bind every
checkpoint and source, copy the journal privately, and profile preservation
verification, dataset construction, advanced feature extraction and
ML benchmark separately. Reuse the same pinned dataset and features within
each trial. Check inter-stage digests and unchanged snapshot bytes.
Audit contradictions block dependent stages. If sample floors fail, the
ML stage measures insufficiency screening, not model training. Report
actual partition sizes, matrix width when available and training status.
No automatic checkpoint selection or financial validation.

## Measurement contract

One to three timed trials; garbage collection before each call and no
warmup. Wall clock uses perf_counter_ns and process CPU uses
process_time_ns. Record individual trials and minimum, median and maximum.
CPU includes native work charged to this process; it is not a CPU utilization
percentage. Result serialization, digest comparison and shared research
setup are outside the measured calls. Require identical canonical result
digests across repetitions. A nonreproducible result rejects the benchmark.

Optional --trace-python-memory adds one separate tracemalloc pass per
measured stage. Peak bytes count Python-traced allocations during the call,
not preexisting inputs, native NumPy/XGBoost allocations, total RAM or
whole-process RSS. Tracing is excluded from timed trials and is stopped even
on errors. Results are host-specific; no isolated subprocess, hardware
normalization, guaranteed speedup, extrapolated scalability or hard timeout.
Report OS, architecture, Python, logical CPUs and available package versions.
Inherited limits apply, plus 60 million aggregate replay horizon visits
across all reference/indexed trials and 512 KiB report.

## Usage

    python -m scripts.agent_computational_benchmark --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --repeats 3 --output replay-performance.json

    python -m scripts.agent_computational_benchmark --bundle evidence-pilot --expected-manifest-sha256 RETAINED-DIGEST --dataset-request dataset-request.json --repeats 3 --trace-python-memory --output research-performance.json

Either or both complete workload groups may be supplied. Use actual
retained artifacts. Output is a new exclusive JSON file outside preserved
evidence. Keep the report and original inputs for reproduction. Timing
values naturally differ across runs; the report digest binds the actual
measurement record, not a prediction of runtime.

    python -m pytest tests/test_agent_computational_benchmark.py -q

Seven synthetic regression cases cover measured replay parity, work bounds,
repeat-result identity, pinned research, insufficient/blocked evidence,
trace cleanup and exclusive output. CI required before integration.
No benchmark on the operator's real host or real market evidence is implied.

Next: GTX 11.5 Model Training & Comparative Evaluation, using preserved,
sufficient historical evidence and controlled original checkpoints.

# GTX 11.5 — Model Training & Comparative Evaluation

Operator-run historical three-window experiment on a verified 11.1
preservation bundle. Reuse 10.3 causal dataset construction, 10.4 frozen
preprocessing and 10.5 fixed model families. The existing MT5 execution
experiment registry remains separate; this is a probability experiment,
not a strategy tester result.

## Evidence and selection

Require the original dataset request with all three checkpoints and its
independently retained exact-byte SHA-256, plus the retained preservation
manifest digest. Verify the bundle, copy the snapshot privately, bind
each checkpoint to the same source and exact verified prefix, and block
dependent experiments if the anchor requires review. Preserve the
original 24-hour embargo and label availability rules. No automatic
checkpoint choice or revision. The identity hash binds the preservation
manifest, exact request digest and fixed logical policy, not an attested
release or trusted timestamp.

Training, validation (the dataset's evaluation partition), and final
test (monitor partition) must each meet their existing sample floor.
At least 200 resolved training origins, 100 validation and 100 final
origins, minimum class/binary counts 30/20/20 and seven-day span per
partition. These are screening thresholds, not a power guarantee.
No classifier fit if any floor fails. Frozen preprocessing uses only
resolved training rows. Fit the four ML families once, each with separate
primary and expansion classifiers, and reconstruct the two statistical
references from training only.

Rank all six candidates solely on validation by the sum of multiclass
and binary log loss. Break ties by the declared candidate order (Laplace,
GTX conditional, logistic, RF, gradient boosting, XGBoost). Fixed
hyperparameters are inherited from 10.5. No refit after selection. Score
only the chosen model and the two reference models in the final window
(deduplicated if the chosen model is a reference). Do not rank on final
scores or modify the experiment after inspection and call it untouched.
The final sample floor does gate whether the experiment runs; the
final labels are used for final scoring but never model selection or fit.

Record frozen preprocessing, selection digest, training and validation
row digests, configuration, environment, final metrics, paired loss
reductions and final probability ledger. Bind final predictions to exact
origin IDs, decision time, scenario horizon, contract hash and separate
subsequent label witnesses. This prepares a future economic integration
without interpreting a forecast as an executable trade. No model pickle,
native model file or deployment artifact; fitted objects remain in memory.
Fixed seeds and package versions do not guarantee cross-host equivalence.

## Usage

    python -m scripts.agent_model_training_experiment --bundle evidence-pilot --expected-manifest-sha256 RETAINED-BUNDLE-DIGEST --dataset-request dataset-request.json --expected-request-sha256 RETAINED-REQUEST-DIGEST --output model-experiment.json

Use actual retained digests and original requests. Exclusive new output
outside the preservation directory, up to 16 MiB. Inherited dataset
and matrix limits; no hard runtime guarantee. The report digest binds the
actual experiment. Retain original inputs separately. No independent
preregistration attestation, source authentication, profitability,
calibration certification, official OOS, model promotion or order access.

    python -m pytest tests/test_agent_model_training_experiment.py -q

Six synthetic regression cases include real candidate fits, final label
isolation, chronological boundaries, insufficient evidence, digest/source
binding and exclusive output. Full CI required before integration.

Next: 11.6 Model-to-Strategy Economic Integration. Match frozen final
predictions with original shadow replay opportunities and training-only
economic payoff estimates; no final-return-based strategy selection.

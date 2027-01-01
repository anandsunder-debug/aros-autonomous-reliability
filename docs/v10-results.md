# AROS v0.10 — Results

CI run results are authoritative after the workflow completes. This file will be
updated with observed results, not anticipated performance.

## Evidence status
Implementation and test coverage are defined in `docs/v10-protocol.md`.
The benchmark is synthetic and uses evaluator-private fault labels. No
production validity or causal superiority is claimed.

## Required reporting
Report top-1/top-3 localization, top-3 root recall, recovery by action budget,
healthy false intervention, mean action count and partial recovery for each
held-out seed and topology size.

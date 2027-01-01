# AROS v0.7 results

## CI verification
- GitHub Actions run: [#50](https://github.com/anandsunder-debug/aros-autonomous-reliability/actions/runs/53143000159)
- Run ID: 53143000159
- Conclusion: success
- Test suite: 35 passed in 8.95s
- v0.7 benchmark artifact: `aros-v07-100` uploaded successfully.

## Held-out results
Calibration seed: 2027. Selected threshold: **0.70**. Fixed comparator threshold: **0.65**. Each held-out cohort contains 100 scenarios (80 fault, 20 healthy).

| Held-out seed | Policy | Precision | Recall | False alarms | Mean warning lead (ticks) |
|---|---|---:|---:|---:|---:|
| 13101 | Fixed 0.65 | 1.000 | 1.000 | 0 | 0.8125 |
| 13101 | Calibrated 0.70 | 1.000 | 1.000 | 0 | 0.5375 |
| 14103 | Fixed 0.65 | 0.988 | 0.988 | 1 | 0.7722 |
| 14103 | Calibrated 0.70 | 0.988 | 0.988 | 1 | 0.4051 |
| 15107 | Fixed 0.65 | 1.000 | 1.000 | 0 | 0.8125 |
| 15107 | Calibrated 0.70 | 1.000 | 1.000 | 0 | 0.5250 |

## Interpretation
The calibration procedure selected a higher threshold but **did not improve precision, recall or false-alarm counts** on any held-out cohort. It reduced mean warning lead in all three cohorts. Therefore v0.7 demonstrates a functioning telemetry-trend forecasting and calibration pipeline, but does **not** demonstrate an improvement over the fixed-threshold comparator. This is a useful negative result, not evidence of predictive superiority.

## Evidence limits
All pressure trajectories and fault onset labels are synthetic. The predictor is a one-step linear extrapolator. Threshold calibration is performed once on a separate cohort and frozen for held-out evaluation; this is not continual online learning. A warning is not a remediation or recovery claim. No Kubernetes, EKS, Tomcat, IBM MQ or production telemetry is connected. Results do not establish causal understanding, production predictive validity or superiority over production monitoring systems.

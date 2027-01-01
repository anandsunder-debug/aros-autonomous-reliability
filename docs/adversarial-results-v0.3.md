# AROS adversarial evaluation results (v0.3)

Run command: `python -m aros_mvp.adversarial --episodes 100 --train-seed 2027 --heldout-seeds 3101 4103 5107`.

Each cohort contains 80 fault scenarios and 20 healthy controls. Policies are replayed on the same scenario definitions. Thresholds for the predictive and reactive baselines are tuned on the calibration cohort and frozen for the three held-out cohorts.

## Held-out results

Fault recovery rate (percent), with percentile-bootstrap 95% intervals:

| Held-out seed | AROS | Tuned predictive | Tuned reactive | No action |
|---|---:|---:|---:|---:|
| 3101 | 11.25% [5.0, 18.8] | **48.75% [37.5, 60.0]** | 20.0% [11.3, 28.7] | 0% [0, 0] |
| 4103 | 3.75% [0, 7.5] | **37.5% [27.5, 48.7]** | 8.75% [2.5, 16.3] | 0% [0, 0] |
| 5107 | 11.25% [5.0, 18.8] | **48.75% [38.8, 60.0]** | 23.75% [15.0, 33.8] | 0% [0, 0] |

All four policies had 0% false interventions on the 20 healthy controls in each cohort. This is a small, constructed control set and not a reliable real-world false-positive estimate.

## Fault-type recovery on held-out cohorts

- AROS: cascading dependency 11–22%; database saturation 0–15%; partial network degradation 0%.
- Tuned predictive: cascading dependency 44–70%; database saturation 67–85%; partial network degradation 0%.
- Tuned reactive: cascading dependency 19–41%; database saturation 7–30%; partial network degradation 0%.
- No action: 0% for all three fault types.

The zero recovery on partial network degradation is important: the benchmark's generic scale-out action does not resolve the network-error component. This exposes an action-to-fault mismatch rather than a reason to tune the threshold further.

## Other findings

- Ineffective actions occurred in 6%, 13% and 10% of held-out policy-episodes for seeds 3101, 4103 and 5107 respectively. The scenario-level failed-action probability is 12%; observed rates vary by seed.
- Mean normalized action cost was 0.8 units per episode for each acting policy because each acted in all 80 fault scenarios; no-action cost was zero.
- Recovery stability equals the recovery rate because recovery is defined as three consecutive SLO-compliant ticks.
- Tuned predictive consistently outperformed the current AROS threshold rule on all three held-out seeds.

## Interpretation

This experiment **does not support a claim that the current AROS policy is superior**. It shows the opposite: the current AROS trigger is too late/too restrictive for these simulated dynamics, while the calibration-tuned predictive baseline generalizes better across the three held-out simulator seeds. It also shows that the generic scale-out action cannot recover the network-degradation fault class.

Next engineering work should be fault-aware action selection (e.g. distinct bounded interventions for worker/dependency pressure, database saturation and network degradation), plus larger independently generated cohorts and clustered uncertainty analysis.

## Limitations

Synthetic benchmark only; no production telemetry, Kubernetes or real infrastructure actions. The same simulator family defines both calibration and held-out cohorts. Confidence intervals are episode bootstrap intervals and do not account for seed-level clustering. No causal claim is made.

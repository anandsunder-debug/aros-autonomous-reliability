# Benchmark results — seed 2027

## Run configuration

- Scenario definitions: 100
- Fault scenarios: 80
- Healthy controls: 20
- Policies: AROS, fixed-threshold, random intervention, no action
- Policy-episodes: 400
- Ticks per episode: 12
- One intervention maximum per policy-episode

## Results

| Policy | Fault recovery rate | Healthy false-intervention rate | Interventions / 100 episodes | Median recovery tick | Mean latency |
|---|---:|---:|---:|---:|---:|
| AROS | 100% | 0% | 80 | 4 | 81.59 ms |
| Fixed threshold | 100% | 0% | 80 | 9 | 113.53 ms |
| Random intervention | 50% | 100% | 100 | 6 | 131.88 ms |
| No action | 0% | 0% | 0 | — | 337.75 ms |

AROS prediction coverage was 100% on the 80 fault scenarios, with a median lead of 2 ticks.

## Interpretation

Within this exact synthetic model and seed, AROS and fixed-threshold remediation both recovered all fault episodes, but AROS reached the three-sample recovery criterion earlier (median tick 4 versus tick 9). The random baseline intervened in every healthy control and recovered only half of fault episodes. No-action recovered none.

## Critical limitation

These results are **not evidence that AROS is superior in production**. The benchmark encodes the fault trajectory, thresholds, and intervention effect in code. AROS policy and simulator dynamics are therefore structurally coupled. The benchmark has no external workload calibration, no blinded independent evaluator, no held-out tuning, no confidence intervals, and only one seed. The 100% result is a synthetic reference result, not a general reliability claim.

## Next evidence gate

Use multiple fault families and independent simulator parameterization; tune policies on a training seed set and evaluate on held-out seeds; add bootstrap confidence intervals and equal-action-budget comparisons; then introduce a separate evaluator process and adversarial observation-leakage tests.

# Seeded benchmark protocol (v0.2 milestone)

## Objective

Compare the AROS telemetry-triggered remediation policy against three simple baselines on a reproducible synthetic cohort.

## Cohort and replay design

- Default cohort: 100 scenario definitions generated with seed 2027.
- 80 fault scenarios and 20 healthy controls.
- Each scenario is replayed under all four policies, yielding 400 policy-episodes.
- The scenario definition (fault/control flag, severity, fault onset) is held constant across policy replays.
- Each episode runs for 12 discrete ticks.
- One bounded scale-out intervention is permitted per policy-episode.

## Policies

1. `aros`: telemetry threshold policy with a precursor prediction at tick 2 and intervention when queue, latency and error thresholds are exceeded.
2. `fixed_threshold`: later, more conservative threshold trigger.
3. `random_intervention`: intervention at a seeded random tick from 4 through 8; it is intentionally a weak baseline and may intervene on healthy controls.
4. `no_action`: never intervenes.

## Metrics

- Fault recovery rate: share of fault scenarios achieving three consecutive SLO-compliant samples.
- Healthy false-intervention rate: share of healthy controls receiving an action.
- Interventions per 100 episodes.
- Median recovery tick among recovered fault episodes.
- Mean latency across ticks and episodes.
- AROS prediction coverage and median prediction lead, reported separately from recovery.

SLOs in this synthetic harness: latency <= 100 ms, error rate <= 1%, queue depth <= 25.

## Reproduction

```bash
python -m pip install -e ".[test]"
pytest -q
python -m aros_mvp.benchmark --episodes 100 --seed 2027 --output artifacts/benchmark-100.json
```

## Evidence boundary

This is a deterministic synthetic policy comparison, not a production workload replay. The simulator's action effect and failure dynamics are assumptions encoded in this benchmark. Policies are not tuned using held-out data. The random baseline is deliberately simple. The 80/20 cohort is constructed, not sampled from an incident population. No confidence intervals, causal claims, or production generalization are asserted. AROS prediction coverage is a simulator-known precursor metric, not an externally validated forecast score.

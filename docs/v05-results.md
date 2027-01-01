# AROS v0.5 — held-out topology benchmark results

**CI run:** [#39](https://github.com/anandsunder-debug/aros-autonomous-reliability/actions/runs/53142542929)  
**Commit:** b4ce8991580111d09be9b020af676f0c2fdb8dc5  
**Test suite:** 30 passed  
**Artifact:** [aros-v05-100](https://github.com/anandsunder-debug/aros-autonomous-reliability/actions/runs/53142542929/artifacts/18402552229)

## Benchmark configuration
- Three held-out seeds: 9203, 10211 and 11213.
- 100 scenarios per seed: 80 fault scenarios and 20 healthy controls.
- 30-node directed dependency graph, 50 edges.
- 20 multi-root fault scenarios per cohort.
- Policies: AROS v0.5, reactive local-pressure, generic scale, no action.

## Observed recovery rates

| Held-out seed | AROS v0.5 | Reactive local | Generic scale | No action |
|---|---:|---:|---:|---:|
| 9203 | 63.75% | 60.00% | 60.00% | 0% |
| 10211 | 63.75% | 57.50% | 57.50% | 0% |
| 11213 | 66.25% | 63.75% | 63.75% | 0% |

Healthy false interventions were 0% for all four policies in the constructed healthy controls.

## Interpretation
AROS v0.5 outperformed the two acting baselines in all three held-out cohorts by 2.5 to 6.25 percentage points. This is an encouraging simulator result, not evidence of real-world superiority. The gain is modest and requires paired statistical analysis, broader topology families, component-level localization accuracy, and stress tests with correlated and overlapping faults.

The mean reported recovery tick is 1.0 for the acting policies. Fault pressure is present from the first simulated tick and a successful action can restore the synthetic SLO state immediately; the recovery definition then confirms three consecutive healthy ticks. This is not a real-world time-to-repair measurement.

## Limitations
- All topologies, telemetry propagation and action effects are synthetic.
- AROS chooses one target and performs one intervention per episode, even when two roots are present.
- The structural score is a heuristic using local pressure and downstream reach, not a learned causal or graph-inference model.
- Action effectiveness is a scenario-level evaluator-private flag.
- Bootstrap intervals resample episodes; they do not model seed-level clustering or paired scenario uncertainty.
- The 20 healthy controls per cohort are too few to establish a reliable production false-positive rate.
- No Kubernetes, EKS, Tomcat, IBM MQ, cloud infrastructure or production resource is connected or changed.

## Next experiment
v0.6 should focus on root-cause localization and multi-action planning: evaluate whether the selected intervention target overlaps the hidden root set, measure top-k localization, compare one-action and constrained multi-action plans, and introduce topology perturbations and unseen graph families. Keep the evaluator isolated from controller inputs.

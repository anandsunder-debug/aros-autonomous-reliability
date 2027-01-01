# AROS v0.10 — Held-out structural intelligence results

**CI run:** [#87](https://github.com/anandsunder-debug/aros-autonomous-reliability/actions/runs/53145524061) — successful.  
**Artifact:** `aros-v10-evaluation` (GitHub Actions artifact ID `18404250953`).  
**Evidence class:** synthetic simulator only.

## Experiment

- Three held-out seeds: 16127, 17129, 18131.
- Two topology sizes: 20 and 50 nodes; 30-node v0.5 topology was not reused.
- Six cohorts, 100 scenarios each: 80 fault scenarios and 20 healthy controls per cohort.
- 20 two-root fault scenarios in each cohort.
- Same scenario cohort compared with action budgets of 1, 2 and 3.
- Total: 600 scenario definitions, each replayed under three budgets (1,800 policy episodes).

## Results by topology and seed

Each cell is recovery rate / top-1 hit / top-3 root recall / healthy false-intervention rate.

| Topology | Seed | 1 action | 2 actions | 3 actions |
|---|---:|---:|---:|---:|
| 20 nodes | 16127 | 67.5% / 100% / 100% / 0% | 80.0% / 100% / 100% / 0% | 80.0% / 100% / 100% / 0% |
| 20 nodes | 17129 | 71.3% / 100% / 100% / 0% | 88.8% / 100% / 100% / 0% | 88.8% / 100% / 100% / 0% |
| 20 nodes | 18131 | 58.8% / 100% / 100% / 0% | 68.8% / 100% / 100% / 0% | 68.8% / 100% / 100% / 0% |
| 50 nodes | 16127 | 66.3% / 100% / 94.4% / 0% | 77.5% / 100% / 94.4% / 0% | 77.5% / 100% / 94.4% / 0% |
| 50 nodes | 17129 | 63.8% / 100% / 98.8% / 0% | 76.3% / 100% / 98.8% / 0% | 76.3% / 100% / 98.8% / 0% |
| 50 nodes | 18131 | 65.0% / 100% / 96.9% / 0% | 76.3% / 100% / 96.9% / 0% | 76.3% / 100% / 96.9% / 0% |

## Findings

1. **Two-action budget improved simulated recovery in all six cohorts.** Relative to one action, recovery increased by 10.0–17.5 percentage points.
2. **Three actions did not improve recovery over two.** The additional budget increased mean action count but produced no additional recovery in any cohort. This suggests a useful policy question: stop at two unless new evidence justifies a third intervention.
3. **No healthy-control interventions were observed** across the six cohorts and three budgets (360 healthy-control replays).
4. **Top-1 hit was 100% in every cohort**, while top-3 root recall ranged from 94.4% to 100%. This is not evidence of real-world root-cause accuracy: the simulator gives root nodes a strong direct pressure signal (severity 0.75–1.15) while descendants receive a weaker propagated signal (0.30 × severity). The benchmark therefore makes root localization structurally easy and does not test ambiguous or confounded telemetry.
5. **Multi-root recovery remains incomplete with one action.** Partial recovery ranged from 3.7% to 8.7% of fault episodes under the one-action budget, and was zero under the two- and three-action budgets in this simulator.

## Critical limitations

- The root-cause ranking is the v0.9 deterministic heuristic, not a learned or calibrated model.
- Root labels are evaluator-private, but the synthetic telemetry encodes a strong local root signature. The controller does not receive root IDs, yet the benchmark's observation model makes localization unusually easy.
- The action-effect model is synthetic and assumes selected targets are mitigated when the scenario-level action-effective flag is true.
- The reported recovery check is an immediate synthetic SLO check, not a sustained independent operational recovery measurement.
- Top-1/top-3 metrics are hit/recall measures, not precision-calibrated confidence or causal attribution.
- Confidence intervals are not reported for v0.10; the six cohorts are not independent replications of a real production environment.
- No live Kubernetes/EKS, Tomcat, IBM MQ, database, cloud or real MIG remediation capability was connected.

## Conclusion

v0.10 demonstrates a repeatable **simulated action-budget trade-off**: two actions outperform one, while a third adds no measured recovery benefit. It does **not** validate root-cause localization in real systems or establish production recovery superiority. The next experiment should deliberately weaken or remove the simulator's direct root signature, add telemetry noise and confounding, and test unseen graph families before treating localization accuracy as meaningful.

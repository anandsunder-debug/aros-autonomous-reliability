# AROS v0.11 — Results

**Status:** CI run #95 completed successfully.  
**Evidence class:** synthetic simulator only.

Run: [GitHub Actions #95](https://github.com/anandsunder-debug/aros-autonomous-reliability/actions/runs/53146125668)

The experiment used held-out seeds 19139, 20143 and 21149; topology sizes 20 and 50; layered and hub graph families; 100 scenarios per cohort (80 fault, 20 healthy); and action budgets 1 and 2. Observation corruption included pressure noise (sigma 0.16), 10% missing samples, 10% delayed samples and confounding symptoms.

Across the 12 topology/seed cohorts at budget 1:
- Structural recovery ranged from **12.5% to 23.75%**.
- Reactive recovery ranged from **7.5% to 20%**.
- Structural top-1 localization ranged from **25% to 45%**.
- Healthy false-intervention rate ranged from **15% to 65%**.

At budget 2, structural recovery ranged from **21.25% to 33.75%**. Structural policy was not uniformly better than reactive; some cohorts had reactive recovery above structural recovery. Larger 50-node cohorts had particularly high healthy false-intervention rates (50–65% at budget 1).

## Interpretation

The unchanged v0.9 structural ranker is not robust enough under ambiguous, corrupted telemetry. Top-1 localization is weak and healthy false interventions are far above the desired ≤5% target. Increasing action budget improves synthetic recovery in many cohorts but is not a safe substitute for diagnosis; it can increase unnecessary intervention exposure.

## Engineering consequence

AROS must support abstention, explicit action allowlists, evidence quality and freshness checks, and independent recovery verification. v0.12 introduces the runtime/policy foundation, not a claim that these weaknesses have been solved.

## Limitations

All results are synthetic. Topology, fault propagation, observation corruption and remediation effects are simulator assumptions. The deterministic ranker is not a calibrated probability model. These results do not establish production accuracy, MTTR, reliability improvement or superiority.

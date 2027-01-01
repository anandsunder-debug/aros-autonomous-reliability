# AROS v0.10 — Structural Intelligence Evaluation Protocol

## Objective
Measure whether the v0.9 telemetry/topology ranker localizes hidden synthetic
root causes and whether bounded multi-action plans change simulated recovery.

## Evaluation design
- Held-out seeds: 16127, 17129, 18131.
- Unseen topology sizes: 20 and 50 nodes (v0.5's original reported topology was 30).
- 100 scenarios per cohort: 80 fault and 20 healthy controls.
- Fault scenarios contain one or two evaluator-private root causes.
- Action budgets: one, two or three component targets.
- Same scenario cohort is replayed for each action budget.

## Metrics
- Top-1 localization hit: at least one true root in the first ranked position.
- Top-3 localization hit: at least one true root in the first three ranked positions.
- Top-3 root recall: fraction of true roots present in the first three positions.
- Fault recovery rate: synthetic SLO state is healthy after effective selected actions.
- Healthy false intervention rate: any action selected in a healthy control.
- Mean action count and partial-recovery rate.

## Information boundary
The controller sees topology and node telemetry only. Hidden root IDs and action
effectiveness are read by the evaluator after the controller's ranking and plan
have been produced. Root labels are included in episode output strictly as
evaluator evidence, not as controller inputs.

## Interpretation limits
The current ranker is a deterministic heuristic inherited from v0.9. The
simulator's telemetry propagation and action effects are synthetic. Recovery
checks are not independent real-world observations and do not establish causal
remediation efficacy. This benchmark is intended to expose localization and
action-budget tradeoffs, not to prove production reliability.

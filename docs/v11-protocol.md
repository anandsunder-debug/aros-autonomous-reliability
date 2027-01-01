# AROS v0.11 — Adversarial observation and topology protocol

## Objective
Test whether v0.9 structural ranking retains value when direct root telemetry is
attenuated and observations are noisy, missing, delayed, or confounded.

## Design
- Held-out seeds: 19139, 20143, 21149.
- Topology sizes: 20 and 50 nodes.
- Topology families: layered and hub; both are distinct deterministic DAG
  constructions, rather than the v0.10 backbone/skip-edge graph.
- 100 scenarios per cohort: 80 faults and 20 healthy controls.
- One or two hidden fault roots; evaluator-only action effectiveness.
- Action budgets: one and two targets.
- Default observation corruption: pressure noise sigma 0.16, 10% missing
  samples, 10% delayed samples, and 16% per-node confounding injection.
- The root's direct pressure signature is attenuated before telemetry is exposed.

## Compared policies
- Structural: v0.9 topology-aware ranker applied to perturbed observations.
- Reactive: highest observed local pressure candidates.
- No action: baseline evaluator outcome.

## Information boundary
The controller-facing ranker receives only NodeSignal telemetry and the public
DAG edges. Root IDs and action effectiveness are not arguments to the ranking
or candidate-selection functions. The evaluator uses roots only after selection.

## Metrics
Recovery, top-1 localization, top-3 root recall, healthy false intervention,
and selected-root hits. Recovery is an immediate synthetic post-intervention
SLO check, not a real MTTR measure.

## Evidence limits
This is a synthetic stress test, not production validation. Noise, missingness,
delay, confounding, topology and remediation semantics are model assumptions.
The benchmark does not establish calibrated confidence, causal attribution,
statistical generalization, or superiority in real infrastructure.

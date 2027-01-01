# Evidence and safety boundary

## What this MVP demonstrates

A deterministic synthetic episode in which the agent receives a telemetry-only observation, records a prediction before the configured fault onset, waits for degraded telemetry, invokes one allowlisted simulator action, and has an evaluator verify the action receipt and sustained recovery.

## What the evidence does not demonstrate

- Production reliability or production-safe remediation.
- Isolation of the evaluator as a security boundary.
- General predictive accuracy across workloads or topologies.
- Causal superiority over no-action or alternative-action baselines.
- Kubernetes, cloud, Prometheus, Tomcat, IBM MQ, database, or network integration.

## Evaluation invariants

1. Agent inputs contain telemetry fields only; simulator ground truth is not passed to the agent.
2. Actions must be in the simulator allowlist and must return an execution receipt.
3. Recovery is evaluated from simulator-side state, not the agent's claim.
4. The event ledger verifies a SHA-256 hash chain over recorded events.
5. A passing run is scoped to the exact synthetic scenario and seed/configuration used.

## Next validation steps

- Move the evaluator into a separately executed process/container with a one-way evidence channel.
- Add healthy controls and multiple fault families.
- Compare no-action, fixed-threshold, random equal-budget, and AROS policies.
- Run repeated seeded episodes and report confidence intervals and false-intervention rates.
- Add explicit rollback and action-budget tests before connecting any external actuator.
- Keep all external actuation disabled until policy, authorization, audit, and rollback controls are independently reviewed.

# AROS v0.9 — Structural Control Plane

## Scope
v0.9 introduces telemetry-only root-cause hypothesis ranking, bounded multi-action
planning, and a simulation-specific provider contract. It is deterministic and
simulation-only. It does not introduce a learned neural model or production actuator.

## Decision path
1. Accept per-node telemetry and directed topology.
2. Rank root-cause hypotheses from local pressure, downstream pressure and affected reach.
3. Build at most three component-specific actions, with a default policy cap of two.
4. Dispatch sequentially through an allowlisted provider interface with idempotency keys.
5. Stop on the first provider error or non-execution and preserve all receipts.
6. Do not claim recovery. Only AREIL's independent evaluator may certify sustained SLO recovery.

## Provider semantics
The included MIGSimulationProvider is a local simulation provider behind the AROS
provider interface. It demonstrates bounded action execution, idempotent duplicate
handling, provider rejection and timeout injection. It is not a deployed MIG
capability server and does not extend the upstream MIG gateway. The prior upstream
MIG HTTP integration remains transport/acknowledgement evidence only.

## Safety envelope
- Maximum three actions; default two.
- One action per target in a plan.
- Component-specific allowlisted actions only.
- No delete, data mutation, credential, or irreversible operation.
- Sequential dispatch; stop on first failure.
- No automatic retry after timeout because outcome may be ambiguous.
- Provider receipts prove simulated execution only, not service recovery.
- Production actuation remains disabled.

## Evaluation requirements
Tests cover topology-informed ranking, component-specific planning, healthy no-op,
plan bounds, duplicate idempotency, provider rejection, partial plan, and timeout.
A future benchmark must compare top-k root localization and recovery against
single-action and existing v0.5 policies across held-out graph families and seeds.

## Evidence boundary
Synthetic telemetry, pressure-relief estimates and provider effects are simulator
assumptions. Scores are ranking heuristics, not calibrated probabilities or causal
effects. No production validity, real MIG provider deployment, or operational
recovery is claimed.

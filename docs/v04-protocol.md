# AROS v0.4 — fault-aware structural intervention protocol

## Objective
Test whether a telemetry-only controller can distinguish three synthetic failure signatures, choose a fault-specific bounded action, estimate relative action value using transparent counterfactual scores, and verify sustained recovery.

## Controller
1. Observe latency, error rate, queue depth and CPU utilization.
2. Classify a fault hypothesis using explicit telemetry rules and confidence.
3. Calculate heuristic counterfactual scores for worker scale-out, database load shedding and network rerouting.
4. Fail closed when confidence is below 0.8 or no SLO is breached.
5. Execute at most one simulated allowlisted action per episode.
6. Evaluate recovery independently using the simulator's private scenario state.

## Test cohorts
Held-out seeds 6101, 7103 and 8107; 100 scenarios per seed by default; 80 fault scenarios and 20 healthy controls. Compare AROS v0.4 with the v0.3 tuned predictive rule, tuned reactive rule and no-action policy. No v0.4 parameter tuning is performed on held-out seeds.

## Fault-specific actions
- Cascading dependency: scale worker replicas.
- Database saturation: shed database concurrency.
- Partial network degradation: reroute away from the degraded path.

The action effects are synthetic. Counterfactual scores are transparent heuristic estimates, not learned causal models or empirical intervention effects.

## Acceptance and interpretation
Report recovery by fault class, false intervention on healthy controls, ineffective actions, action cost and 95% episode-bootstrap intervals. A successful run does not prove production readiness, external validity or causal superiority. The same simulator family generates all cohorts; confidence intervals do not account for seed clustering.

## Reproduction
```bash
python -m pip install -e ".[test]"
pytest -q
python -m aros_mvp.v04 --episodes 100 --heldout-seeds 6101 7103 8107 --output artifacts/aros-v04-100.json
```

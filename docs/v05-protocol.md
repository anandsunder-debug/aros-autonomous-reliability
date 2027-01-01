# AROS v0.5 — topology-aware structural intelligence

## Objective
Evaluate whether a telemetry-only controller can use dependency topology to prioritize likely intervention points under multi-hop propagation, shared downstream dependencies and simultaneous faults.

## Synthetic system
Directed acyclic service graph with a connected backbone and skip dependencies. Supported sizes are 20, 30 and 50 nodes. Components include network, API, worker, database and cache. Each cohort contains 80% fault scenarios and 20% healthy controls; some fault scenarios contain two simultaneous root faults.

## Controller
1. Observe per-node latency, error rate, queue depth and CPU.
2. Combine local pressure with downstream affected-structure signals.
3. Rank intervention candidates and select a component-specific allowlisted action.
4. Execute one simulated intervention, then evaluate sustained recovery independently.

The controller is not passed root IDs, fault classes or action effectiveness. These are private to the simulator/evaluator.

## Comparators
- AROS v0.5 structural candidate ranking.
- Reactive local-pressure selection.
- Generic scale action.
- No action.

## Evidence limits
All graph propagation, telemetry and intervention effects are synthetic. Structural scores are heuristic, not a validated causal model. Bootstrap intervals resample episodes and do not account for seed clustering. This benchmark does not establish production readiness, real-world fault localization, or superiority over external systems.

## Reproduction
```bash
python -m pip install -e ".[test]"
pytest -q
python -m aros_mvp.v05 --episodes 100 --heldout-seeds 9203 10211 11213 --topology-size 30 --output artifacts/aros-v05-100.json
```

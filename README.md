# AROS — Autonomous Reliability Operating System (MVP)

A simulation-first, deterministic reliability prototype. It contains benchmarked structural intelligence modules and a v0.12 runtime foundation for a bounded lifecycle: discover/accept topology → observe telemetry → assess → plan → policy gate → dispatch → independently verify → persist evidence.

## Run

```bash
python -m pip install -e ".[test]"
pytest -q
python -m aros_mvp.cli --output artifacts/aros-episode.json
```

## v0.12 runtime foundation

The runtime is adapter-driven and persists each cycle in SQLite:

```python
from aros_mvp.runtime import AROSRuntime, RuntimeStore
from aros_mvp.v09 import NodeSignal

runtime = AROSRuntime(RuntimeStore("state/aros-runtime.db"))
result = runtime.run_cycle(
    [NodeSignal("api", "api", .2, 80, .003, 8)],
    [],
)
```

Default mode is observe-only. Simulation actions require an explicit simulation policy, action allowlist, injected provider and score-margin gate. Recovery is not inferred from action receipts; an independent verifier must be supplied. Production mode is rejected and no production actuator is included.

See [v0.12 runtime protocol](docs/v12-runtime-foundation.md).

## Evidence boundary

- The current runtime accepts normalized topology and telemetry; it does not yet discover infrastructure or ingest Prometheus/OpenTelemetry.
- SQLite persistence and hash-linked events are local integrity controls, not a hardened evidence service.
- Existing v0.x evaluations are synthetic; see [v0.11 results](docs/v11-results.md).
- No live Kubernetes/EKS, Tomcat, IBM MQ or cloud remediation is enabled or validated.
- Structural rankings are heuristics, not calibrated probabilities.

## Existing research and integration modules

The repository retains its v0.2–v0.11 benchmark/evaluation modules, Neural-Style Structural Schema and MIG v0.1 adapter/simulation integration. MIG transport interoperability is not equivalent to production actuation.

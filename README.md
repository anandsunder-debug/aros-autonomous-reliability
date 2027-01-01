# AROS — Autonomous Reliability Operating System

A simulation-first, deterministic reliability platform foundation. The v0.12 runtime provides a bounded lifecycle: accept topology → observe telemetry → assess → plan → policy gate → dispatch → independently verify → persist evidence.

## Run

~~~bash
python -m pip install -e ".[test]"
pytest -q
python -m aros_mvp.cli --output artifacts/aros-episode.json
~~~

## v0.13.1 — Prometheus + Kubernetes read-only adapter

AROS now includes a real HTTP adapter for Kubernetes REST discovery and Prometheus instant-vector queries. It discovers deployments, pods, services and nodes, builds selector-evidenced deployment/service-to-pod edges, and normalizes configured Prometheus metrics into the v0.13 connector model.

Configure Kubernetes and Prometheus endpoints, optional bearer-token files, namespaces, PromQL expressions, resource label mapping and units. TLS verification is enabled by default. The adapter is read-only and contains no production actuator.

See [v0.13.1 adapter guide](docs/v13-1-prometheus-kubernetes-adapter.md).

## v0.13 generic enterprise adaptation

AROS v0.13 introduced vendor-neutral connector contracts and normalized enterprise models. Infrastructure integrations implement discovery, telemetry, topology, action and verification protocols without embedding vendor logic in AROS intelligence. The registry is explicit and in-process.

See [v0.13 generic adaptation protocol](docs/v13-generic-adaptation.md).

## v0.12 runtime foundation

The runtime is adapter-driven and persists each cycle in SQLite:

~~~python
from aros_mvp.runtime import AROSRuntime, RuntimeStore
from aros_mvp.v09 import NodeSignal

runtime = AROSRuntime(RuntimeStore("state/aros-runtime.db"))
result = runtime.run_cycle([NodeSignal("api", "api", .2, 80, .003, 8)], [])
~~~

Default mode is observe-only. Simulation actions require an explicit simulation policy, action allowlist, injected provider and score-margin gate. Recovery is not inferred from action receipts; an independent verifier must be supplied. Production mode is rejected and no production actuator is included.

See [v0.12 runtime protocol](docs/v12-runtime-foundation.md).

## Evidence boundary

- The adapter is implemented against real HTTP API contracts, but CI uses deterministic HTTP fixtures; no live user cluster or Prometheus server has yet been connected.
- Kubernetes selector edges describe selection/ownership, not verified runtime call dependencies.
- Prometheus samples require a stable resource ID label (default aros_resource_id); unmatched series are ignored.
- The adapter currently exports normalized snapshots; automatic conversion to NodeSignal and scheduled runtime polling remain future work.
- SQLite persistence and hash-linked events are local integrity controls, not a hardened evidence service.
- Existing v0.x evaluations are synthetic; see [v0.11 results](docs/v11-results.md).
- No live Kubernetes/EKS, Tomcat, IBM MQ or cloud remediation is enabled or validated.
- Structural rankings are heuristics, not calibrated probabilities.

## Existing research and integration modules

The repository retains its v0.2–v0.11 benchmark/evaluation modules, Neural-Style Structural Schema and MIG v0.1 adapter/simulation integration. MIG transport interoperability is not equivalent to production actuation.


### v0.14.1 modular generic adaptation
- Generic normalization is isolated in `src/aros_mvp/adaptation/` (mappings and pure normalization).
- Platform connector implementations remain separate from generic adaptation.
- Deterministic platform simulators live only under `tests/simulators/`; they are test doubles, not production adapters.
- `src/aros_mvp/genericity.py` is retained as a compatibility façade.
- See `docs/v14-genericity-test.md` for boundaries and verification.

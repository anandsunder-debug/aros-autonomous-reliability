# AROS — Autonomous Reliability Operating System

A simulation-first, deterministic reliability platform foundation. The runtime provides a bounded lifecycle: accept topology → observe telemetry → assess → plan → policy gate → dispatch → independently verify → persist evidence.

## Run

    python -m pip install -e ".[test]"
    pytest -q
    python -m aros_mvp.cli --output artifacts/aros-episode.json

## Extensible connector architecture — v0.15.0

AROS supports separately packaged connector extensions through the Python entry-point group "aros.connectors". The host explicitly allowlists plugin names and the loader validates each manifest and the methods required by declared capabilities. Installed plugins are not automatically enabled.

    from aros_mvp.connectors import ConnectorRegistry
    from aros_mvp.extension_manager import load_connector_extensions

    registry = ConnectorRegistry()
    load_connector_extensions(registry, allowed={"my-platform"})

A plugin distribution declares a factory under the aros.connectors entry-point group. The factory returns a connector object with a ConnectorManifest as .manifest. See [extension system](docs/extension-system.md).

Python entry-point loading executes plugin code. Only enable trusted packages from controlled sources; the allowlist is not a sandbox. Existing in-process registration remains supported.

## Plug-and-play pipeline — v0.17.0

    aros plugins
    aros check --config examples/prometheus-kubernetes.toml
    aros run --config examples/prometheus-kubernetes.toml

One TOML file picks the connector, scorer, ranker, gate and verifier. Configured pipelines are observe-only: they can propose actions but never dispatch them. See the [plugin system](docs/extension-system.md), the [live cluster test](docs/live-cluster-results.md) and the [Train Ticket test](docs/train-ticket-results.md), where AROS did worse than BARO.

## Package layout

- `aros_mvp.core`: shared types, ranking, planning and dispatch. Import `NodeSignal` and friends from here.
- `aros_mvp.contracts`: the single plugin contract for actions and verification.
- `aros_mvp.evidence`: the SQLite evidence store.
- `aros_mvp.plugins`, `pipeline`, `profile`, `scoring`, `testkit`: built-in plugins, config loading, declared metrics, the scoring contract and plugin conformance checks.
- `aros_mvp.runtime`, `connector_cycle`, `adaptation`: the live path.
- `v04` to `v11`, `benchmark`, `adversarial`: experiments. Live modules must not import them, and a test enforces this. Old `aros_mvp.v09` imports still work.

## Generic adaptation

Generic normalization lives in src/aros_mvp/adaptation/. Platform-specific adapters implement the connector contracts and remain outside the structural intelligence engine. Deterministic source simulators live only under tests/simulators/.

See [generic adaptation boundaries](docs/v14-genericity-test.md).

## AROS Playground integration

The Playground is an experiment host; AROS owns the reusable connector contracts, normalization and structural planner. The Phase 1 boundary, data contracts, safety rules and conformance requirements are documented in the [Playground integration contract](docs/playground-integration-contract-v1.md). Playground-side adoption remains pending until its repository is accessible.

## Read-only Kubernetes and Prometheus adapter

The existing adapter uses Kubernetes REST discovery and Prometheus instant-vector queries. It is read-only; CI uses deterministic HTTP fixtures and no live cluster has yet been connected. See [adapter guide](docs/v13-1-prometheus-kubernetes-adapter.md).

## Safety and evidence boundaries

- Runtime default is observe-only. Simulation actions require an explicit simulation policy and allowlist.
- No production actuator is included; production mode is rejected.
- Recovery requires independent verification; an action receipt is not proof of recovery.
- Local SQLite hash-linked events are integrity checks, not a hardened immutable evidence service.
- Existing benchmark/evaluation results are synthetic and do not establish production reliability or arbitrary vendor compatibility.

## AROS Neural — Phase 1 foundation

The optional neural research sidecar provides a graph-conditioned diagonal state-space telemetry encoder and a deterministic synthetic fault-trajectory corpus. It does not replace the deterministic planner or policy gate and has no actuator interface.

    python -m pip install -e ".[test,neural]"
    aros-neural-corpus --episodes 128 --nodes 12 --steps 48 --output artifacts/aros-neural-phase1-corpus.jsonl

See [AROS Neural Phase 1 specification](docs/aros-neural-phase1.md). All generated data is labelled synthetic; teacher actions are heuristic references and the stability-margin field is not a Lyapunov certificate.

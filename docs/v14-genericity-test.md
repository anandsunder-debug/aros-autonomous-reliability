# AROS modular generic implementation — v0.14.1

## Separation of concerns

```text
src/aros_mvp/
  connectors.py                 # stable connector contracts and registry
  adaptation/
    __init__.py                 # public generic API
    mappings.py                 # canonical metric/resource mappings
    normalization.py            # pure vendor-neutral normalization
  genericity.py                 # backward-compatible exports only
  prometheus_kubernetes.py      # real read-only Kubernetes/Prometheus HTTP adapter
  v09.py                        # structural intelligence engine (unchanged)

tests/
  simulators/
    __init__.py
    genericity_sources.py       # deterministic test doubles only
  test_genericity.py            # conformance assertions; no simulated source logic
```

## Production versus test code
- `src/aros_mvp/adaptation` contains only generic transformations and configuration defaults. It does not create fake resources, generate telemetry, call platform APIs, or simulate failures.
- Real platform adapters remain under `src/aros_mvp` and implement the connector contracts. The existing Prometheus/Kubernetes adapter is read-only and uses actual HTTP API calls when configured.
- `tests/simulators` contains test doubles used solely to prove that distinct source vocabularies can normalize into the same engine input. These classes are not installed as production adapters and are not presented as live integrations.
- `genericity.py` remains as a compatibility façade so existing imports do not break.

## Verification
CI executes the cross-platform conformance test and the full suite. The test uses simulated source payloads; it proves separation and interface compatibility, not live Tomcat/Oracle connectivity.
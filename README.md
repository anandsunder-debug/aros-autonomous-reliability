# AROS — Autonomous Reliability Operating System (MVP)

A simulation-first, deterministic prototype that demonstrates a bounded closed loop:
observe telemetry → forecast a developing fault → select a permitted intervention →
execute it in a synthetic system → independently verify recovery.

## Run

```bash
python -m pip install -e ".[test]"
pytest -q
python -m aros_mvp.cli --output artifacts/aros-episode.json
```

Or install the `aros-demo` command and run `aros-demo`.

## What is real in this implementation?

- The Python code executes a deterministic three-service simulation.
- The agent receives only a telemetry observation contract.
- The agent predicts a future fault from visible queue and latency signals.
- The agent autonomously invokes one allowlisted simulated action: add one worker replica.
- The simulator returns an execution receipt.
- An evaluator independently reads simulator state and verifies action receipt and sustained recovery.
- An append-only hash-chained event ledger is checked for integrity.

## What is not established?

This is not production-ready autonomous remediation. It is one synthetic scenario, one deterministic run, and a transparent heuristic. Agent/evaluator separation is logical, not a security boundary. No Prometheus, Kubernetes, EKS, Tomcat, IBM MQ, or cloud account is connected. No real production resource is changed. The results cannot establish general predictive accuracy or superiority to baselines.

## Architecture

- `simulation.py`: synthetic service dynamics and bounded action executor.
- `agent.py`: observation-only prediction and policy.
- `audit.py`: evaluator-side independent truth, action and recovery checks.
- `engine.py`: episode orchestration.
- `tests/`: end-to-end and integrity checks.

The original SNO/SRI repository is not modified by this package. Integrate it as a separately reviewed subsystem after the tests and evidence boundary are accepted.


## Seeded benchmark milestone

Run a 100-scenario cohort (80 fault scenarios, 20 healthy controls) against four policies:

```bash
python -m aros_mvp.benchmark --episodes 100 --seed 2027 --output artifacts/benchmark-100.json
```

The benchmark replays each scenario under AROS, fixed-threshold, random-intervention and no-action policies. See [protocol](docs/benchmark-protocol.md) and [seed-2027 results](docs/benchmark-results-seed-2027.md).

The reference seed produced 100% synthetic fault recovery for AROS and fixed-threshold, with median recovery at tick 4 versus tick 9; AROS had 0% false interventions on the 20 healthy controls. These are model-specific synthetic results, not production claims or evidence of general superiority.


## MIG interoperability

AROS includes an optional MIG v0.1 HTTP adapter for capability discovery, guarded invocation, event publication and heartbeat. See [docs/mig-integration.md](docs/mig-integration.md). No production capabilities are enabled by default.

# AROS Neural — Phase 1 implementation specification

**Status:** Phase 1 foundation implementation  
**Scope:** Neural telemetry encoder and deterministic synthetic fault corpus  
**Evidence class:** Synthetic simulator and software tests only

## Objective

Introduce a learnable representation layer without replacing the deterministic AROS planner, runtime policy, independent verifier, or evidence ledger. Phase 1 creates a reproducible data contract and an optional neural encoder. It does not train a foundation model or authorize neural actuation.

## Architecture boundary

`connector records → canonical telemetry/topology → neural representation → downstream experiment`

The deterministic AROS path remains authoritative:

`observe → deterministic assess/plan → policy gate → simulation dispatch → independent verification → evidence`

The neural module is an optional research sidecar. It emits latent representations only. It has no action provider, policy bypass, or actuator interface.

## Neural telemetry encoder

`NeuralTelemetryEncoder` accepts telemetry shaped `[batch,time,nodes,features]`, an explicit adjacency snapshot, and an optional same-shaped observation mask. It combines:
- masked local telemetry values;
- explicit incoming-neighbour aggregates from the supplied directed graph;
- observation masks for missingness;
- a learnable diagonal state-space recurrence over time.

The adjacency convention is `A[source,target] = 1`. The encoder does not infer or mutate operational topology. The initial diagonal SSM is a compact research baseline, not a Mamba implementation and not a claim of long-context scaling parity.

PyTorch is an optional dependency. Install with `pip install -e ".[test,neural]"`. The core package remains usable without PyTorch.

## Synthetic fault corpus

Run:

```bash
python -m aros_mvp.neural.corpus --episodes 128 --nodes 12 --steps 48 --output artifacts/aros-neural-phase1-corpus.jsonl
```

Each JSONL episode has two intentionally separate sections:
- `agent_view`: telemetry, explicit topology, feature names, observation mask and topology family;
- `labels`: simulator-only fault type, root node, injection step, failure mask, reference action and a stability-margin proxy.

The agent view never includes the injected fault identity, root node or injection time. Reference actions are explicitly labelled as rule-based teacher suggestions, not optimal actions. The stability margin is a simulator proxy, not a verified Lyapunov function or safety certificate.

Supported synthetic fault families: CPU saturation, latency injection, packet loss, queue buildup and dependency degradation, plus healthy controls. Graph families: ring, random, star and mesh. Channel dropout is represented by an explicit observation mask; missing values are zero-filled only alongside that mask.

## Data and safety rules

1. Synthetic data must always retain `evidence_class=synthetic_simulator_only`.
2. Never merge simulator-only labels into model-visible telemetry.
3. Never call heuristic teacher actions optimal.
4. Never call the margin proxy a Lyapunov certificate.
5. Do not use the neural latent output as a policy action or dispatch command.
6. Preserve the deterministic policy gate and independent verifier as the authority.
7. Do not infer operational dependency edges from attention weights or telemetry correlation in this phase.

## Validation

Tests cover deterministic generation, JSONL round-trip, label separation, explicit missingness, encoder shape/finiteness, batch-specific adjacency and invalid graph/mask rejection. Neural encoder tests are skipped when the optional PyTorch dependency is absent.

## Deferred work

- masked telemetry modelling and next-state pretraining;
- learned dynamic topology with provenance and confidence;
- cascade prediction and root-cause subgraph heads;
- anomaly/OOD calibration;
- differentiable Lyapunov/CBF verification with formal assumptions;
- offline RL and recovery-policy learning;
- MoE scaling, distillation and edge deployment;
- Playground-side integration. The Playground repository was not accessible during the core Phase 1 foundation work.

## Safety theorem boundary

A neural score, low predicted energy, or negative derivative on sampled trajectories is not a mathematical stability guarantee. Any future Lyapunov claim must define a state domain, equilibrium/set, dynamics assumptions, model-error bounds, candidate function properties, derivative conditions, forward invariance and an independently verified fallback controller. Neural outputs remain advisory until those obligations are discharged.

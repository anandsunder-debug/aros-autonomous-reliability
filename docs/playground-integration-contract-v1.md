# AROS Playground Integration Contract — Phase 1

**Status:** Architecture baseline / Phase 1  
**Contract version:** 1.0  
**Target AROS core:** v0.15.0  
**Scope:** Align the Playground with AROS without merging simulator implementation into the production package.

## 1. Decision

The Playground is an experiment host and presentation layer. AROS remains the reusable reliability engine and connector-contract owner.

The Playground must call AROS through a narrow, versioned integration boundary. It must not copy the AROS planner, normalization logic, policy rules, or verifier semantics into its own backend. Conversely, AROS production packages must not import Playground simulation, mock-cluster, frontend, or benchmark modules.

The Phase 1 target flow is:

`Playground input → source adapter → AROS connector records → AROS normalization → AROS structural planner → Playground policy/dispatch adapter → independent verifier → evidence projection`

The Playground may retain its own lifecycle orchestration, fault simulator, UI and mock Kubernetes implementation. The structural intelligence decision must be delegated to AROS.

## 2. Ownership boundaries

| Concern | Owner | Rule |
|---|---|---|
| Connector contracts and manifests | AROS | Canonical resource, telemetry, dependency and capability contracts |
| Vendor-neutral normalization | AROS | Use `normalize_for_structural_engine`; no Playground-specific branch |
| Structural ranking and plan generation | AROS | Use the public structural planner API; no copied algorithm |
| Runtime policy enforcement | AROS runtime / host policy adapter | Observe-only by default; simulation dispatch requires explicit policy |
| Synthetic topology and fault injection | Playground | Test-only synthetic ground truth |
| Mock Kubernetes and Prometheus APIs | Playground | Mock endpoints must be labelled synthetic |
| Simulated actuator implementation | Playground | Must never be represented as production actuation |
| Independent verification | Playground AREIL adapter initially | Ground truth remains private to verifier |
| UI, scrubber, charts and saved-run UX | Playground | Presentation only; no hidden decision logic |
| Evidence serialization | Shared contract | Preserve source, decision, dispatch and verification provenance |

## 3. Canonical data boundary

The Playground adapter must translate its internal objects into the AROS connector contracts in `aros_mvp.connectors`.

### Resource

Required fields:
- `resource_id`: stable, unique identifier within tenant/environment.
- `resource_type`: source-native type, translated by an explicit resource-kind map.
- `name`, `platform`, `tenant_id`, `environment`.
- `attributes`: optional source metadata; do not place hidden fault labels here.

### Telemetry

Required fields:
- `resource_id`, `metric`, `value`, `unit`, `observed_at`, `source`, `tenant_id`.
- `observed_at` must be timezone-aware.
- Missing, duplicated or invalid required metrics must fail closed.
- The agent-facing telemetry stream must contain only what the configured telemetry connector exposes. Do not pass simulator ground truth, fault family, hidden root IDs, action effectiveness or future fault schedule.

### Dependency

Required fields:
- `source_id`, `target_id`, `relation`, `tenant_id`.
- Both endpoints must exist in the normalized resource set.
- Dependency direction must be documented consistently by the Playground adapter and covered by conformance tests.

### Explicit normalization maps

The adapter must supply explicit mappings from Playground resource types and metric names to AROS canonical names. Do not add Playground vocabulary to AROS global defaults merely to make the integration work.

AROS currently requires the canonical metric set:
- `latency_ms`
- `error_rate`
- `queue_depth`
- `cpu_utilization`

The current normalizer derives a scalar pressure value from these four metrics. This is a v0.15.0 contract limitation: it does not yet consume memory, packet loss, cache hit rate, replica count, or arbitrary feature vectors. Phase 1 must not silently claim that those signals influence the AROS score.

## 4. Structural planner boundary

The Playground backend must invoke the AROS structural planner using normalized `NodeSignal` records and directed dependency edges.

Current public planning surface:
- `rank_root_causes(nodes, edges, top_k)`
- `build_action_plan(nodes, edges, max_actions, pressure_threshold)`

The planner output is a deterministic hypothesis ranking and bounded action plan. Its scores are heuristic ranking values, not calibrated probabilities or causal confidence.

The Playground may translate action names for display or route them to a simulator actuator, but must preserve:
- target resource ID;
- canonical action name;
- ranking score and hypothesis order;
- planner/policy version;
- evidence class;
- reason for any action rejection or abstention.

No-action and healthy-control episodes must remain valid planner inputs and must not be forced to dispatch.

## 5. Policy and dispatch boundary

The Playground must not bypass the AROS policy contract. The default is observe-only. Simulation dispatch is permitted only when all are true:
1. The run explicitly selects simulation mode.
2. The action is in the configured allowlist.
3. The action budget and per-tick limits are not exceeded.
4. The target and action are supported by the selected simulator actuator.
5. The decision passes configured pressure and score-margin gates.

The current AROS runtime supports observe-only and simulation modes only. It does not provide production actuation. The Playground's mock Kubernetes actuator must remain an explicitly synthetic implementation, even if it uses Kubernetes-compatible HTTP paths and request formats.

Every dispatch attempt must yield a receipt or an explicit failure record. A missing receipt is not a successful action. An action receipt is not proof of recovery.

## 6. Independent verification and evidence

The simulator verifier may use private ground truth to evaluate:
- actual fault onset and hidden origin;
- whether the selected target matches the ground-truth origin;
- whether an action was actually executed in the simulator;
- post-action state and sustained SLO recovery;
- false interventions on healthy controls;
- misdirected actions and degraded node-ticks.

The agent/planner request must never include these verifier-only fields.

The verifier must not accept the planner's `claimed_recovery`, dashboard status, or action receipt as recovery evidence. The verifier computes the outcome from simulator state.

Evidence records should preserve distinct stages:
- `topology_observed`
- `telemetry_observed`
- `hypotheses_ranked`
- `plan_created`
- `policy_decision`
- `dispatch_attempted`
- `dispatch_receipt` or `dispatch_failure`
- `verification_completed`

The Playground may project these into its existing ledger event names, but it must retain provenance and must not relabel a planner claim as an independently verified fact.

## 7. Version and compatibility rules

- AROS connector API version remains `1.0`.
- Playground integration must declare the supported AROS package version and planner contract version.
- Unknown required fields, unsupported action names, incompatible contract versions and invalid mappings must fail closed.
- Do not silently fall back to a Playground-local copy of the structural planner if AROS integration fails. Surface an explicit `AROS_UNAVAILABLE` or `INCOMPATIBLE_CONTRACT` status.
- Keep a clearly labelled baseline-planner mode for comparative experiments; it is not an AROS execution.
- Record the exact AROS version and code revision with every saved episode so replays can explain engine-version drift.

## 8. Required Phase 1 conformance checks

Before declaring architecture alignment complete, the Playground-side integration must demonstrate:

1. **Single implementation:** structural ranking and plan generation are imported from the AROS package, not copied.
2. **Vocabulary independence:** two source vocabularies map to the same canonical AROS inputs and produce identical planner outputs.
3. **Telemetry isolation:** hidden fault labels and action-effectiveness fields are absent from planner inputs.
4. **Determinism:** identical normalized inputs, planner version and policy settings produce byte-equivalent canonical plan output.
5. **Fail-closed mapping:** missing or duplicate required metrics and unknown resource kinds are rejected.
6. **Policy enforcement:** observe-only dispatches nothing; disallowed actions are blocked; budgets are enforced.
7. **Evidence separation:** verifier outcome is derived from simulator state and not from planner claims or dispatch receipts.
8. **Version traceability:** saved run metadata includes AROS package and contract versions.
9. **No production claims:** mock Kubernetes actions are labelled simulated and cannot be mistaken for live-cluster writes.

## 9. Phase 1 exclusions

This architecture alignment does not implement:
- a live production Kubernetes actuator;
- real cluster credentials or secret management;
- distributed isolation of the verifier;
- a new learned or probabilistic intelligence model;
- a general arbitrary-metric feature model;
- continuous production polling or autonomous production remediation.

Those require separate milestones and security reviews.

## 10. Repository integration note

The AROS core repository is the source of truth for the connector and structural-planner contracts. The Playground repository must consume this contract as a dependency or a pinned package/revision. Do not vendor-copy AROS source files into the Playground.

The Playground repository was not available to this Phase 1 change at the time of authoring. Therefore this document establishes the AROS-side contract only; Playground-side imports and conformance evidence remain pending until its repository is accessible.

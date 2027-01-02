# AROS v0.12 — Autonomous Runtime Foundation

**Status:** implementation milestone; simulation-first.  
**Evidence class:** software tests and adapter-supplied receipts, not production evidence.

## Objective
Connect topology and telemetry inputs, the existing v0.9 structural planner, a policy gate, an action-provider boundary, independent verification, and persistent audit history into one repeatable runtime cycle.

## Lifecycle
1. Accept a topology snapshot and telemetry observations from an adapter.
2. Persist topology and telemetry before decision-making.
3. Rank hypotheses and create a bounded plan using the existing v0.9 engine.
4. Apply explicit policy: observe-only by default; simulation mode requires an injected provider, an action allowlist, and a score-margin gate.
5. Dispatch selected actions through the existing provider contract.
6. Ask an independently supplied verifier to assess receipts and recovery. An actuator receipt is never treated as recovery.
7. Persist decision, dispatch and verification records in a SQLite event store with a SHA-256 hash-linked event sequence.

## Safety defaults
- Default mode is observe_only.
- Production mode is rejected; no production actuator is included.
- No action is allowed unless explicitly allowlisted in simulation mode.
- Maximum action count is one by default and cannot exceed three.
- Low score margin causes abstention. The score is a heuristic ranking margin, not a calibrated probability or confidence estimate.
- Missing verifier leaves verification PENDING.
- The runtime reports production_actuation: false.

## Interfaces and limitations
AROSRuntime.run_cycle(nodes, edges, provider, cycle_id) accepts normalized NodeSignal observations and a directed topology snapshot. Future discovery and telemetry adapters can implement these input contracts. This milestone does not provide continuous polling, service discovery, Prometheus or OpenTelemetry ingestion, scheduler/daemon behavior, or a live Kubernetes, Tomcat, IBM MQ or cloud actuator.

The SQLite store is local persistence, not a hardened multi-tenant evidence service. Hash chaining detects accidental or unsophisticated tampering but does not provide signatures, remote anchoring, access isolation or immutable storage. The verifier is an injected interface; this milestone does not claim process/container isolation.

## Evidence and failure semantics (v0.16)
- Writers on one host are serialized, so several processes can share a store. All of them must run v0.16 or later: an older version does not update the recorded head, and verification then fails.
- `verify_chain()` detects edited, removed and trailing-deleted events. Someone able to rewrite the whole file can still forge it. Copy `store.head()` elsewhere and pass it back as `verify_chain(anchor)` to detect that.
- `dispatch_started` is written before acting. Without a later `dispatch_recorded`, an action may have run.
- A failed stage writes `cycle_failed` with the stage and error type, then raises. An unavailable verifier gives verification status `ERROR` and keeps the dispatch outcome.
- `run_connector_cycle` rejects samples older than 300 seconds by default (`max_age_seconds`) and more than 60 seconds in the future. Pass `now` to replay recorded data.

## Validation
Tests cover observe-only defaults, action allowlisting, low-margin abstention, persistent cycle retrieval, hash-chain verification, empty input rejection, and independent-verifier status handling. CI results must be reported separately after workflow completion.

## Next increments
- v0.12.1: Prometheus/OpenTelemetry telemetry adapters and topology discovery contracts with freshness/quality metadata.
- v0.12.2: durable scheduler and cycle lease/locking semantics.
- v0.12.3: stronger evidence isolation, signed receipts and replay tooling.
- v0.13: controlled Kubernetes simulation integration before production capabilities are considered.

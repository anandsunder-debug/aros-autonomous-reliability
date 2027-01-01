# AROS ↔ MIG integration boundary

AROS adopts the **MIG (Model Interface Gateway) v0.1 HTTP binding** as an optional
interoperability boundary. MIG is a transport-neutral capability protocol, not an
AROS reasoning algorithm and not a neural model.

Upstream reference: https://github.com/InvariantDynamics/mig
Specification: `rfc/MIG-0001.md` (draft v0.1).

## Mapping

| AROS responsibility | MIG operation | Intended use |
|---|---|---|
| Runtime compatibility | HELLO | Negotiate protocol version and HTTP binding |
| Agent/tool registry | DISCOVER | Discover only authorized capability contracts |
| Bounded execution | INVOKE | Call an explicitly allowlisted capability |
| State/event propagation | PUBLISH / SUBSCRIBE | Publish AROS lifecycle events |
| Stop/cancel | CANCEL | Cancel a supported in-flight operation |
| Peer liveness | HEARTBEAT | Track gateway/peer availability |
| Evidence correlation | Header fields + audit | tenant, message ID, timestamp, traceparent, idempotency key |

## A planned AROS component topology

- **AROS intelligence** remains responsible for structural diagnosis, prediction,
  counterfactual ranking and action selection.
- **MIG adapter** translates those decisions into capability discovery/invocation
  envelopes. It does not make decisions.
- **Capability providers** implement simulation, telemetry, topology and (later)
  infrastructure operations behind their own policy boundaries.
- **AREIL auditor** remains independent. It consumes evidence/events and verifies
  action receipts and recovery from its own ground-truth channel; MIG messages
  supplied by AROS are claims, not proof.

## Safety invariants

1. The adapter is optional; existing simulator and deterministic tests remain usable
   without a MIG gateway.
2. Remote endpoints require HTTPS. Plain HTTP is accepted only for loopback tests.
3. Tenant context is included in both the MIG envelope and `X-Tenant-ID`.
4. Capability invocation is denied unless its exact capability ID is configured in
   `MIGConfig.allowed_capabilities`.
5. No automatic retry is performed for INVOKE. Retry requires capability-specific
   idempotency semantics and an explicit caller-supplied key.
6. No production capability is allowlisted by default. The integration does not
   enable production actuation.
7. A successful MIG response is not recovery evidence. AREIL must independently
   verify the real state transition and SLO recovery.
8. The current adapter implements HTTP request/response operations only. Streaming,
   SSE subscriptions, WebSocket, gRPC and NATS bindings are not yet implemented.

## Current implementation

`src/aros_mvp/mig_adapter.py` provides HELLO, DISCOVER, guarded INVOKE, namespaced
PUBLISH and HEARTBEAT with an injectable transport for deterministic tests.

# AROS MIG-mediated simulation milestone

## What is integrated

The `aros-mig-simulation` command performs a complete bounded synthetic episode
through a MIG HTTP gateway:

1. Negotiate MIG v0.1 with HELLO.
2. Discover the required unary capability.
3. Run the existing AROS telemetry-only agent against the synthetic service simulator.
4. When the policy emits its allowlisted worker scale-out intent, send that intent
   through MIG INVOKE with a deadline and idempotency key.
5. Verify the gateway response echoes the exact requested intent.
6. Execute the intent in the local synthetic simulator only.
7. Independently record the simulator action receipt and state trajectory.
8. Publish an AROS action-completed event through MIG PUBLISH.
9. Check MIG HEARTBEAT and require the independent evaluator's recovery/integrity gate.

## Important execution boundary

The current open-source MIG core's default `observatory.models.infer` capability
returns an echo payload. It does not implement infrastructure remediation. Therefore
MIG transports and acknowledges the action intent, while the local AROS
`ServiceSimulator` performs the simulated action. This milestone proves protocol
interoperability and evidence plumbing, not a remote actuator or production control.

The independent evaluator reads simulator ground truth. The agent does not receive
that ground truth. A successful MIG response alone never counts as recovery.

## Run against a local MIG gateway

Start the upstream gateway (Go 1.24+):

```bash
go run ./core/cmd/migd
```

Then from the AROS repository:

```bash
python -m aros_mvp.mig_simulation --base-url http://127.0.0.1:8080 --tenant aros-local
```

The default upstream capability is `observatory.models.infer`. The local gateway
default is open mode; do not expose it to an untrusted network. For remote gateways,
use HTTPS and the appropriate bearer token.

## Validation

The automated integration test uses a local in-process MIG HTTP contract fixture.
CI additionally runs the complete AROS test suite. The fixture is not a substitute
for the separate upstream-gateway runtime smoke test.

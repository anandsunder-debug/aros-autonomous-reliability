"""MIG-mediated AROS simulation milestone.

MIG transports and acknowledges a bounded action request. The local synthetic
simulator remains the actuator; this module never controls production systems.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from .agent import ReliabilityAgent
from .audit import IndependentEvaluator
from .mig_adapter import MIGClient, MIGConfig, MIGError
from .simulation import ServiceSimulator

CAPABILITY = "observatory.models.infer"
ACTION_TOPIC = "aros.simulation.action.completed"


def run_mig_simulation(base_url: str, tenant_id: str = "aros-ci",
                       bearer_token: str | None = None) -> dict:
    sim = ServiceSimulator()
    agent = ReliabilityAgent()
    evaluator = IndependentEvaluator(sim.fault_onset_tick)
    client = MIGClient(MIGConfig(
        base_url=base_url, tenant_id=tenant_id, bearer_token=bearer_token,
        timeout_seconds=5.0, allowed_capabilities=frozenset({CAPABILITY}),
    ))

    hello = client.hello()
    if hello.get("selected_version") != "0.1" or hello.get("selected_binding") != "http":
        raise MIGError("MIG HELLO negotiation mismatch", code="MIG_VERSION_MISMATCH")

    discovery = client.discover(CAPABILITY)
    descriptors = discovery.get("capabilities", [])
    if not any(item.get("id") == CAPABILITY and "unary" in item.get("modes", [])
               for item in descriptors):
        raise MIGError("required unary capability not discoverable", code="MIG_NOT_FOUND")

    evaluator.record_truth(sim.tick, sim.services["worker"])
    claimed = []
    mig_receipts = []
    timeline = []
    for _ in range(10):
        observation = sim.step()
        evaluator.record_fault_state(sim.tick, sim.services["worker"])
        action = agent.observe(observation)
        if action:
            request_payload = {
                "action": action,
                "target": "worker",
                "episode_id": "aros-mig-simulation-v1",
                "observed_tick": sim.tick,
                "execution_mode": "synthetic_simulator_only",
            }
            response = client.invoke(
                CAPABILITY, request_payload, deadline_ms=3000,
                idempotency_key=f"aros-mig-simulation-v1-{action}",
            )
            echoed = response.get("payload", {}).get("echo")
            if response.get("capability") != CAPABILITY or echoed != request_payload:
                raise MIGError("MIG invocation receipt did not match requested action",
                               code="MIG_INVALID_RESPONSE")
            # MIG has transported and acknowledged the action intent. The simulator
            # is the explicitly bounded local actuator for this milestone.
            receipt = sim.execute(action)
            claimed.append(receipt["action_id"])
            evaluator.record_execution(receipt)
            event = {
                "episode_id": "aros-mig-simulation-v1",
                "action_receipt": receipt,
                "mig_message_id": response.get("header", {}).get("message_id"),
                "execution_mode": "synthetic_simulator_only",
            }
            ack = client.publish(ACTION_TOPIC, event)
            if not ack.get("accepted", False):
                raise MIGError("MIG did not accept action completion event",
                               code="MIG_INVALID_RESPONSE")
            mig_receipts.append({
                "capability": response.get("capability"),
                "message_id": response.get("header", {}).get("message_id"),
                "event_id": ack.get("event_id"),
                "event_sequence": ack.get("sequence"),
                "simulator_action_id": receipt["action_id"],
            })
            observation = sim.observe("worker")
        evaluator.record_truth(sim.tick, sim.services["worker"])
        timeline.append({
            "tick": sim.tick, "latency_ms": observation.latency_ms,
            "error_rate": observation.error_rate, "queue_depth": observation.queue_depth,
            "replicas": sim.services["worker"].replicas, "action": action or "none",
        })

    heartbeat = client.heartbeat()
    audit = evaluator.evaluate(agent.prediction, claimed)
    result = {
        "product": "AROS",
        "milestone": "MIG-mediated synthetic action dispatch",
        "gateway": base_url,
        "tenant_id": tenant_id,
        "negotiation": {
            "selected_version": hello.get("selected_version"),
            "selected_binding": hello.get("selected_binding"),
            "server_id": hello.get("server_id"),
            "discovered_capability": CAPABILITY,
        },
        "prediction": agent.prediction,
        "timeline": timeline,
        "mig_receipts": mig_receipts,
        "heartbeat": {"suggested_interval_ms": heartbeat.get("suggested_interval_ms"),
                      "load_factor": heartbeat.get("load_factor")},
        "audit": audit,
        "evidence_boundary": {
            "mig_gateway": "transport and invocation acknowledgement only",
            "actuator": "local synthetic ServiceSimulator",
            "recovery_authority": "IndependentEvaluator reading simulator state",
            "production_actuation": False,
        },
    }
    if not audit["integrity_pass"] or len(mig_receipts) != 1:
        raise RuntimeError("MIG simulation did not satisfy independent evidence gate")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Run AROS through a MIG HTTP gateway")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--tenant", default="aros-ci")
    parser.add_argument("--token")
    parser.add_argument("--output", default="artifacts/aros-mig-simulation.json")
    args = parser.parse_args()
    result = run_mig_simulation(args.base_url, args.tenant, args.token)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "integrity_pass": result["audit"]["integrity_pass"],
        "recovery_confirmed": result["audit"]["recovery_independently_confirmed"],
        "mig_invocations": len(result["mig_receipts"]),
        "output": str(path),
    }, indent=2))


if __name__ == "__main__":
    main()

"""AROS v0.9 structural control plane: ranked hypotheses and bounded plans.

Deterministic simulation-only decision logic. Hidden simulator root labels and
action effectiveness are never inputs to the controller.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True)
class NodeSignal:
    node_id: str
    kind: str
    pressure: float
    latency_ms: float
    error_rate: float
    queue_depth: int

@dataclass(frozen=True)
class Action:
    target: str
    kind: str
    action: str
    expected_relief: float
    score: float

@dataclass(frozen=True)
class ActionReceipt:
    action_id: str
    target: str
    action: str
    status: str
    pressure_before: float
    pressure_after: float

ACTION_BY_KIND = {
    "network": "reroute_path",
    "api": "shed_ingress_load",
    "worker": "scale_worker",
    "database": "shed_database_load",
    "cache": "shift_cache_traffic",
}

def rank_root_causes(nodes: list[NodeSignal], edges: list[tuple[str, str]], top_k: int = 5) -> list[dict]:
    """Rank telemetry-consistent root hypotheses; never consumes hidden root IDs."""
    if top_k < 1:
        raise ValueError("top_k must be positive")
    ids = {n.node_id for n in nodes}
    if any(a not in ids or b not in ids for a, b in edges):
        raise ValueError("edge references unknown node")
    downstream = {n.node_id: set() for n in nodes}
    for source, target in edges:
        downstream[source].add(target)
    # Transitive closure over the DAG; cycle-safe for defensive use.
    for node in nodes:
        seen, stack = set(), list(downstream[node.node_id])
        while stack:
            nxt = stack.pop()
            if nxt not in seen:
                seen.add(nxt)
                stack.extend(downstream[nxt])
        downstream[node.node_id] = seen
    out = []
    for n in nodes:
        affected = [x for x in downstream[n.node_id] if next(y for y in nodes if y.node_id == x).pressure > .25]
        propagation = sum(next(y for y in nodes if y.node_id == x).pressure for x in affected)
        # Local pressure dominates; downstream consistency and reach break ties.
        score = n.pressure + .08 * propagation + .015 * len(affected)
        out.append({"node_id": n.node_id, "score": round(score, 6),
                    "local_pressure": round(n.pressure, 6),
                    "affected_downstream": len(affected)})
    return sorted(out, key=lambda x: (-x["score"], x["node_id"]))[:top_k]

def build_action_plan(nodes: list[NodeSignal], edges: list[tuple[str, str]],
                      max_actions: int = 2, pressure_threshold: float = .55) -> dict:
    """Build a deterministic, bounded, non-duplicate intervention plan."""
    if not 1 <= max_actions <= 3:
        raise ValueError("max_actions must be between 1 and 3")
    ranked = rank_root_causes(nodes, edges, top_k=len(nodes))
    by_id = {n.node_id: n for n in nodes}
    candidates = []
    for item in ranked:
        n = by_id[item["node_id"]]
        if n.pressure < pressure_threshold:
            continue
        action = ACTION_BY_KIND.get(n.kind)
        if action is None:
            continue
        # Conservative pressure relief estimate; deliberately not called causal.
        relief = min(.65, max(.10, n.pressure * .42))
        score = item["score"] * relief
        candidates.append(Action(n.node_id, n.kind, action, round(relief, 5), round(score, 6)))
    # Greedy deterministic plan; one action per target, capped by policy.
    selected = candidates[:max_actions]
    return {
        "policy": {"max_actions": max_actions, "pressure_threshold": pressure_threshold,
                   "destructive_actions_allowed": False},
        "root_cause_hypotheses": ranked[:5],
        "actions": [{"target": a.target, "component_kind": a.kind, "action": a.action,
                     "expected_relief": a.expected_relief, "score": a.score} for a in selected],
        "status": "PLAN_READY" if selected else "NO_ACTION",
        "evidence_class": "synthetic_simulation_plan",
    }

class ActionProvider(Protocol):
    def execute(self, action: dict, idempotency_key: str) -> ActionReceipt: ...

def execute_plan(plan: dict, provider: ActionProvider) -> dict:
    """Dispatch actions sequentially; stop on first failure and preserve receipts."""
    receipts, failed = [], None
    for index, action in enumerate(plan.get("actions", [])):
        key = f"aros-v09:{action['target']}:{action['action']}:{index}"
        try:
            receipt = provider.execute(action, key)
        except Exception as exc:  # provider errors become explicit failed outcomes
            failed = {"target": action["target"], "action": action["action"],
                      "error": type(exc).__name__, "message": str(exc)}
            break
        receipts.append(receipt.__dict__)
        if receipt.status != "executed":
            failed = {"target": action["target"], "action": action["action"],
                      "error": "provider_non_execution", "status": receipt.status}
            break
    executed_count = sum(1 for receipt in receipts if receipt.get("status") == "executed")
    return {"status": "PARTIAL" if failed and executed_count else ("FAILED" if failed else "DISPATCHED"),
            "receipts": receipts, "failure": failed,
            "claimed_recovery": False,
            "recovery_authority": "AREIL independent evaluator only"}

def main() -> None:
    import argparse, json
    from pathlib import Path
    parser = argparse.ArgumentParser(description="Run an AROS v0.9 structural control-plane example")
    parser.add_argument("--output", default="artifacts/aros-v09-plan.json")
    args = parser.parse_args()
    nodes = [
        NodeSignal("db-a", "database", .95, 180, .03, 55),
        NodeSignal("worker-a", "worker", .72, 140, .02, 42),
        NodeSignal("api-a", "api", .30, 90, .004, 12),
    ]
    plan = build_action_plan(nodes, [("db-a", "worker-a"), ("worker-a", "api-a")])
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps({"status": plan["status"], "actions": len(plan["actions"]), "output": str(path)}))

if __name__ == "__main__":
    main()

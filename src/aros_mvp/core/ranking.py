"""Deterministic root-cause ranking and bounded planning (v0.9 heuristic)."""
from __future__ import annotations
import math
from .types import Action, NodeSignal

ACTION_BY_KIND = {
    "network": "reroute_path",
    "api": "shed_ingress_load",
    "worker": "scale_worker",
    "database": "shed_database_load",
    "cache": "shift_cache_traffic",
}

def rank_root_causes(nodes: list[NodeSignal], edges: list[tuple[str, str]], top_k: int = 5, *,
                     propagation_weight: float = .08, reach_weight: float = .015,
                     affected_threshold: float = .25) -> list[dict]:
    """Rank telemetry-consistent root hypotheses; never consumes hidden root IDs."""
    if top_k < 1:
        raise ValueError("top_k must be positive")
    invalid = sorted(n.node_id for n in nodes if not math.isfinite(n.pressure))
    if invalid:
        raise ValueError(f"non-finite pressure: {invalid}")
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
        affected = [x for x in downstream[n.node_id] if next(y for y in nodes if y.node_id == x).pressure > affected_threshold]
        propagation = sum(next(y for y in nodes if y.node_id == x).pressure for x in affected)
        # Local pressure dominates; downstream consistency and reach break ties.
        score = n.pressure + propagation_weight * propagation + reach_weight * len(affected)
        out.append({"node_id": n.node_id, "score": round(score, 6),
                    "local_pressure": round(n.pressure, 6),
                    "affected_downstream": len(affected)})
    return sorted(out, key=lambda x: (-x["score"], x["node_id"]))[:top_k]

def build_action_plan(nodes: list[NodeSignal], edges: list[tuple[str, str]],
                      max_actions: int = 2, pressure_threshold: float = .55, *,
                      ranked: list[dict] | None = None, actions: dict[str, str] | None = None,
                      eligible: set[str] | None = None) -> dict:
    """Build a deterministic, bounded, non-duplicate intervention plan.

    ``ranked`` replaces the built-in ranking, ``actions`` maps kinds to action names,
    and ``eligible`` limits targets to resources that passed a gate.
    """
    if not 1 <= max_actions <= 3:
        raise ValueError("max_actions must be between 1 and 3")
    if ranked is None:
        ranked = rank_root_causes(nodes, edges, top_k=len(nodes))
    actions = ACTION_BY_KIND if actions is None else actions
    by_id = {n.node_id: n for n in nodes}
    candidates = []
    for item in ranked:
        n = by_id[item["node_id"]]
        if n.pressure < pressure_threshold or (eligible is not None and n.node_id not in eligible):
            continue
        action = actions.get(n.kind)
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

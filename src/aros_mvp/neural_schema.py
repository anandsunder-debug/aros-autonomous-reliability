"""AROS Neural-Style Structural Schema (NSS).

A compact, deterministic representation of graph + telemetry + forecast + decision
state. This is schema compression, not a trained neural network or latent embedding.
"""
from __future__ import annotations
import json
from typing import Any

KIND_TO_CODE = {"network": 0, "api": 1, "worker": 2, "database": 3, "cache": 4}
CODE_TO_KIND = {v: k for k, v in KIND_TO_CODE.items()}
ACTION_TO_CODE = {
    "none": 0, "reroute_path": 1, "shed_ingress_load": 2,
    "scale_worker": 3, "shed_database_load": 4, "shift_cache_traffic": 5,
    "worker_scale_out": 6, "database_load_shed": 7, "network_reroute": 8,
}
CODE_TO_ACTION = {v: k for k, v in ACTION_TO_CODE.items()}

def _q(value: float, scale: int, low: int = 0, high: int = 2_147_483_647) -> int:
    return max(low, min(high, int(round(float(value) * scale))))

def encode_snapshot(nodes: list[Any], edges: list[tuple[str, str]],
                    observations: dict[str, Any], forecast: dict | None = None,
                    decision: dict | None = None, evidence: dict | None = None) -> dict:
    """Encode a v0.5-style topology and telemetry snapshot into compact integer arrays."""
    ids = [n.node_id for n in nodes]
    index = {node_id: i for i, node_id in enumerate(ids)}
    if len(index) != len(ids):
        raise ValueError("node identifiers must be unique")
    if set(observations) != set(ids):
        raise ValueError("observations must contain exactly one row per node")
    if any(a not in index or b not in index for a, b in edges):
        raise ValueError("edge references unknown node")
    packed_nodes = []
    for node in nodes:
        o = observations[node.node_id]
        if node.kind not in KIND_TO_CODE:
            raise ValueError(f"unsupported node kind: {node.kind}")
        packed_nodes.append([
            KIND_TO_CODE[node.kind],
            _q(o.latency_ms, 1),
            _q(o.error_rate, 100_000),
            _q(o.queue_depth, 1),
            _q(getattr(o, "cpu", getattr(o, "cpu_utilization", 0.0)), 1000, 0, 1000),
            _q(o.pressure, 1000),
        ])
    f = None
    if forecast is not None:
        f = [_q(forecast.get("pressure", 0.0), 1000),
             _q(forecast.get("threshold", 0.0), 1000),
             int(forecast.get("horizon_ticks", 0))]
    d = None
    if decision is not None:
        target = decision.get("target")
        action = decision.get("action", "none")
        if action not in ACTION_TO_CODE:
            raise ValueError(f"unsupported action: {action}")
        d = [-1 if target is None else index.get(target, -2),
             ACTION_TO_CODE[action], _q(decision.get("score", 0.0), 1000)]
        if d[0] == -2:
            raise ValueError("decision target references unknown node")
    e = None
    if evidence is not None:
        # Compact evidence flags: action receipt, recovery, integrity.
        e = [int(bool(evidence.get("action_receipt", False))),
             int(bool(evidence.get("recovery_confirmed", False))),
             int(bool(evidence.get("integrity_pass", False)))]
    return {"v": 1, "ids": ids, "n": packed_nodes,
            "g": [[index[a], index[b]] for a, b in edges],
            "f": f, "d": d, "e": e}

def decode_snapshot(schema: dict) -> dict:
    """Decode NSS v1 into a readable, quantized state representation."""
    if schema.get("v") != 1:
        raise ValueError("unsupported NSS schema version")
    ids, packed = schema["ids"], schema["n"]
    if len(ids) != len(packed):
        raise ValueError("node id and feature counts differ")
    nodes = []
    for node_id, row in zip(ids, packed):
        if len(row) != 6 or row[0] not in CODE_TO_KIND:
            raise ValueError("invalid packed node row")
        nodes.append({"id": node_id, "kind": CODE_TO_KIND[row[0]],
                      "latency_ms": row[1], "error_rate": row[2] / 100_000,
                      "queue_depth": row[3], "cpu_utilization": row[4] / 1000,
                      "pressure": row[5] / 1000})
    edges = []
    for a, b in schema["g"]:
        if not (0 <= a < len(ids) and 0 <= b < len(ids)):
            raise ValueError("invalid edge index")
        edges.append([ids[a], ids[b]])
    f = schema.get("f")
    d = schema.get("d")
    e = schema.get("e")
    return {"version": 1, "nodes": nodes, "edges": edges,
            "forecast": None if f is None else {
                "pressure": f[0] / 1000, "threshold": f[1] / 1000,
                "horizon_ticks": f[2]},
            "decision": None if d is None else {
                "target": None if d[0] == -1 else ids[d[0]],
                "action": CODE_TO_ACTION[d[1]], "score": d[2] / 1000},
            "evidence": None if e is None else {
                "action_receipt": bool(e[0]), "recovery_confirmed": bool(e[1]),
                "integrity_pass": bool(e[2])}}

def compression_report(nodes: list[Any], edges: list[tuple[str, str]],
                       observations: dict[str, Any], forecast: dict | None = None,
                       decision: dict | None = None, evidence: dict | None = None) -> dict:
    """Compare compact NSS JSON bytes with an equivalent expanded JSON payload."""
    expanded = {
        "version": 1,
        "nodes": [{"id": n.node_id, "kind": n.kind,
                   "latency_ms": observations[n.node_id].latency_ms,
                   "error_rate": observations[n.node_id].error_rate,
                   "queue_depth": observations[n.node_id].queue_depth,
                   "cpu_utilization": getattr(observations[n.node_id], "cpu",
                                              getattr(observations[n.node_id], "cpu_utilization", 0.0)),
                   "pressure": observations[n.node_id].pressure} for n in nodes],
        "edges": [list(x) for x in edges], "forecast": forecast,
        "decision": decision, "evidence": evidence,
    }
    schema = encode_snapshot(nodes, edges, observations, forecast, decision, evidence)
    raw_bytes = len(json.dumps(expanded, separators=(",", ":"), sort_keys=True).encode())
    compact_bytes = len(json.dumps(schema, separators=(",", ":"), sort_keys=True).encode())
    return {"schema": schema, "expanded_bytes": raw_bytes, "compressed_bytes": compact_bytes,
            "size_ratio": round(compact_bytes / raw_bytes, 4) if raw_bytes else 1.0,
            "reduction_percent": round((1 - compact_bytes / raw_bytes) * 100, 2) if raw_bytes else 0.0,
            "quantization": {"latency_ms": "nearest 1 ms", "error_rate": "nearest 0.00001",
                             "cpu": "nearest 0.001", "pressure": "nearest 0.001"}}

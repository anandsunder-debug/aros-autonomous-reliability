"""Cross-platform normalization bridge for the AROS structural engine."""
from __future__ import annotations
from collections import defaultdict
from .connectors import Dependency, Resource, Telemetry
from .v09 import NodeSignal

DEFAULT_RESOURCE_KINDS = {"service": "api", "application": "api", "middleware": "worker", "worker": "worker", "database": "database", "network": "network", "cache": "cache"}
DEFAULT_METRICS = {"latency_ms": "latency_ms", "error_rate": "error_rate", "queue_depth": "queue_depth", "cpu_utilization": "cpu_utilization"}

def normalize_for_structural_engine(resources: list[Resource], telemetry: list[Telemetry], dependencies: list[Dependency], *, resource_kind_map: dict[str, str] | None = None, metric_map: dict[str, str] | None = None) -> tuple[list[NodeSignal], list[tuple[str, str]]]:
    """Map connector records into unchanged v0.9 inputs; fail closed on gaps."""
    kinds = resource_kind_map or DEFAULT_RESOURCE_KINDS
    metrics = metric_map or DEFAULT_METRICS
    required = {"latency_ms", "error_rate", "queue_depth", "cpu_utilization"}
    if set(metrics) != required: raise ValueError(f"metric_map must define exactly {sorted(required)}")
    by_resource: dict[str, dict[str, float]] = defaultdict(dict)
    for sample in telemetry:
        canonical = next((key for key, source in metrics.items() if sample.metric == source), None)
        if canonical is None: continue
        if canonical in by_resource[sample.resource_id]: raise ValueError(f"duplicate metric {canonical} for {sample.resource_id}")
        by_resource[sample.resource_id][canonical] = float(sample.value)
    nodes = []
    for resource in resources:
        values = by_resource.get(resource.resource_id, {})
        missing = required - values.keys()
        if missing: raise ValueError(f"{resource.resource_id} missing required metrics: {sorted(missing)}")
        latency, error, queue, cpu = values["latency_ms"], values["error_rate"], values["queue_depth"], values["cpu_utilization"]
        if latency < 0 or not 0 <= error <= 1 or queue < 0 or not 0 <= cpu <= 1: raise ValueError(f"invalid metric range for {resource.resource_id}")
        pressure = max(cpu, min(queue / 100.0, 1.0), min(latency / 500.0, 1.0), min(error * 10.0, 1.0))
        kind = kinds.get(resource.resource_type)
        if kind is None: raise ValueError(f"unmapped resource type: {resource.resource_type}")
        nodes.append(NodeSignal(resource.resource_id, kind, round(pressure, 6), latency, error, int(queue)))
    ids = {node.node_id for node in nodes}
    edges = [(edge.source_id, edge.target_id) for edge in dependencies]
    if any(source not in ids or target not in ids for source, target in edges): raise ValueError("dependency references a resource absent from normalized nodes")
    return nodes, edges

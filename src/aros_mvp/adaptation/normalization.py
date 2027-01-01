"""Pure vendor-neutral conversion from connector contracts to AROS engine inputs."""
from __future__ import annotations
from collections import defaultdict
from ..connectors import Dependency, Resource, Telemetry
from ..v09 import NodeSignal
from .mappings import DEFAULT_METRICS, DEFAULT_RESOURCE_KINDS, REQUIRED_METRICS

def normalize_for_structural_engine(resources: list[Resource], telemetry: list[Telemetry], dependencies: list[Dependency], *, resource_kind_map: dict[str, str] | None = None, metric_map: dict[str, str] | None = None) -> tuple[list[NodeSignal], list[tuple[str, str]]]:
    """Normalize source records using explicit mappings; reject ambiguous or incomplete data.

    This module contains no simulator, vendor client, network access, or platform-specific
    discovery logic. Adapters supply normalized connector records and explicit mappings.
    """
    kinds = resource_kind_map if resource_kind_map is not None else DEFAULT_RESOURCE_KINDS
    metrics = metric_map if metric_map is not None else DEFAULT_METRICS
    if set(metrics) != set(REQUIRED_METRICS):
        raise ValueError(f"metric_map must define exactly {sorted(REQUIRED_METRICS)}")
    if len(set(metrics.values())) != len(metrics):
        raise ValueError("metric_map source names must be unique")
    resource_ids = [resource.resource_id for resource in resources]
    if len(resource_ids) != len(set(resource_ids)):
        raise ValueError("duplicate resource IDs cannot be normalized")
    by_resource: dict[str, dict[str, float]] = defaultdict(dict)
    for sample in telemetry:
        canonical = next((key for key, source_name in metrics.items() if sample.metric == source_name), None)
        if canonical is None:
            continue
        if canonical in by_resource[sample.resource_id]:
            raise ValueError(f"duplicate metric {canonical} for {sample.resource_id}")
        by_resource[sample.resource_id][canonical] = float(sample.value)
    nodes = []
    for resource in resources:
        values = by_resource.get(resource.resource_id, {})
        missing = set(REQUIRED_METRICS) - values.keys()
        if missing:
            raise ValueError(f"{resource.resource_id} missing required metrics: {sorted(missing)}")
        latency, error = values["latency_ms"], values["error_rate"]
        queue, cpu = values["queue_depth"], values["cpu_utilization"]
        if latency < 0 or not 0 <= error <= 1 or queue < 0 or not 0 <= cpu <= 1:
            raise ValueError(f"invalid metric range for {resource.resource_id}")
        kind = kinds.get(resource.resource_type)
        if kind is None:
            raise ValueError(f"unmapped resource type: {resource.resource_type}")
        pressure = max(cpu, min(queue / 100.0, 1.0), min(latency / 500.0, 1.0), min(error * 10.0, 1.0))
        nodes.append(NodeSignal(resource.resource_id, kind, round(pressure, 6), latency, error, int(queue)))
    ids = {node.node_id for node in nodes}
    edges = [(edge.source_id, edge.target_id) for edge in dependencies]
    if any(source not in ids or target not in ids for source, target in edges):
        raise ValueError("dependency references a resource absent from normalized nodes")
    return nodes, edges
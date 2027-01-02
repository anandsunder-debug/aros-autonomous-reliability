"""Pure vendor-neutral conversion from connector contracts to AROS engine inputs."""
from __future__ import annotations
from collections import defaultdict
import math
from dataclasses import dataclass
from ..connectors import Dependency, Resource, Telemetry
from ..core import NodeSignal
from .mappings import DEFAULT_METRICS, DEFAULT_RESOURCE_KINDS, REQUIRED_METRICS

# CPU is a utilization signal, not a symptom. It may raise pressure only this far
# above the strongest user-visible symptom, so a busy but healthy resource stays quiet.
CPU_CORROBORATION_MARGIN = 0.25

@dataclass(frozen=True)
class NormalizationResult:
    nodes: list[NodeSignal]
    edges: list[tuple[str, str]]
    excluded: dict[str, list[str]]  # resource_id -> missing required metrics

def compute_pressure(latency_ms: float, error_rate: float, queue_depth: float, cpu_utilization: float) -> float:
    """Scalar pressure from symptoms, with CPU as corroborating evidence only."""
    symptom = max(min(queue_depth / 100.0, 1.0), min(latency_ms / 500.0, 1.0), min(error_rate * 10.0, 1.0))
    return round(max(symptom, min(cpu_utilization, symptom + CPU_CORROBORATION_MARGIN)), 6)

def normalize_for_structural_engine(resources: list[Resource], telemetry: list[Telemetry], dependencies: list[Dependency], *, resource_kind_map: dict[str, str] | None = None, metric_map: dict[str, str] | None = None) -> tuple[list[NodeSignal], list[tuple[str, str]]]:
    """Strict normalization: any missing required metric rejects the snapshot."""
    result = normalize_with_report(resources, telemetry, dependencies, resource_kind_map=resource_kind_map, metric_map=metric_map)
    return result.nodes, result.edges

def normalize_with_report(resources: list[Resource], telemetry: list[Telemetry], dependencies: list[Dependency], *, resource_kind_map: dict[str, str] | None = None, metric_map: dict[str, str] | None = None, on_missing: str = "reject", forward_relations: frozenset[str] = frozenset()) -> NormalizationResult:
    """Normalize source records using explicit mappings; reject ambiguous or invalid data.

    Direction: a Dependency means "source depends on target", so faults travel from
    target to source. The engine expects edges in fault-propagation order, therefore
    edges are emitted as (target, source). Relations whose source already influences
    the target (for example "hosts") must be named in ``forward_relations``.

    ``on_missing="exclude"`` drops resources lacking required metrics, together with
    their edges, and reports them in ``excluded``. Values are never imputed. Missing
    telemetry can itself be a symptom, so callers must surface ``excluded``.

    This module contains no simulator, vendor client, network access, or platform-specific
    discovery logic. Adapters supply normalized connector records and explicit mappings.
    """
    if on_missing not in {"reject", "exclude"}:
        raise ValueError("on_missing must be reject or exclude")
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
    nodes, excluded = [], {}
    for resource in resources:
        values = by_resource.get(resource.resource_id, {})
        missing = set(REQUIRED_METRICS) - values.keys()
        if missing and on_missing == "exclude":
            excluded[resource.resource_id] = sorted(missing)
            continue
        if missing:
            raise ValueError(f"{resource.resource_id} missing required metrics: {sorted(missing)}")
        latency, error = values["latency_ms"], values["error_rate"]
        queue, cpu = values["queue_depth"], values["cpu_utilization"]
        if not all(map(math.isfinite, (latency, error, queue, cpu))) or latency < 0 or not 0 <= error <= 1 or queue < 0 or not 0 <= cpu <= 1:
            raise ValueError(f"invalid metric range for {resource.resource_id}")
        kind = kinds.get(resource.resource_type)
        if kind is None:
            raise ValueError(f"unmapped resource type: {resource.resource_type}")
        pressure = compute_pressure(latency, error, queue, cpu)
        nodes.append(NodeSignal(resource.resource_id, kind, pressure, latency, error, int(queue)))
    if not nodes and excluded:
        raise ValueError("no resource has all required metrics")
    known = {node.node_id for node in nodes} | excluded.keys()
    edges = []
    for edge in dependencies:
        if edge.source_id not in known or edge.target_id not in known:
            raise ValueError("dependency references a resource absent from normalized nodes")
        if edge.source_id in excluded or edge.target_id in excluded:
            continue
        edges.append((edge.source_id, edge.target_id) if edge.relation in forward_relations
                     else (edge.target_id, edge.source_id))
    return NormalizationResult(nodes, edges, excluded)

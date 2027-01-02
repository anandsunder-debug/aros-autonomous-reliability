"""Pure vendor-neutral conversion from connector contracts to AROS engine inputs."""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass, replace
import math
from typing import Mapping
from ..connectors import Dependency, Resource, Telemetry
from ..core import NodeSignal
from ..profile import MetricSpec, Profile
from ..scoring import Scores
from .mappings import DEFAULT_PROFILE

# A corroborating metric such as CPU is a utilization signal, not a symptom. It may raise
# pressure only this far above the strongest symptom, so a busy but healthy resource stays quiet.
CPU_CORROBORATION_MARGIN = 0.25

@dataclass(frozen=True)
class NormalizationResult:
    nodes: list[NodeSignal]
    edges: list[tuple[str, str]]
    excluded: dict[str, list[str]]  # resource_id -> missing required metrics

def pressure_from(values: Mapping[str, float], specs: Mapping[str, MetricSpec],
                  normals: Mapping[str, float] | None = None) -> float:
    """Strongest symptom, with corroborating metrics as supporting evidence only."""
    level = {name: specs[name].level(value, (normals or {}).get(name)) for name, value in values.items()}
    symptom = max(v for name, v in level.items() if specs[name].role == "symptom")
    support = max((v for name, v in level.items() if specs[name].role == "corroborating"), default=0.0)
    return round(max(symptom, min(support, symptom + CPU_CORROBORATION_MARGIN)), 6)

def compute_pressure(latency_ms: float, error_rate: float, queue_depth: float, cpu_utilization: float) -> float:
    """Pressure under the default profile."""
    return pressure_from({"latency_ms": latency_ms, "error_rate": error_rate, "queue_depth": queue_depth,
                          "cpu_utilization": cpu_utilization}, DEFAULT_PROFILE.metrics)

def _check_unique(resources: list[Resource]) -> None:
    if len({r.resource_id for r in resources}) != len(resources):
        raise ValueError("duplicate resource IDs cannot be normalized")

def score_thresholds(resources: list[Resource], telemetry: list[Telemetry], specs: Mapping[str, MetricSpec],
                     on_missing: str = "reject") -> Scores:
    """Score one snapshot against fixed full-scale values. Missing values are never imputed."""
    if on_missing not in {"reject", "exclude"}:
        raise ValueError("on_missing must be reject or exclude")
    _check_unique(resources)
    by_source = {spec.source or name: name for name, spec in specs.items()}
    observed: dict[str, dict[str, float]] = defaultdict(dict)
    for sample in telemetry:
        name = by_source.get(sample.metric)
        if name is None: continue
        if name in observed[sample.resource_id]:
            raise ValueError(f"duplicate metric {name} for {sample.resource_id}")
        observed[sample.resource_id][name] = float(sample.value)
    wanted = {spec.relative_to for spec in specs.values()} - {None}
    references: dict[str, dict[str, float]] = defaultdict(dict)
    for sample in telemetry:
        if sample.metric in wanted:
            if sample.metric in references[sample.resource_id]:
                raise ValueError(f"duplicate metric {sample.metric} for {sample.resource_id}")
            references[sample.resource_id][sample.metric] = float(sample.value)
    required = {name for name, spec in specs.items() if spec.required}
    pressures, excluded, metrics = {}, {}, {}
    for resource in resources:
        values, reference = observed.get(resource.resource_id, {}), references.get(resource.resource_id, {})
        normals = {name: reference[specs[name].relative_to] for name in values if specs[name].relative_to in reference}
        missing = sorted(required - values.keys())
        # A relative metric without its normal value cannot be scored, and is never guessed.
        unscaled = [name for name in values if specs[name].relative_to and name not in normals]
        missing += sorted(specs[name].relative_to for name in unscaled if specs[name].required)
        values = {name: value for name, value in values.items() if name not in unscaled}
        if not missing and not any(specs[name].role == "symptom" for name in values):
            missing = ["any symptom metric"]
        if missing and on_missing == "reject":
            raise ValueError(f"{resource.resource_id} missing required metrics: {missing}")
        if missing:
            excluded[resource.resource_id] = missing; continue
        for name, value in values.items():
            top = specs[name].maximum
            if not math.isfinite(value) or value < 0 or (top is not None and value > top):
                raise ValueError(f"invalid metric range for {resource.resource_id}")
        if any(not math.isfinite(v) or v < 0 for v in normals.values()):
            raise ValueError(f"invalid normal value for {resource.resource_id}")
        pressures[resource.resource_id] = pressure_from(values, specs, normals)
        metrics[resource.resource_id] = {**values, **{specs[name].relative_to: v for name, v in normals.items()}}
    return Scores(pressures, excluded, metrics)

def assemble_graph(resources: list[Resource], dependencies: list[Dependency], scores: Scores,
                   kinds: Mapping[str, str], forward_relations: frozenset[str] = frozenset()) -> NormalizationResult:
    """Build engine nodes and edges from scored resources.

    Direction: a Dependency means "source depends on target", so faults travel from
    target to source. The engine expects edges in fault-propagation order, therefore
    edges are emitted as (target, source). Relations whose source already influences
    the target (for example "hosts") must be named in ``forward_relations``.
    """
    _check_unique(resources)
    nodes = []
    for resource in resources:
        if resource.resource_id in scores.excluded: continue
        kind = kinds.get(resource.resource_type)
        if kind is None:
            raise ValueError(f"unmapped resource type: {resource.resource_type}")
        values = dict(scores.metrics.get(resource.resource_id, {}))
        queue = values.get("queue_depth")
        nodes.append(NodeSignal(resource.resource_id, kind, scores.pressures[resource.resource_id],
                                values.get("latency_ms"), values.get("error_rate"),
                                None if queue is None else int(queue), values))
    if not nodes and scores.excluded:
        raise ValueError("no resource has all required metrics")
    known = {resource.resource_id for resource in resources}
    edges = []
    for edge in dependencies:
        if edge.source_id not in known or edge.target_id not in known:
            raise ValueError("dependency references a resource absent from normalized nodes")
        if edge.source_id in scores.excluded or edge.target_id in scores.excluded:
            continue
        edges.append((edge.source_id, edge.target_id) if edge.relation in forward_relations
                     else (edge.target_id, edge.source_id))
    return NormalizationResult(nodes, edges, dict(scores.excluded))

def normalize_for_structural_engine(resources: list[Resource], telemetry: list[Telemetry], dependencies: list[Dependency], *, resource_kind_map: dict[str, str] | None = None, metric_map: dict[str, str] | None = None) -> tuple[list[NodeSignal], list[tuple[str, str]]]:
    """Strict normalization: any missing required metric rejects the snapshot."""
    result = normalize_with_report(resources, telemetry, dependencies, resource_kind_map=resource_kind_map, metric_map=metric_map)
    return result.nodes, result.edges

def normalize_with_report(resources: list[Resource], telemetry: list[Telemetry], dependencies: list[Dependency], *, resource_kind_map: dict[str, str] | None = None, metric_map: dict[str, str] | None = None, on_missing: str = "reject", forward_relations: frozenset[str] = frozenset(), profile: Profile | None = None) -> NormalizationResult:
    """Score a snapshot with thresholds and build the graph; reject ambiguous or invalid data.

    ``on_missing="exclude"`` drops resources lacking required metrics, together with
    their edges, and reports them in ``excluded``. Missing telemetry can itself be a
    symptom, so callers must surface ``excluded``.
    """
    profile = profile or DEFAULT_PROFILE
    specs = dict(profile.metrics)
    if metric_map is not None:
        if set(metric_map) != set(specs):
            raise ValueError(f"metric_map must define exactly {sorted(specs)}")
        if len(set(metric_map.values())) != len(metric_map):
            raise ValueError("metric_map source names must be unique")
        specs = {name: replace(spec, source=metric_map[name]) for name, spec in specs.items()}
    scores = score_thresholds(resources, telemetry, specs, on_missing)
    return assemble_graph(resources, dependencies, scores,
                          profile.kinds if resource_kind_map is None else resource_kind_map, forward_relations)

"""Connect a read-only connector to the structural runtime, observe-only."""
from __future__ import annotations
from dataclasses import replace
from datetime import datetime
import uuid
from .adaptation import DEFAULT_PROFILE, assemble_graph, normalize_with_report, split_by_freshness
from .connectors import ConnectorContext, utc_now, validate_connector_output
from .runtime import AROSRuntime
from .contracts import check_capability
from .profile import Profile
from .scoring import validate_scores

DEFAULT_MAX_AGE_SECONDS = 300.0

def run_connector_cycle(runtime: AROSRuntime, connector, context: ConnectorContext, *,
                        resource_kind_map: dict[str, str] | None = None,
                        metric_map: dict[str, str] | None = None,
                        on_missing: str = "exclude",
                        forward_relations: frozenset[str] = frozenset(),
                        max_age_seconds: float = DEFAULT_MAX_AGE_SECONDS,
                        now: datetime | None = None,
                        cycle_id: str | None = None,
                        profile: Profile | None = None, scorer=None, gate=None) -> dict:
    """Discover, collect, normalize and rank once. Never dispatches an action.

    There is deliberately no action-provider parameter: live telemetry may be
    incomplete, and the ranker is not validated on production data. Stale samples
    are dropped, so a resource with only old data is reported as excluded. Pass
    ``now`` to replay recorded data. ``scorer`` and ``gate`` are optional plugins; the
    gate limits which resources may be proposed for action. A failure is recorded as evidence, then raised.
    """
    if runtime.policy.mode != "observe_only":
        raise ValueError("connector cycles require an observe_only runtime policy")
    if scorer is not None: check_capability(scorer, "scoring")
    if gate is not None: check_capability(gate, "gating")
    if scorer is not None and metric_map is not None:
        raise ValueError("metric_map applies only to the built-in snapshot scoring")
    profile = profile or DEFAULT_PROFILE
    kinds = profile.kinds if resource_kind_map is None else resource_kind_map
    keep_history = scorer is not None and scorer.manifest.metadata.get("history") == "true"
    cycle_id = cycle_id or str(uuid.uuid4())
    scoped = replace(context, correlation_id=cycle_id)
    stage = "discover"
    try:
        resources = connector.discover(context)
        stage = "collect"; telemetry = connector.collect(context, resources)
        stage = "topology"; dependencies = connector.dependencies(context, resources)
        stage = "validate"; validate_connector_output(context, resources, telemetry, dependencies)
        stage = "freshness"; usable, stale = split_by_freshness(telemetry, now or utc_now(), max_age_seconds, keep_history=keep_history)
        if telemetry and not usable:
            raise ValueError("all telemetry is stale or dated in the future")
        stage = "normalize"
        if scorer is None:
            normalized = normalize_with_report(resources, usable, dependencies, resource_kind_map=kinds, metric_map=metric_map,
                                               on_missing=on_missing, forward_relations=forward_relations, profile=profile)
        else:
            stage = "score"; scores = validate_scores(scorer.score(scoped, resources, usable), {r.resource_id for r in resources})
            stage = "normalize"; normalized = assemble_graph(resources, dependencies, scores, kinds, forward_relations)
        eligible = None
        if gate is not None:
            stage = "gate"; pressures = {n.node_id: n.pressure for n in normalized.nodes}
            eligible = set(gate.update(scoped, dict(pressures)))
            if not eligible <= pressures.keys(): raise ValueError("gate returned unknown resources")
    except Exception as exc:
        runtime.record_failure(cycle_id, stage, exc); raise
    coverage = {"discovered": len(resources), "normalized": len(normalized.nodes), "excluded": normalized.excluded,
                "rejected_samples": len(stale), "max_age_seconds": max_age_seconds,
                "eligible": None if eligible is None else sorted(eligible)}
    runtime.store.append(cycle_id, "normalization_recorded", coverage)
    result = runtime.run_cycle(normalized.nodes, normalized.edges, cycle_id=cycle_id, context=context, eligible=eligible)
    return {**result, "normalization": coverage}

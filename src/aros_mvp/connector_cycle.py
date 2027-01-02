"""Connect a read-only connector to the structural runtime, observe-only."""
from __future__ import annotations
from datetime import datetime
import uuid
from .adaptation import normalize_with_report, split_by_freshness
from .connectors import ConnectorContext, utc_now, validate_connector_output
from .runtime import AROSRuntime

DEFAULT_MAX_AGE_SECONDS = 300.0

def run_connector_cycle(runtime: AROSRuntime, connector, context: ConnectorContext, *,
                        resource_kind_map: dict[str, str] | None = None,
                        metric_map: dict[str, str] | None = None,
                        on_missing: str = "exclude",
                        forward_relations: frozenset[str] = frozenset(),
                        max_age_seconds: float = DEFAULT_MAX_AGE_SECONDS,
                        now: datetime | None = None,
                        cycle_id: str | None = None) -> dict:
    """Discover, collect, normalize and rank once. Never dispatches an action.

    There is deliberately no action-provider parameter: live telemetry may be
    incomplete, and the ranker is not validated on production data. Stale samples
    are dropped, so a resource with only old data is reported as excluded. Pass
    ``now`` to replay recorded data. A failure is recorded as evidence, then raised.
    """
    if runtime.policy.mode != "observe_only":
        raise ValueError("connector cycles require an observe_only runtime policy")
    cycle_id = cycle_id or str(uuid.uuid4())
    stage = "discover"
    try:
        resources = connector.discover(context)
        stage = "collect"; telemetry = connector.collect(context, resources)
        stage = "topology"; dependencies = connector.dependencies(context, resources)
        stage = "validate"; validate_connector_output(context, resources, telemetry, dependencies)
        stage = "freshness"; usable, stale = split_by_freshness(telemetry, now or utc_now(), max_age_seconds)
        if telemetry and not usable:
            raise ValueError("all telemetry is stale or dated in the future")
        stage = "normalize"
        normalized = normalize_with_report(resources, usable, dependencies,
            resource_kind_map=resource_kind_map, metric_map=metric_map,
            on_missing=on_missing, forward_relations=forward_relations)
    except Exception as exc:
        runtime.record_failure(cycle_id, stage, exc); raise
    coverage = {"discovered": len(resources), "normalized": len(normalized.nodes), "excluded": normalized.excluded,
                "rejected_samples": len(stale), "max_age_seconds": max_age_seconds}
    runtime.store.append(cycle_id, "normalization_recorded", coverage)
    result = runtime.run_cycle(normalized.nodes, normalized.edges, cycle_id=cycle_id, context=context)
    return {**result, "normalization": coverage}

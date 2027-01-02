"""Connect a read-only connector to the structural runtime, observe-only."""
from __future__ import annotations
import uuid
from .adaptation import normalize_with_report
from .connectors import ConnectorContext, validate_connector_output
from .runtime import AROSRuntime

def run_connector_cycle(runtime: AROSRuntime, connector, context: ConnectorContext, *,
                        resource_kind_map: dict[str, str] | None = None,
                        metric_map: dict[str, str] | None = None,
                        on_missing: str = "exclude",
                        forward_relations: frozenset[str] = frozenset(),
                        cycle_id: str | None = None) -> dict:
    """Discover, collect, normalize and rank once. Never dispatches an action.

    There is deliberately no action-provider parameter: live telemetry may be
    incomplete, and the ranker is not validated on production data. Resources
    excluded for missing metrics are recorded in the evidence store.
    """
    if runtime.policy.mode != "observe_only":
        raise ValueError("connector cycles require an observe_only runtime policy")
    resources = connector.discover(context)
    telemetry = connector.collect(context, resources)
    dependencies = connector.dependencies(context, resources)
    validate_connector_output(context, resources, telemetry, dependencies)
    normalized = normalize_with_report(resources, telemetry, dependencies,
        resource_kind_map=resource_kind_map, metric_map=metric_map,
        on_missing=on_missing, forward_relations=forward_relations)
    cycle_id = cycle_id or str(uuid.uuid4())
    coverage = {"discovered": len(resources), "normalized": len(normalized.nodes), "excluded": normalized.excluded}
    runtime.store.append(cycle_id, "normalization_recorded", coverage)
    result = runtime.run_cycle(normalized.nodes, normalized.edges, cycle_id=cycle_id)
    return {**result, "normalization": coverage}

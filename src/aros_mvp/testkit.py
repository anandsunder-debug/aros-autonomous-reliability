"""Conformance checks for plugin authors. Use from any test runner:

    from aros_mvp.testkit import check_plugin
    def test_conformance(): check_plugin(build(), context)

``execute`` is never called unless ``allow_actions=True``, because it may act for real.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import timedelta
from .adaptation import DEFAULT_METRIC_SPECS
from .connectors import CAPABILITY_METHODS, ConnectorContext, ConnectorManifest, Resource, Telemetry, utc_now, validate_connector_output
from .contracts import validate_ranking
from .core import NodeSignal, coerce_receipt
from .scoring import validate_scores

def sample_resources(context: ConnectorContext) -> list[Resource]:
    return [Resource(name, kind, name, "testkit", context.tenant_id, context.environment) for name, kind in (("api", "service"), ("db", "database"))]

def sample_series(context: ConnectorContext, steps: int = 120, seconds: int = 30) -> list[Telemetry]:
    """A healthy service and a database that degrades near the end."""
    end, out = utc_now(), []
    for step in range(steps):
        for resource in ("api", "db"):
            bad = resource == "db" and step >= steps - 5
            values = {"latency_ms": 450 if bad else 50 + step % 7, "error_rate": .08 if bad else .001 * (1 + step % 3),
                      "queue_depth": 80 if bad else 2 + step % 4, "cpu_utilization": .9 if bad else .2 + .01 * (step % 5)}
            out += [Telemetry(resource, name, values[name], "u", end - timedelta(seconds=seconds * (steps - 1 - step)), "testkit", context.tenant_id)
                    for name in DEFAULT_METRIC_SPECS]
    return out

def _unchanged(call, *inputs):
    before = deepcopy(inputs); result = call(*inputs)
    assert inputs == before, "plugin modified its inputs"
    return result

def check_plugin(plugin, context: ConnectorContext, *, allow_actions: bool = False) -> set[str]:
    """Raise if a declared capability breaks its contract. Returns the capabilities exercised."""
    manifest = getattr(plugin, "manifest", None)
    assert isinstance(manifest, ConnectorManifest), "plugin must expose a ConnectorManifest as .manifest"
    assert manifest.capabilities, "plugin declares no capability"
    for capability in manifest.capabilities:
        assert callable(getattr(plugin, CAPABILITY_METHODS[capability], None)), f"missing {CAPABILITY_METHODS[capability]}()"
    can, done = manifest.capabilities, set()
    if "discovery" in can:
        resources = plugin.discover(context); telemetry, dependencies = [], []
        if "telemetry" in can: telemetry = _unchanged(plugin.collect, context, resources); done.add("telemetry")
        if "topology" in can: dependencies = _unchanged(plugin.dependencies, context, resources); done.add("topology")
        validate_connector_output(context, resources, telemetry, dependencies); done.add("discovery")
    resources = sample_resources(context)
    if "scoring" in can:
        series = sample_series(context)
        if manifest.metadata.get("history") != "true": series = series[-2 * len(DEFAULT_METRIC_SPECS):]
        validate_scores(_unchanged(plugin.score, context, resources, series), {r.resource_id for r in resources}); done.add("scoring")
    if "ranking" in can:
        nodes = [NodeSignal("db", "database", .9), NodeSignal("api", "api", .4)]; edges = [("db", "api")]
        first = validate_ranking(_unchanged(plugin.rank, context, nodes, edges), {"api", "db"})
        assert first == plugin.rank(context, nodes, edges), "ranking is not repeatable"
        validate_ranking(plugin.rank(context, [], []), set()); done.add("ranking")
    if "gating" in can:
        for pressures in ({"api": .1, "db": .9}, {"api": .1}, {}):
            assert set(_unchanged(plugin.update, context, pressures)) <= pressures.keys(), "gate returned an unknown resource"
        done.add("gating")
    if "verification" in can:
        status = _unchanged(plugin.verify, context, [])
        assert isinstance(status, dict) and status.get("status"), "verify must return a dict with a status"; done.add("verification")
    if "actions" in can and allow_actions:
        action = {"target": "db", "action": "testkit_noop", "expected_relief": .1, "idempotency_key": "testkit"}
        coerce_receipt(_unchanged(plugin.execute, context, action), action, "testkit"); done.add("actions")
    return done

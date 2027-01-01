from aros_mvp.connectors import ConnectorContext, Resource, Telemetry
from aros_mvp.adaptation import normalize_for_structural_engine
from aros_mvp.v09 import build_action_plan
from tests.simulators.genericity_sources import KubernetesLikeConnectorSimulator, LegacyMiddlewareConnectorSimulator, NOW
from aros_mvp.connectors import validate_connector_output

def evaluate(connector, context, metric_map, kind_map):
    resources, telemetry, dependencies = connector.snapshot(context)
    validate_connector_output(context, resources, telemetry, dependencies)
    nodes, edges = normalize_for_structural_engine(resources, telemetry, dependencies, metric_map=metric_map, resource_kind_map=kind_map)
    return build_action_plan(nodes, edges), nodes, edges

def test_unseen_legacy_platform_uses_same_engine_without_engine_changes():
    context = ConnectorContext("tenant-a", "prod")
    kplan, knodes, kedges = evaluate(KubernetesLikeConnectorSimulator(), context,
        {"latency_ms":"http_latency_p95_ms","error_rate":"http_error_ratio","queue_depth":"work_queue","cpu_utilization":"container_cpu_ratio"},
        {"service":"api","database":"database"})
    lplan, lnodes, ledges = evaluate(LegacyMiddlewareConnectorSimulator(), context,
        {"latency_ms":"jvm_http_p95","error_rate":"jvm_http_errors","queue_depth":"executor_backlog","cpu_utilization":"process_cpu"},
        {"application":"api","database":"database"})
    assert [n.kind for n in knodes] == [n.kind for n in lnodes]
    assert [n.pressure for n in knodes] == [n.pressure for n in lnodes]
    assert len(kedges) == len(ledges) == 1
    assert [x["score"] for x in kplan["root_cause_hypotheses"]] == [x["score"] for x in lplan["root_cause_hypotheses"]]
    assert [x["component_kind"] for x in kplan["actions"]] == [x["component_kind"] for x in lplan["actions"]]
    assert kplan["actions"][0]["component_kind"] == "database"

def test_missing_and_duplicate_metrics_fail_closed():
    context = ConnectorContext("tenant-a", "prod")
    resources = [Resource("x", "service", "x", "test", context.tenant_id, context.environment)]
    sample = Telemetry("x", "latency_ms", 10, "ms", NOW, "test", context.tenant_id)
    try:
        normalize_for_structural_engine(resources, [sample], [])
    except ValueError as exc:
        assert "missing required metrics" in str(exc)
    else:
        assert False, "missing metrics must fail"
    complete = [sample, sample, Telemetry("x","error_rate",.01,"ratio",NOW,"test",context.tenant_id),
                Telemetry("x","queue_depth",1,"count",NOW,"test",context.tenant_id),
                Telemetry("x","cpu_utilization",.2,"ratio",NOW,"test",context.tenant_id)]
    try:
        normalize_for_structural_engine(resources, complete, [])
    except ValueError as exc:
        assert "duplicate metric" in str(exc)
    else:
        assert False, "duplicate metrics must fail"
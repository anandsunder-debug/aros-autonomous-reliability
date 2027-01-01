from datetime import datetime, timezone
from aros_mvp.connectors import ConnectorContext, Dependency, Resource, Telemetry, validate_connector_output
from aros_mvp.genericity import normalize_for_structural_engine
from aros_mvp.v09 import build_action_plan

NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)

class KubernetesLikeConnector:
    def snapshot(self, ctx):
        resources = [Resource("k8s:api", "service", "checkout-api", "kubernetes", ctx.tenant_id, ctx.environment), Resource("k8s:db", "database", "orders-db", "kubernetes", ctx.tenant_id, ctx.environment)]
        values = {"k8s:api": {"http_latency_p95_ms":90,"http_error_ratio":.01,"work_queue":8,"container_cpu_ratio":.30}, "k8s:db": {"http_latency_p95_ms":260,"http_error_ratio":.04,"work_queue":78,"container_cpu_ratio":.88}}
        telemetry = [Telemetry(rid, metric, value, "native", NOW, "prometheus", ctx.tenant_id) for rid, metrics in values.items() for metric, value in metrics.items()]
        return resources, telemetry, [Dependency("k8s:api", "k8s:db", "calls", ctx.tenant_id)]

class LegacyMiddlewareConnector:
    def snapshot(self, ctx):
        resources = [Resource("jvm:checkout", "application", "checkout-api", "tomcat", ctx.tenant_id, ctx.environment), Resource("ora:orders", "database", "orders-db", "oracle", ctx.tenant_id, ctx.environment)]
        values = {"jvm:checkout": {"jvm_http_p95":90,"jvm_http_errors":.01,"executor_backlog":8,"process_cpu":.30}, "ora:orders": {"jvm_http_p95":260,"jvm_http_errors":.04,"executor_backlog":78,"process_cpu":.88}}
        telemetry = [Telemetry(rid, metric, value, "native", NOW, "legacy-agent", ctx.tenant_id) for rid, metrics in values.items() for metric, value in metrics.items()]
        return resources, telemetry, [Dependency("jvm:checkout", "ora:orders", "jdbc_calls", ctx.tenant_id)]

def evaluate(connector, ctx, metric_map, kind_map):
    resources, telemetry, dependencies = connector.snapshot(ctx)
    validate_connector_output(ctx, resources, telemetry, dependencies)
    nodes, edges = normalize_for_structural_engine(resources, telemetry, dependencies, metric_map=metric_map, resource_kind_map=kind_map)
    return build_action_plan(nodes, edges), nodes, edges

def test_unseen_legacy_platform_uses_same_engine_without_engine_changes():
    ctx = ConnectorContext("tenant-a", "prod")
    kplan, knodes, kedges = evaluate(KubernetesLikeConnector(), ctx, {"latency_ms":"http_latency_p95_ms","error_rate":"http_error_ratio","queue_depth":"work_queue","cpu_utilization":"container_cpu_ratio"}, {"service":"api","database":"database"})
    lplan, lnodes, ledges = evaluate(LegacyMiddlewareConnector(), ctx, {"latency_ms":"jvm_http_p95","error_rate":"jvm_http_errors","queue_depth":"executor_backlog","cpu_utilization":"process_cpu"}, {"application":"api","database":"database"})
    assert [n.kind for n in knodes] == [n.kind for n in lnodes]
    assert [n.pressure for n in knodes] == [n.pressure for n in lnodes]
    assert len(kedges) == len(ledges) == 1
    assert [x["score"] for x in kplan["root_cause_hypotheses"]] == [x["score"] for x in lplan["root_cause_hypotheses"]]
    assert [x["component_kind"] for x in kplan["actions"]] == [x["component_kind"] for x in lplan["actions"]]
    assert kplan["actions"][0]["component_kind"] == "database"

def test_missing_and_duplicate_metrics_fail_closed():
    ctx = ConnectorContext("tenant-a", "prod")
    resources = [Resource("x", "service", "x", "test", ctx.tenant_id, ctx.environment)]
    sample = Telemetry("x", "latency_ms", 10, "ms", NOW, "test", ctx.tenant_id)
    try: normalize_for_structural_engine(resources, [sample], [])
    except ValueError as exc: assert "missing required metrics" in str(exc)
    else: assert False, "missing metrics must fail"
    complete = [sample, sample, Telemetry("x","error_rate",.01,"ratio",NOW,"test",ctx.tenant_id), Telemetry("x","queue_depth",1,"count",NOW,"test",ctx.tenant_id), Telemetry("x","cpu_utilization",.2,"ratio",NOW,"test",ctx.tenant_id)]
    try: normalize_for_structural_engine(resources, complete, [])
    except ValueError as exc: assert "duplicate metric" in str(exc)
    else: assert False, "duplicate metrics must fail"

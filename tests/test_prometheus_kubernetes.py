from datetime import timezone
import pytest
from aros_mvp.connectors import ConnectorContext
from aros_mvp.prometheus_kubernetes import AdapterError, JsonHttpClient, PrometheusClient, PrometheusKubernetesConnector

def fixture_transport(url, headers, timeout):
    if "/deployments" in url:
        return {"items": [{"metadata": {"name": "api", "namespace": "default", "uid": "dep-1"},
                           "spec": {"selector": {"matchLabels": {"app": "api"}}}}]}
    if "/pods" in url:
        return {"items": [{"metadata": {"name": "api-abc", "namespace": "default", "uid": "pod-1",
            "labels": {"app": "api", "aros_resource_id": "k8s:pod:pod-1"}}, "status": {"phase": "Running"}}]}
    if "/services" in url:
        return {"items": [{"metadata": {"name": "api-svc", "namespace": "default", "uid": "svc-1"},
                           "spec": {"selector": {"app": "api"}}}]}
    if url.endswith("/api/v1/nodes"): return {"items": [{"metadata": {"name": "worker-1", "uid": "node-1"}}]}
    if "/api/v1/query?" in url:
        return {"status": "success", "data": {"resultType": "vector", "result": [
            {"metric": {"aros_resource_id": "k8s:pod:pod-1"}, "value": [1700000000, "0.72"]}]}}
    raise AssertionError(url)

def make_connector():
    return PrometheusKubernetesConnector({"kubernetes_url": "https://k8s.example", "prometheus_url": "https://prom.example",
        "prometheus_queries": {"cpu_pressure": "up"}, "metric_units": {"cpu_pressure": "ratio"}}, fixture_transport)

def test_discovery_and_prometheus_normalization():
    c, ctx = make_connector(), ConnectorContext("tenant-a", "prod")
    resources = c.discover(ctx)
    assert {r.resource_type for r in resources} == {"deployment", "pod", "service", "node"}
    samples = c.collect(ctx, resources)
    assert len(samples) == 1 and samples[0].value == .72
    assert samples[0].observed_at.tzinfo == timezone.utc

def test_selector_topology_only_emits_observed_selector_edges():
    c, ctx = make_connector(), ConnectorContext("tenant-a", "prod")
    edges = c.dependencies(ctx, c.discover(ctx))
    assert {(e.relation, e.target_id) for e in edges} == {
        ("manages_pod", "k8s:pod:pod-1"), ("selects_pod", "k8s:pod:pod-1")}

def test_snapshot_is_read_only_and_contract_validated():
    s = make_connector().collect_snapshot(ConnectorContext("tenant-a", "prod"))
    assert s["mode"] == "read_only" and s["evidence"]["production_actuation"] is False
    assert s["evidence"]["resource_count"] == 4

def test_bearer_auth_and_timeout():
    seen = {}
    c = JsonHttpClient("https://example", "secret", 3, transport=lambda u,h,t: seen.update(headers=h, timeout=t) or {"ok": True})
    assert c.get("/health") == {"ok": True}
    assert seen["headers"]["Authorization"] == "Bearer secret" and seen["timeout"] == 3

@pytest.mark.parametrize("payload", [
    {"status": "error", "data": {}},
    {"status": "success", "data": {"resultType": "matrix", "result": []}},
    {"status": "success", "data": {"resultType": "vector", "result": "bad"}}])
def test_prometheus_bad_response_rejected(payload):
    c = PrometheusClient({"prometheus_url": "https://prom.example"}, lambda *a: payload)
    with pytest.raises(AdapterError): c.query("up")

def test_transport_failure_is_sanitized():
    c = JsonHttpClient("https://example", transport=lambda *a: (_ for _ in ()).throw(TimeoutError()))
    with pytest.raises(AdapterError, match="TimeoutError"): c.get("/health")

def test_invalid_configuration_rejected():
    with pytest.raises(ValueError): PrometheusKubernetesConnector({"kubernetes_url": "https://k8s"})

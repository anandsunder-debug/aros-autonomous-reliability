"""Regression tests for Kubernetes mapping, fault direction, coverage and CPU pressure."""
from datetime import datetime, timezone
import json
from urllib.parse import parse_qs, urlparse
import pytest
from aros_mvp.adaptation import compute_pressure, normalize_for_structural_engine, normalize_with_report
from aros_mvp.connector_cycle import run_connector_cycle
from aros_mvp.connectors import ConnectorContext, Dependency, Resource, Telemetry
from aros_mvp.prometheus_kubernetes import PrometheusKubernetesConnector
from aros_mvp.runtime import AROSRuntime, RuntimePolicy, RuntimeStore
from aros_mvp.v09 import build_action_plan, rank_root_causes
from tests.simulators.genericity_sources import NOW

METRICS = ("latency_ms", "error_rate", "queue_depth", "cpu_utilization")
HEALTHY, FAILING, SYMPTOM = (50, .001, 2, .2), (420, .05, 10, .5), (400, .02, 5, .2)

def res(rid, kind): return Resource(rid, kind, rid, "kubernetes", "t", "e")
def tel(rid, values, skip=()):
    return [Telemetry(rid, m, v, "u", NOW, "p", "t") for m, v in zip(METRICS, values) if m not in skip]
def dep(a, b, relation="selects_pod"): return Dependency(a, b, relation, "t")

@pytest.mark.parametrize("kind", ["pod", "deployment", "service", "node"])
def test_kubernetes_kinds_map_by_default(kind):
    nodes, _ = normalize_for_structural_engine([res("x", kind)], tel("x", HEALTHY), [])
    assert len(nodes) == 1

def test_unknown_kind_still_rejected():
    with pytest.raises(ValueError, match="unmapped resource type"):
        normalize_for_structural_engine([res("x", "mystery")], tel("x", HEALTHY), [])

def test_cluster_node_never_receives_an_action():
    nodes, _ = normalize_for_structural_engine([res("n", "node")], tel("n", FAILING), [])
    assert build_action_plan(nodes, [])["actions"] == []

@pytest.mark.parametrize("count", [1, 3])
def test_failing_pod_outranks_its_service(count):
    pods = [f"pod{i}" for i in range(count)]
    nodes, edges = normalize_for_structural_engine(
        [res("svc", "service"), *(res(p, "pod") for p in pods)],
        tel("svc", SYMPTOM) + [s for p in pods for s in tel(p, FAILING)], [dep("svc", p) for p in pods])
    assert rank_root_causes(nodes, edges)[0]["node_id"] in pods

def test_called_database_outranks_slow_caller():
    nodes, edges = normalize_for_structural_engine([res("api", "service"), res("db", "database")],
        tel("api", SYMPTOM) + tel("db", FAILING), [dep("api", "db", "calls")])
    assert edges == [("db", "api")]
    assert rank_root_causes(nodes, edges)[0]["node_id"] == "db"

def test_forward_relation_keeps_direction():
    r = normalize_with_report([res("n", "node"), res("p", "pod")], tel("n", HEALTHY) + tel("p", HEALTHY),
        [dep("n", "p", "hosts")], forward_relations=frozenset({"hosts"}))
    assert r.edges == [("n", "p")]

def test_exclude_reports_gap_and_drops_its_edges():
    args = ([res("svc", "service"), res("a", "pod"), res("b", "pod")],
            tel("svc", HEALTHY) + tel("a", HEALTHY) + tel("b", HEALTHY, skip=("queue_depth",)),
            [dep("svc", "a"), dep("svc", "b")])
    with pytest.raises(ValueError, match="missing required metrics"): normalize_for_structural_engine(*args)
    r = normalize_with_report(*args, on_missing="exclude")
    assert r.excluded == {"b": ["queue_depth"]} and r.edges == [("a", "svc")]
    assert {n.node_id for n in r.nodes} == {"svc", "a"}

def test_exclude_still_rejects_invalid_unknown_and_empty():
    with pytest.raises(ValueError, match="invalid metric range"):
        normalize_with_report([res("a", "pod")], tel("a", (50, 2, 1, .1)), [], on_missing="exclude")
    with pytest.raises(ValueError, match="absent"):
        normalize_with_report([res("a", "pod")], tel("a", HEALTHY), [dep("a", "ghost")], on_missing="exclude")
    with pytest.raises(ValueError, match="no resource"):
        normalize_with_report([res("a", "pod")], [], [], on_missing="exclude")
    with pytest.raises(ValueError, match="on_missing"):
        normalize_with_report([], [], [], on_missing="guess")

def test_cpu_alone_is_not_a_fault_but_corroborates_one():
    assert compute_pressure(50, .001, 2, 1.0) < .55
    assert compute_pressure(260, .04, 78, .88) == .88
    assert compute_pressure(450, 0, 0, .1) == .9

def transport(url, headers, timeout):
    meta = lambda name, uid, **kw: {"name": name, "namespace": "default", "uid": uid, **kw}
    if "/deployments" in url: return {"items": [{"metadata": meta("api", "d"), "spec": {"selector": {"matchLabels": {"app": "api"}}}}]}
    if "/pods" in url: return {"items": [{"metadata": meta("p1", "p1", labels={"app": "api"})}, {"metadata": meta("p2", "p2", labels={"app": "api"})}]}
    if "/services" in url: return {"items": [{"metadata": meta("svc", "s"), "spec": {"selector": {"app": "api"}}}]}
    if url.endswith("/nodes"): return {"items": [{"metadata": meta("w", "w")}]}
    metric = parse_qs(urlparse(url).query)["query"][0]
    data = {"k8s:service:s": SYMPTOM, "k8s:pod:p1": FAILING, "k8s:pod:p2": HEALTHY}
    return {"status": "success", "data": {"resultType": "vector", "result": [
        {"metric": {"aros_resource_id": rid}, "value": [1700000000, str(v[METRICS.index(metric)])]} for rid, v in data.items()]}}

def connector():
    return PrometheusKubernetesConnector({"kubernetes_url": "https://k", "prometheus_url": "https://p",
        "prometheus_queries": {m: m for m in METRICS}}, transport)

def test_connector_cycle_end_to_end(tmp_path):
    store = RuntimeStore(tmp_path / "x.db")
    result = run_connector_cycle(AROSRuntime(store), connector(), ConnectorContext("t", "e"),
                                 now=datetime.fromtimestamp(1700000060, tz=timezone.utc))
    assert result["ranking"][0]["node_id"] == "k8s:pod:p1"
    assert result["decision"]["status"] == "ABSTAIN" and result["dispatch"]["status"] == "NOT_DISPATCHED"
    assert set(result["normalization"]["excluded"]) == {"k8s:deployment:d", "k8s:node:w"}
    assert store.verify_chain()
    with store._connect() as db:
        row = db.execute("SELECT payload FROM events WHERE event_type='normalization_recorded'").fetchone()
    assert json.loads(row[0]) == result["normalization"]

def test_connector_cycle_rejects_acting_policy(tmp_path):
    runtime = AROSRuntime(RuntimeStore(tmp_path / "x.db"), RuntimePolicy(mode="simulation"))
    with pytest.raises(ValueError, match="observe_only"):
        run_connector_cycle(runtime, connector(), ConnectorContext("t", "e"))

"""Behaviour found by running against a real cluster: private CAs, token rotation, call edges."""
import http.server, json, shutil, ssl, subprocess, threading
from urllib.parse import urlparse
import pytest
from aros_mvp import main as cli
from aros_mvp.adaptation import DEFAULT_RESOURCE_KINDS, assemble_graph
from aros_mvp.connectors import ConnectorContext
from aros_mvp.prometheus_kubernetes import AdapterError, JsonHttpClient, PrometheusKubernetesConnector
from aros_mvp.scoring import Scores

CONTEXT = ConnectorContext("t", "e")
BASE = {"kubernetes_url": "https://k", "prometheus_url": "https://p", "namespaces": ["a", "b"], "call_graph_query": "calls"}

def pod(uid, app, ns="a"): return {"metadata": {"name": uid, "namespace": ns, "uid": uid, "labels": {"app": app}}}
def service(name, ns="a"): return {"metadata": {"name": name, "namespace": ns, "uid": f"s-{ns}-{name}"}, "spec": {"selector": {"app": name}}}

class World:
    def __init__(self, series): self.series, self.pods = series, {"a": [pod("w1", "web"), pod("w2", "web"), pod("d1", "db")], "b": [pod("x1", "db", "b"), pod("o1", "only", "b")]}
    def __call__(self, url, headers, timeout):
        path = urlparse(url).path; ns = path.split("/namespaces/")[1].split("/")[0] if "/namespaces/" in path else None
        if path.endswith("/pods"): return {"items": self.pods[ns]}
        if path.endswith("/services"): return {"items": {"a": [service("web"), service("db")], "b": [service("db", "b"), service("only", "b")]}[ns]}
        if path.endswith(("/deployments", "/nodes")): return {"items": []}
        return {"status": "success", "data": {"resultType": "vector", "result": [{"metric": m, "value": [1, v]} for m, v in self.series]}}

def calls(series, **config):
    connector = PrometheusKubernetesConnector({**BASE, **config}, World(series))
    resources = connector.discover(CONTEXT)
    return {(d.source_id.split(":")[-1], d.target_id.split(":")[-1]) for d in connector.dependencies(CONTEXT, resources) if d.relation == "calls"}

def test_pod_to_service_calls_become_pod_edges():
    assert calls([({"aros_resource_id": "k8s:pod:w1", "server": "db"}, "3")]) == {("w1", "d1")}

@pytest.mark.parametrize("server,expected", [("db.b", {("w1", "x1")}), ("db.b.svc.cluster.local:5432", {("w1", "x1")}), ("only", set()), ("ghost", set())])
def test_service_names_resolve_by_namespace_and_are_never_guessed(server, expected):
    assert calls([({"aros_resource_id": "k8s:pod:w1", "server": server}, "1")]) == expected

def test_service_graph_metrics_with_service_names_on_both_sides():
    labels = {"call_source_label": "client"}
    assert calls([({"client": "web", "server": "db"}, "1")], **labels) == {("w1", "d1"), ("w2", "d1")}
    assert calls([({"client": "db", "server": "web"}, "1")], **labels) == set()  # "db" exists in two namespaces

@pytest.mark.parametrize("series", [({"aros_resource_id": "k8s:pod:w1", "server": "db"}, "0"), ({"aros_resource_id": "k8s:pod:w1", "server": "db"}, "NaN"),
                                    ({"server": "db"}, "1"), ({"aros_resource_id": "k8s:pod:gone", "server": "db"}, "1"), ({"aros_resource_id": "k8s:pod:w1", "server": "web"}, "0")])
def test_idle_unlabelled_or_unknown_calls_ignored(series): assert calls([series]) == set()

def test_call_edges_point_from_callee_to_caller_in_the_engine():
    connector = PrometheusKubernetesConnector({**BASE}, World([({"aros_resource_id": "k8s:pod:w1", "server": "db"}, "1")]))
    resources = [r for r in connector.discover(CONTEXT) if r.resource_id in ("k8s:pod:w1", "k8s:pod:d1")]
    graph = assemble_graph(resources, connector.dependencies(CONTEXT, resources), Scores({r.resource_id: .5 for r in resources}), DEFAULT_RESOURCE_KINDS)
    assert graph.edges == [("k8s:pod:d1", "k8s:pod:w1")]

def test_pod_created_between_calls_does_not_break_the_snapshot():
    world = World([]); connector = PrometheusKubernetesConnector(BASE, world); resources = connector.discover(CONTEXT)
    world.pods["a"].append(pod("new", "web"))
    known = {r.resource_id for r in resources}
    assert all({d.source_id, d.target_id} <= known for d in connector.dependencies(CONTEXT, resources))

def test_rotated_token_file_is_picked_up(tmp_path):
    token, seen = tmp_path / "token", []; token.write_text("one")
    def transport(url, headers, timeout): seen.append(headers["Authorization"]); return {"items": []}
    connector = PrometheusKubernetesConnector({**BASE, "kubernetes_token_file": str(token)}, transport)
    connector.k8s.discover(); token.write_text("two\n"); connector.k8s.discover()
    assert seen[0] == "Bearer one" and seen[-1] == "Bearer two"
    token.unlink()
    with pytest.raises(AdapterError, match="kubernetes_token_file"): connector.k8s.discover()

@pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl")
def test_private_ca_over_real_tls(tmp_path, monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1"); cert, key = tmp_path / "c.pem", tmp_path / "k.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=lab", "-addext", "subjectAltName=IP:127.0.0.1",
                    "-keyout", key, "-out", cert], check=True, capture_output=True)
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(json.dumps({"items": []}).encode())
        def log_message(self, *args): pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); tls.load_cert_chain(cert, key)
    server.socket = tls.wrap_socket(server.socket, server_side=True); threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"https://127.0.0.1:{server.server_port}"
    try:
        assert JsonHttpClient(url, ca_file=cert).get("/") == {"items": []}
        with pytest.raises(AdapterError, match="certificate not trusted"): JsonHttpClient(url).get("/")
    finally: server.shutdown(); server.server_close()

def test_invalid_tls_settings_rejected(tmp_path):
    with pytest.raises(AdapterError, match="CA file"): JsonHttpClient("https://x", ca_file=tmp_path / "none.pem")
    with pytest.raises(ValueError, match="verify_tls"): JsonHttpClient("https://x", ca_file="c", verify_tls=False)

def test_command_line_explains_a_failed_cycle(tmp_path, capsys, monkeypatch):
    class Broken:
        def describe(self): return {}
        def run_once(self): raise AdapterError("upstream HTTP status 403")
    monkeypatch.setattr(cli, "load_pipeline", lambda path: Broken())
    assert cli.main(["run", "--config", "x"]) == 1
    captured = capsys.readouterr(); assert "403" in captured.err and "403" not in captured.out

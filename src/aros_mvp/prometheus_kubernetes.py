"""Read-only Prometheus + Kubernetes adapter for AROS v0.13.1."""
from __future__ import annotations
from datetime import datetime, timezone
import json, math, ssl
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from .connectors import ConnectorContext, ConnectorManifest, Dependency, Resource, Telemetry, validate_connector_output

class AdapterError(RuntimeError):
    """Sanitized upstream/API error."""

def _secret(config, direct_key, file_key):
    if config.get(direct_key): return str(config[direct_key])
    if config.get(file_key):
        try: return Path(str(config[file_key])).read_text(encoding="utf-8").strip()
        except OSError as exc: raise AdapterError(f"unable to read configured {file_key}") from exc
    return None

class JsonHttpClient:
    def __init__(self, base_url, token=None, timeout=5.0, verify_tls=True, transport=None):
        if not base_url.startswith(("http://", "https://")): raise ValueError("API base URL must use http:// or https://")
        if not 0 < timeout <= 30: raise ValueError("timeout must be in (0, 30]")
        self.base_url, self.token, self.timeout = base_url.rstrip("/"), token, timeout
        self.verify_tls, self.transport = verify_tls, transport

    def get(self, path, params=None):
        url = self.base_url + path + (("?" + urlencode(params)) if params else "")
        headers = {"Accept": "application/json"}
        if self.token: headers["Authorization"] = "Bearer " + self.token
        if self.transport:
            try: result = self.transport(url, headers, self.timeout)
            except Exception as exc: raise AdapterError(f"upstream request failed: {type(exc).__name__}") from exc
        else:
            context = ssl._create_unverified_context() if url.startswith("https://") and not self.verify_tls else None
            try:
                with urlopen(Request(url, headers=headers, method="GET"), timeout=self.timeout, context=context) as response:
                    result = json.loads(response.read().decode("utf-8"))
            except HTTPError as exc: raise AdapterError(f"upstream HTTP status {exc.code}") from exc
            except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                raise AdapterError(f"upstream request failed: {type(exc).__name__}") from exc
        if not isinstance(result, dict): raise AdapterError("upstream returned non-object JSON")
        return result

class PrometheusClient:
    def __init__(self, config, transport=None):
        self.http = JsonHttpClient(str(config["prometheus_url"]), _secret(config, "prometheus_token", "prometheus_token_file"),
            float(config.get("timeout_seconds", 5)), bool(config.get("verify_tls", True)), transport)
    def query(self, expression):
        if not expression.strip(): raise ValueError("PromQL expression cannot be empty")
        payload = self.http.get("/api/v1/query", {"query": expression})
        if payload.get("status") != "success": raise AdapterError("Prometheus query did not succeed")
        data = payload.get("data")
        if not isinstance(data, dict) or data.get("resultType") != "vector" or not isinstance(data.get("result"), list):
            raise AdapterError("Prometheus response is not a valid instant vector")
        return data["result"]

class KubernetesClient:
    def __init__(self, config, transport=None):
        self.http = JsonHttpClient(str(config["kubernetes_url"]), _secret(config, "kubernetes_token", "kubernetes_token_file"),
            float(config.get("timeout_seconds", 5)), bool(config.get("verify_tls", True)), transport)
        self.namespaces = config.get("namespaces") or ["default"]
    def list_items(self, path):
        items = self.http.get(path).get("items")
        if not isinstance(items, list) or any(not isinstance(x, dict) for x in items):
            raise AdapterError("Kubernetes list response is malformed")
        return items
    def discover(self):
        deployments, pods, services = [], [], []
        for namespace in self.namespaces:
            ns = quote(str(namespace), safe="")
            deployments += self.list_items(f"/apis/apps/v1/namespaces/{ns}/deployments")
            pods += self.list_items(f"/api/v1/namespaces/{ns}/pods")
            services += self.list_items(f"/api/v1/namespaces/{ns}/services")
        nodes = self.list_items("/api/v1/nodes")
        return deployments, pods, services, nodes

class PrometheusKubernetesConnector:
    def __init__(self, config, transport=None):
        if not config.get("kubernetes_url") or not config.get("prometheus_url"):
            raise ValueError("kubernetes_url and prometheus_url are required")
        self.config = dict(config)
        self.k8s, self.prom = KubernetesClient(config, transport), PrometheusClient(config, transport)
    @property
    def manifest(self):
        return ConnectorManifest("prometheus-kubernetes", "0.13.1",
            capabilities=frozenset({"discovery", "telemetry", "topology"}),
            supported_platforms=frozenset({"kubernetes", "prometheus"}),
            metadata={"mode": "read_only", "actuation": "disabled"})
    @staticmethod
    def _rid(kind, obj):
        meta = obj.get("metadata") or {}
        uid = meta.get("uid") or f"{meta.get('namespace','default')}/{meta.get('name','unknown')}"
        return f"k8s:{kind}:{uid}"
    def discover(self, context):
        deployments, pods, services, nodes = self.k8s.discover()
        resources = []
        for kind, items in (("deployment", deployments), ("pod", pods), ("service", services), ("node", nodes)):
            for obj in items:
                meta = obj.get("metadata") or {}
                resources.append(Resource(self._rid(kind, obj), kind, str(meta.get("name", "unknown")),
                    "kubernetes", context.tenant_id, context.environment,
                    {"namespace": meta.get("namespace", "cluster"), "labels": meta.get("labels") or {},
                     "phase": (obj.get("status") or {}).get("phase"), "uid": meta.get("uid")}))
        return resources
    def dependencies(self, context, resources):
        deployments, pods, services, _ = self.k8s.discover()
        edges = []
        for kind, parents in (("deployment", deployments), ("service", services)):
            for parent in parents:
                selector = ((parent.get("spec") or {}).get("selector") or {})
                if isinstance(selector, dict) and "matchLabels" in selector: selector = selector["matchLabels"]
                if not isinstance(selector, dict) or not selector: continue
                pmeta = parent.get("metadata") or {}
                for pod in pods:
                    meta = pod.get("metadata") or {}
                    labels = meta.get("labels") or {}
                    if meta.get("namespace") == pmeta.get("namespace") and all(labels.get(k) == v for k, v in selector.items()):
                        edges.append(Dependency(self._rid(kind, parent), self._rid("pod", pod),
                            "selects_pod" if kind == "service" else "manages_pod", context.tenant_id,
                            {"evidence": "Kubernetes label selector"}))
        return edges
    def collect(self, context, resources):
        queries = self.config.get("prometheus_queries") or {}
        if not isinstance(queries, dict): raise ValueError("prometheus_queries must be a mapping")
        id_label = str(self.config.get("resource_id_label", "aros_resource_id"))
        known = {r.resource_id for r in resources}
        samples = []
        for metric, expression in queries.items():
            for series in self.prom.query(str(expression)):
                labels = series.get("metric") or {}
                resource_id = labels.get(id_label)
                pair = series.get("value")
                if resource_id not in known or not isinstance(pair, list) or len(pair) != 2: continue
                try:
                    value = float(pair[1]); observed = datetime.fromtimestamp(float(pair[0]), tz=timezone.utc)
                except (TypeError, ValueError, OverflowError, OSError): continue
                if not math.isfinite(value): continue
                units = self.config.get("metric_units") or {}
                samples.append(Telemetry(resource_id, str(metric), value, str(units.get(metric, "unknown")),
                    observed, "prometheus", context.tenant_id, {str(k): str(v) for k, v in labels.items()}))
        return samples
    def collect_snapshot(self, context):
        resources = self.discover(context)
        telemetry = self.collect(context, resources)
        dependencies = self.dependencies(context, resources)
        validate_connector_output(context, resources, telemetry, dependencies)
        return {"connector": self.manifest.name, "connector_version": self.manifest.version, "mode": "read_only",
            "resources": [r.__dict__ for r in resources], "telemetry": [t.__dict__ for t in telemetry],
            "dependencies": [d.__dict__ for d in dependencies],
            "evidence": {"resource_count": len(resources), "telemetry_count": len(telemetry),
                         "dependency_count": len(dependencies), "production_actuation": False}}

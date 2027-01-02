# AROS v0.13.1 — Prometheus + Kubernetes read-only adapter

## Scope
Adds a real HTTP adapter for Kubernetes REST and Prometheus HTTP APIs using the Python standard library. It is read-only: no Kubernetes write endpoints, workload mutations, or remediation calls exist.

## Configuration
In a config file this connector is the plugin `prometheus-kubernetes`. These keys go under `[plugins.connector.settings]`.

Configure kubernetes_url, prometheus_url, optional kubernetes_token_file and prometheus_token_file, namespaces, timeout_seconds, verify_tls, prometheus_queries, resource_id_label (default aros_resource_id), and metric_units. Token files are preferred. Token files are re-read on every request, because Kubernetes rotates them. Most clusters use a private certificate: set `kubernetes_ca_file` (and `prometheus_ca_file` if needed) instead of turning `verify_tls` off. TLS verification is enabled by default; timeout is capped at 30 seconds.

## Discovery and topology
Discovers deployments, pods and services in configured namespaces, plus cluster nodes. It creates deployment-to-pod and service-to-pod edges only when Kubernetes label selectors match. These represent ownership/selection, not proven runtime request dependencies. It does not fabricate service-to-database or cross-service call edges.

### Call edges
Selector edges point at Services and Deployments, which usually have no metrics, so on their own they give the ranker nothing. Set `call_graph_query` to a client-side request metric to add pod-to-pod `calls` edges:

- `call_source_label` (default: `resource_id_label`) names the caller, as a resource ID or a Service name.
- `call_target_label` (default: `server`) names the called Service: `db`, `db.namespace` or a full cluster DNS name.
- A Service stands for the pods it selects. Unknown or ambiguous names are dropped.

OpenTelemetry service-graph metrics fit when their names match your Services: `call_graph_query = "rate(traces_service_graph_request_total[1m])"` with `call_source_label = "client"`.

### Choosing the latency query and scale
**Correction (v0.19):** earlier guidance set one scale for all services, at 4-8 times the slowest service's normal average. That fails when services differ in speed. On Train Ticket it missed every fault in a service that normally answers in 3 ms.

- **Compare each service with its own normal.** Add a query for the normal value, and refer to it with `relative_to`:

      latency_ms = { full_scale = 10, relative_to = "latency_normal_ms" }

  `full_scale = 10` means ten times normal counts as fully unhealthy. Resources without a normal value are excluded and reported.
- **Use a long window that ends before the recent past** for the normal value, for example `[6h] offset 30m`. A fault that lasts longer than the offset slowly becomes "normal".
- **Use average latency** (`rate(sum) / rate(count)`), not a percentile. An average can hide a problem that affects few requests, so keep your percentile alerts.
- Latency alone cannot see faults that only cause errors. Keep an error metric.

The evidence is in [train-ticket-results.md](train-ticket-results.md) and [live-cluster-results.md](live-cluster-results.md).

### Labelling pod metrics
With Prometheus pod discovery, one relabel rule adds the resource ID:

    - source_labels: [__meta_kubernetes_pod_uid]
      target_label: aros_resource_id
      replacement: "k8s:pod:$1"

## Telemetry
Prometheus instant-vector queries are explicitly configured. A series is attached only when its configured resource_id_label matches a discovered resource ID. Unmatched series are discarded rather than guessed. Metric names, units and PromQL are user-configured. Malformed and non-finite samples are ignored.

## Security and limitations
- Kubernetes permissions should be read-only get/list for deployments, pods, services and nodes, scoped to required namespaces where possible.
- Prometheus needs query access only.
- No dynamic plugin loading, secret-manager integration, retries, watch stream, pagination, distributed polling or production action provider.
- RBAC failures fail the snapshot; partial discovery is not silently reported as complete.
- Adapter exposes normalized resources, telemetry and topology; `connector_cycle.run_connector_cycle` maps them into NodeSignal and runs one observe-only runtime cycle. Scheduling remains external.
- CI uses deterministic HTTP fixtures. A manual run on a real single-node cluster is described in [live-cluster-results.md](live-cluster-results.md).

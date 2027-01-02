# AROS v0.13.1 — Prometheus + Kubernetes read-only adapter

## Scope
Adds a real HTTP adapter for Kubernetes REST and Prometheus HTTP APIs using the Python standard library. It is read-only: no Kubernetes write endpoints, workload mutations, or remediation calls exist.

## Configuration
In a config file this connector is the plugin `prometheus-kubernetes`. These keys go under `[plugins.connector.settings]`.

Configure kubernetes_url, prometheus_url, optional kubernetes_token_file and prometheus_token_file, namespaces, timeout_seconds, verify_tls, prometheus_queries, resource_id_label (default aros_resource_id), and metric_units. Token files are preferred. TLS verification is enabled by default; timeout is capped at 30 seconds.

## Discovery and topology
Discovers deployments, pods and services in configured namespaces, plus cluster nodes. It creates deployment-to-pod and service-to-pod edges only when Kubernetes label selectors match. These represent ownership/selection, not proven runtime request dependencies. It does not fabricate service-to-database or cross-service call edges.

## Telemetry
Prometheus instant-vector queries are explicitly configured. A series is attached only when its configured resource_id_label matches a discovered resource ID. Unmatched series are discarded rather than guessed. Metric names, units and PromQL are user-configured. Malformed and non-finite samples are ignored.

## Security and limitations
- Kubernetes permissions should be read-only get/list for deployments, pods, services and nodes, scoped to required namespaces where possible.
- Prometheus needs query access only.
- No dynamic plugin loading, secret-manager integration, retries, watch stream, pagination, distributed polling or production action provider.
- RBAC failures fail the snapshot; partial discovery is not silently reported as complete.
- Adapter exposes normalized resources, telemetry and topology; `connector_cycle.run_connector_cycle` maps them into NodeSignal and runs one observe-only runtime cycle. Scheduling remains external.
- CI uses deterministic HTTP fixtures. It proves protocol/normalization behavior, not connectivity to a user's cluster.

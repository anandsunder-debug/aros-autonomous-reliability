"""Deterministic test doubles. These are not production adapters."""
from datetime import datetime, timezone
from aros_mvp.connectors import Dependency, Resource, Telemetry

NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)

class KubernetesLikeConnectorSimulator:
    """Fixture-only connector vocabulary resembling Kubernetes/Prometheus."""
    def snapshot(self, context):
        resources = [
            Resource("k8s:api", "service", "checkout-api", "kubernetes", context.tenant_id, context.environment),
            Resource("k8s:db", "database", "orders-db", "kubernetes", context.tenant_id, context.environment),
        ]
        values = {
            "k8s:api": {"http_latency_p95_ms": 90, "http_error_ratio": .01, "work_queue": 8, "container_cpu_ratio": .30},
            "k8s:db": {"http_latency_p95_ms": 260, "http_error_ratio": .04, "work_queue": 78, "container_cpu_ratio": .88},
        }
        telemetry = [Telemetry(rid, metric, value, "native", NOW, "prometheus-simulator", context.tenant_id)
                     for rid, metrics in values.items() for metric, value in metrics.items()]
        return resources, telemetry, [Dependency("k8s:api", "k8s:db", "calls", context.tenant_id)]

class LegacyMiddlewareConnectorSimulator:
    """Fixture-only Tomcat/JVM/Oracle vocabulary; no live middleware connection."""
    def snapshot(self, context):
        resources = [
            Resource("jvm:checkout", "application", "checkout-api", "tomcat", context.tenant_id, context.environment),
            Resource("ora:orders", "database", "orders-db", "oracle", context.tenant_id, context.environment),
        ]
        values = {
            "jvm:checkout": {"jvm_http_p95": 90, "jvm_http_errors": .01, "executor_backlog": 8, "process_cpu": .30},
            "ora:orders": {"jvm_http_p95": 260, "jvm_http_errors": .04, "executor_backlog": 78, "process_cpu": .88},
        }
        telemetry = [Telemetry(rid, metric, value, "native", NOW, "legacy-agent-simulator", context.tenant_id)
                     for rid, metrics in values.items() for metric, value in metrics.items()]
        return resources, telemetry, [Dependency("jvm:checkout", "ora:orders", "jdbc_calls", context.tenant_id)]
"""Default profile; platform-specific profiles belong to connectors or configuration."""
from ..core import ACTION_BY_KIND
from ..profile import MetricSpec, Profile

DEFAULT_RESOURCE_KINDS = {
    "service": "api", "application": "api", "middleware": "worker",
    "worker": "worker", "database": "database", "network": "network", "cache": "cache",
    # Kubernetes workload kinds. "host" has no default action, so a cluster node can
    # be ranked as a hypothesis but never receives an action.
    "pod": "worker", "deployment": "worker", "node": "host",
}

DEFAULT_METRIC_SPECS = {
    "latency_ms": MetricSpec(500.0),
    "error_rate": MetricSpec(0.1, maximum=1.0),
    "queue_depth": MetricSpec(100.0),
    "cpu_utilization": MetricSpec(1.0, role="corroborating", maximum=1.0),
}
DEFAULT_METRICS = {name: name for name in DEFAULT_METRIC_SPECS}
REQUIRED_METRICS = frozenset(DEFAULT_METRIC_SPECS)
DEFAULT_PROFILE = Profile(DEFAULT_METRIC_SPECS, DEFAULT_RESOURCE_KINDS, ACTION_BY_KIND)

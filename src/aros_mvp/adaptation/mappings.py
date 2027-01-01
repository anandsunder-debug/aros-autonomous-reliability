"""Default canonical mappings; platform-specific mappings belong in connector config."""
DEFAULT_RESOURCE_KINDS = {
    "service": "api", "application": "api", "middleware": "worker",
    "worker": "worker", "database": "database", "network": "network", "cache": "cache",
}

DEFAULT_METRICS = {
    "latency_ms": "latency_ms", "error_rate": "error_rate",
    "queue_depth": "queue_depth", "cpu_utilization": "cpu_utilization",
}

REQUIRED_METRICS = frozenset({"latency_ms", "error_rate", "queue_depth", "cpu_utilization"})
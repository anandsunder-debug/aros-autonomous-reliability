from dataclasses import dataclass

@dataclass(frozen=True)
class Observation:
    tick: int
    service_id: str
    latency_ms: float
    error_rate: float
    request_rate: float
    cpu_utilization: float
    queue_depth: int
    topology_snapshot_id: str
    telemetry_source: str

    def as_agent_payload(self):
        return {
            "tick": self.tick, "service_id": self.service_id,
            "latency_ms": self.latency_ms, "error_rate": self.error_rate,
            "request_rate": self.request_rate, "cpu_utilization": self.cpu_utilization,
            "queue_depth": self.queue_depth,
            "topology_snapshot_id": self.topology_snapshot_id,
            "telemetry_source": self.telemetry_source,
        }

@dataclass(frozen=True)
class RecoverySample:
    tick: int
    available: bool
    latency_ms: float
    error_rate: float

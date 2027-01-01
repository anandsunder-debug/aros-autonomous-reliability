"""Deterministic three-service simulator. This is synthetic, not production telemetry."""
from dataclasses import dataclass

@dataclass
class ServiceState:
    service_id: str
    capacity: float
    utilization: float = 0.55
    latency_ms: float = 55.0
    error_rate: float = 0.001
    queue_depth: int = 5
    available: bool = True
    replicas: int = 2

class ServiceSimulator:
    def __init__(self):
        self.services = {
            "api": ServiceState("api", 1.0),
            "worker": ServiceState("worker", 1.0, utilization=.68),
            "database": ServiceState("database", 1.0, utilization=.62),
        }
        self.tick = 0
        self.fault_onset_tick = 4
        self.action_receipts = []
        self.topology_id = "synthetic-api-worker-database-v1"

    def step(self):
        self.tick += 1
        w = self.services["worker"]
        if self.tick == 1:
            w.utilization, w.queue_depth, w.latency_ms = .73, 18, 85.0
        elif self.tick == 2:
            w.utilization, w.queue_depth, w.latency_ms = .81, 36, 135.0
        elif self.tick == 3:
            w.utilization, w.queue_depth, w.latency_ms = .89, 55, 185.0
        elif self.tick >= self.fault_onset_tick and w.replicas == 2:
            w.utilization = min(.99, w.utilization + .025)
            w.queue_depth += 14
            w.latency_ms += 65
            w.error_rate = min(.5, w.error_rate + .035)
            if w.queue_depth >= 90:
                w.available = False
        elif w.replicas >= 3:
            self._settle_worker()
        return self.observe("worker")

    def observe(self, service_id):
        from .models import Observation
        s = self.services[service_id]
        return Observation(self.tick, service_id, s.latency_ms, s.error_rate,
                           100.0, s.utilization, s.queue_depth,
                           self.topology_id, "synthetic-telemetry-adapter")

    def execute(self, action):
        """Execute only the simulator's allowlisted scale-out action."""
        if action != "scale_worker_one_replica":
            raise ValueError("action is outside the simulator policy envelope")
        w = self.services["worker"]
        if w.replicas >= 4:
            raise ValueError("replica ceiling reached")
        w.replicas += 1
        w.utilization = max(.35, w.utilization - .28)
        w.queue_depth = max(3, int(w.queue_depth * .28))
        w.latency_ms = max(45.0, w.latency_ms * .42)
        w.error_rate = max(.001, w.error_rate * .2)
        w.available = True
        receipt = {"action_id": f"scale-worker-{self.tick}-{w.replicas}",
                   "action": action, "tick": self.tick,
                   "replicas_after": w.replicas, "executor": "simulator"}
        self.action_receipts.append(receipt)
        return receipt

    def _settle_worker(self):
        w = self.services["worker"]
        w.utilization = max(.38, w.utilization - .025)
        w.queue_depth = max(2, w.queue_depth - 3)
        w.latency_ms = max(48.0, w.latency_ms - 7.0)
        w.error_rate = max(.001, w.error_rate - .008)
        w.available = True

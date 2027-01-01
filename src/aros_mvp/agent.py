"""Agent process boundary: only contracted telemetry observations enter here."""
from .models import Observation

class ReliabilityAgent:
    def __init__(self):
        self.prediction = None
        self.action_taken = False

    def observe(self, observation: Observation):
        payload = observation.as_agent_payload()
        if any(k in payload for k in ("ground_truth", "fault_onset_tick", "future_state")):
            raise ValueError("ground-truth leakage into agent")
        if self.prediction is None and observation.queue_depth >= 30 and observation.latency_ms >= 120:
            self.prediction = {
                "predicted_fault_tick": observation.tick + 2,
                "recorded_tick": observation.tick,
                "basis": "queue_depth>=30 and latency_ms>=120",
            }
        if (not self.action_taken and observation.queue_depth >= 65
                and observation.latency_ms >= 240 and observation.error_rate >= .03):
            self.action_taken = True
            return "scale_worker_one_replica"
        return None

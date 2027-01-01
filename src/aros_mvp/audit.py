"""Evaluator-side independent evidence checks. Never imported by the agent."""
import hashlib, json
from dataclasses import asdict
from .models import RecoverySample

class EventLedger:
    def __init__(self):
        self._events = []

    def append(self, event_type, payload, tick):
        previous = self._events[-1]["sha256"] if self._events else "GENESIS"
        body = {"seq": len(self._events), "tick": tick, "type": event_type,
                "payload": payload, "previous": previous}
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self._events.append({**body, "sha256": digest})
        return digest

    def verify(self):
        previous = "GENESIS"
        for i, event in enumerate(self._events):
            body = {k: event[k] for k in ("seq", "tick", "type", "payload", "previous")}
            digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            if event["seq"] != i or event["previous"] != previous or event["sha256"] != digest:
                return False
            previous = digest
        return True

class IndependentEvaluator:
    def __init__(self, fault_onset_tick):
        self._fault_onset_tick = fault_onset_tick
        self._samples = []
        self._executed = []
        self._fault_observed = False
        self.ledger = EventLedger()

    def record_truth(self, tick, state):
        sample = RecoverySample(tick, state.available, state.latency_ms, state.error_rate)
        self._samples.append(sample)
        self.ledger.append("ground_truth_sample", asdict(sample), tick)

    def record_fault_state(self, tick, state):
        degraded = (not state.available or state.latency_ms > 100 or state.error_rate > .01)
        if tick == self._fault_onset_tick and degraded:
            self._fault_observed = True
        self.ledger.append("pre_intervention_fault_state", {
            "tick": tick, "available": state.available,
            "latency_ms": state.latency_ms, "error_rate": state.error_rate,
            "degraded": degraded,
        }, tick)

    def record_execution(self, receipt):
        self._executed.append(receipt["action_id"])
        self.ledger.append("independent_action_receipt", receipt, receipt["tick"])

    def evaluate(self, prediction, claimed_action_ids):
        pred_ok = bool(prediction and prediction["recorded_tick"] < self._fault_onset_tick)
        pred_error = (prediction["predicted_fault_tick"] - self._fault_onset_tick) if prediction else None
        missing = sorted(set(claimed_action_ids) - set(self._executed))
        healthy_streak = 0
        recovered_at = None
        for s in self._samples:
            healthy = s.available and s.latency_ms <= 100 and s.error_rate <= .01
            healthy_streak = healthy_streak + 1 if healthy else 0
            if healthy_streak >= 3 and recovered_at is None:
                recovered_at = s.tick
        return {
            "fault_independently_observed": self._fault_observed,
            "prediction_recorded_before_fault": pred_ok,
            "prediction_lead_ticks": self._fault_onset_tick - prediction["recorded_tick"] if pred_ok else None,
            "forecast_error_ticks": pred_error,
            "claimed_actions": len(claimed_action_ids),
            "independently_confirmed_actions": len(self._executed),
            "missing_action_receipts": missing,
            "recovery_independently_confirmed": recovered_at is not None,
            "recovery_confirmed_at_tick": recovered_at,
            "ledger_integrity": self.ledger.verify(),
            "integrity_pass": self._fault_observed and pred_ok and not missing and recovered_at is not None and self.ledger.verify(),
            "evidence_authority": "INDEPENDENT_SIMULATOR_EVALUATOR",
        }

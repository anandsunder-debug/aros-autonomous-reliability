"""Simulation-specific action provider used behind the AROS MIG boundary.

This is a local test/simulation provider, not a production actuator or a MIG
server extension. It models idempotent bounded actions and injectable failures.
"""
from __future__ import annotations
from .core import ActionReceipt

class MIGSimulationProvider:
    def __init__(self, state: dict[str, float], *, fail_targets: set[str] | None = None,
                 timeout_targets: set[str] | None = None):
        self.state = state
        self.fail_targets = fail_targets or set()
        self.timeout_targets = timeout_targets or set()
        self._keys: dict[str, ActionReceipt] = {}
        self.calls = 0

    def execute(self, action: dict, idempotency_key: str) -> ActionReceipt:
        if idempotency_key in self._keys:
            return self._keys[idempotency_key]
        target = action["target"]
        self.calls += 1
        if target in self.timeout_targets:
            raise TimeoutError("simulation provider deadline exceeded")
        if target in self.fail_targets:
            receipt = ActionReceipt(f"mig-sim-{self.calls}", target, action["action"],
                                    "rejected", self.state.get(target, 0.0),
                                    self.state.get(target, 0.0))
            self._keys[idempotency_key] = receipt
            return receipt
        before = float(self.state.get(target, 0.0))
        after = round(before * (1.0 - float(action["expected_relief"])), 6)
        self.state[target] = after
        receipt = ActionReceipt(f"mig-sim-{self.calls}", target, action["action"],
                                "executed", before, after)
        self._keys[idempotency_key] = receipt
        return receipt

"""Gate plugin: per-resource baseline plus persistence. Needs the ``temporal`` extra."""
from __future__ import annotations
from .. import __version__
from ..connectors import ConnectorManifest

class TemporalGatePlugin:
    """Settings are the fields of GateConfig. State lasts as long as the process."""
    manifest = ConnectorManifest("temporal", __version__, capabilities=frozenset({"gating"}))

    def __init__(self, settings: dict):
        from ..temporal_gate import GateConfig, TemporalGate
        self._new, self.config = TemporalGate, GateConfig(**settings)
        self._gates: dict = {}; self._absent: dict[str, int] = {}
        self._memory = self.config.baseline_window + self.config.baseline_gap + self.config.window

    def update(self, context, pressures):
        gated = {}
        for resource in sorted(self._gates.keys() | pressures.keys()):
            seen = resource in pressures
            self._absent[resource] = 0 if seen else self._absent.get(resource, 0) + 1
            if self._absent[resource] > self._memory:
                del self._gates[resource], self._absent[resource]; continue
            gate = self._gates.setdefault(resource, self._new([resource], self.config))
            result = gate.update({resource: pressures[resource]} if seen else {})
            if seen: gated.update(result)
        return gated

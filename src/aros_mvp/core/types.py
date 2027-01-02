"""Shared value types."""
from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class NodeSignal:
    node_id: str
    kind: str
    pressure: float
    latency_ms: float
    error_rate: float
    queue_depth: int

@dataclass(frozen=True)
class Action:
    target: str
    kind: str
    action: str
    expected_relief: float
    score: float

@dataclass(frozen=True)
class ActionReceipt:
    action_id: str
    target: str
    action: str
    status: str
    pressure_before: float | None
    pressure_after: float | None

"""Shared value types."""
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass(frozen=True)
class NodeSignal:
    node_id: str
    kind: str
    pressure: float
    # None means the metric was not observed. Ranking and planning use only `pressure`.
    latency_ms: float | None = None
    error_rate: float | None = None
    queue_depth: int | None = None
    metrics: dict[str, float] = field(default_factory=dict, hash=False)  # evidence only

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

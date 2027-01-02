"""Scoring contract: turn connector telemetry into one pressure per resource."""
from __future__ import annotations
from dataclasses import dataclass, field
import math
from typing import Any, Mapping

@dataclass(frozen=True)
class Scores:
    """Every discovered resource belongs in exactly one of ``pressures`` and ``excluded``."""
    pressures: Mapping[str, float]
    excluded: Mapping[str, list[str]] = field(default_factory=dict)  # resource -> reasons
    metrics: Mapping[str, Mapping[str, float]] = field(default_factory=dict)  # evidence only

def validate_scores(scores: Any, resource_ids: set[str]) -> Scores:
    """Check plugin output. A resource the scorer forgot is reported, never ignored."""
    if not isinstance(scores, Scores): raise ValueError("scorer must return Scores")
    unknown = (scores.pressures.keys() | scores.excluded.keys() | scores.metrics.keys()) - resource_ids
    if unknown: raise ValueError(f"scorer returned unknown resources: {sorted(unknown)}")
    both = scores.pressures.keys() & scores.excluded.keys()
    if both: raise ValueError(f"resources both scored and excluded: {sorted(both)}")
    bad = sorted(r for r, p in scores.pressures.items() if isinstance(p, bool) or not isinstance(p, (int, float)) or not math.isfinite(p) or p < 0)
    if bad: raise ValueError(f"pressures must be finite and non-negative: {bad}")
    forgotten = {r: ["not_scored"] for r in sorted(resource_ids - scores.pressures.keys() - scores.excluded.keys())}
    return Scores(scores.pressures, {**scores.excluded, **forgotten}, scores.metrics)

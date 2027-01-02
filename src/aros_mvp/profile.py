"""Declared metrics, resource kinds and actions. Nothing here is hard-coded in the engine.

A connector may publish a ``profile`` attribute; a config file can override it.
"""
from __future__ import annotations
from dataclasses import dataclass, field, replace
import math
from typing import Any, Mapping

ROLES = ("symptom", "corroborating")

@dataclass(frozen=True)
class MetricSpec:
    """How one metric contributes to pressure. Higher values must mean worse.

    ``full_scale`` is the value that means pressure 1. A "corroborating" metric, such as
    CPU, can only raise pressure slightly above the strongest symptom.

    With ``relative_to``, each resource is compared with its own normal value, read from
    the metric of that name. ``full_scale`` then means "times normal": 10 gives pressure 1
    at ten times normal and 0 at or below normal. ``minimum_normal`` stops tiny normal
    values from turning noise into a large ratio.
    """
    full_scale: float
    role: str = "symptom"
    required: bool = True
    maximum: float | None = None   # larger values are rejected as invalid
    source: str | None = None      # metric name used by the connector; default: same name
    relative_to: str | None = None
    minimum_normal: float = 1.0

    def __post_init__(self):
        if isinstance(self.full_scale, bool) or not isinstance(self.full_scale, (int, float)) or not (math.isfinite(self.full_scale) and self.full_scale > 0):
            raise ValueError("full_scale must be a positive finite number")
        if self.role not in ROLES: raise ValueError(f"role must be one of {ROLES}")
        if not isinstance(self.required, bool): raise ValueError("required must be true or false")
        if self.source is not None and (not isinstance(self.source, str) or not self.source.strip()):
            raise ValueError("source must be a non-empty string")
        if self.relative_to is not None:
            if not isinstance(self.relative_to, str) or not self.relative_to.strip(): raise ValueError("relative_to must be a metric name")
            if self.full_scale <= 1: raise ValueError("full_scale must be above 1 when relative_to is set, because it means times normal")
        if isinstance(self.minimum_normal, bool) or not isinstance(self.minimum_normal, (int, float)) or not (math.isfinite(self.minimum_normal) and self.minimum_normal > 0):
            raise ValueError("minimum_normal must be a positive finite number")

    def level(self, value: float, normal: float | None = None) -> float:
        """Position between healthy (0) and fully unhealthy (1)."""
        if self.relative_to is None: return min(value / self.full_scale, 1.0)
        if normal is None: raise ValueError("a relative metric needs its normal value")
        return min(max((value / max(normal, self.minimum_normal) - 1) / (self.full_scale - 1), 0.0), 1.0)

@dataclass(frozen=True)
class Profile:
    metrics: Mapping[str, MetricSpec]
    kinds: Mapping[str, str]                 # connector resource type -> AROS kind
    actions: Mapping[str, str] = field(default_factory=dict)  # AROS kind -> action name

    def __post_init__(self):
        if not any(s.role == "symptom" for s in self.metrics.values()):
            raise ValueError("a profile needs at least one symptom metric")
        sources = [s.source or name for name, s in self.metrics.items()]
        if len(set(sources)) != len(sources): raise ValueError("metric source names must be unique")
        if {s.relative_to for s in self.metrics.values()} & set(sources): raise ValueError("relative_to cannot name a scored metric")

    def extended(self, kinds: Mapping[str, str] | None = None, actions: Mapping[str, str] | None = None) -> "Profile":
        return replace(self, kinds={**self.kinds, **(kinds or {})}, actions={**self.actions, **(actions or {})})

def metrics_from_settings(settings: Mapping[str, Any], known: Mapping[str, MetricSpec]) -> dict[str, MetricSpec]:
    """Build the full metric set from settings. Known metrics inherit their defaults."""
    if not isinstance(settings, Mapping) or not settings: raise ValueError("metrics must be a non-empty table")
    out = {}
    for name, values in settings.items():
        if not isinstance(values, Mapping): raise ValueError(f"metric {name!r} must be a table")
        unknown = values.keys() - {"full_scale", "role", "required", "maximum", "source", "relative_to", "minimum_normal"}
        if unknown: raise ValueError(f"metric {name!r} has unknown settings: {sorted(unknown)}")
        if name in known: out[name] = replace(known[name], **values)
        elif "full_scale" in values: out[name] = MetricSpec(**values)
        else: raise ValueError(f"metric {name!r} needs full_scale")
    return out

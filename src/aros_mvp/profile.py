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
    """
    full_scale: float
    role: str = "symptom"
    required: bool = True
    maximum: float | None = None   # larger values are rejected as invalid
    source: str | None = None      # metric name used by the connector; default: same name

    def __post_init__(self):
        if isinstance(self.full_scale, bool) or not isinstance(self.full_scale, (int, float)) or not (math.isfinite(self.full_scale) and self.full_scale > 0):
            raise ValueError("full_scale must be a positive finite number")
        if self.role not in ROLES: raise ValueError(f"role must be one of {ROLES}")
        if not isinstance(self.required, bool): raise ValueError("required must be true or false")
        if self.source is not None and (not isinstance(self.source, str) or not self.source.strip()):
            raise ValueError("source must be a non-empty string")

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

    def extended(self, kinds: Mapping[str, str] | None = None, actions: Mapping[str, str] | None = None) -> "Profile":
        return replace(self, kinds={**self.kinds, **(kinds or {})}, actions={**self.actions, **(actions or {})})

def metrics_from_settings(settings: Mapping[str, Any], known: Mapping[str, MetricSpec]) -> dict[str, MetricSpec]:
    """Build the full metric set from settings. Known metrics inherit their defaults."""
    if not isinstance(settings, Mapping) or not settings: raise ValueError("metrics must be a non-empty table")
    out = {}
    for name, values in settings.items():
        if not isinstance(values, Mapping): raise ValueError(f"metric {name!r} must be a table")
        unknown = values.keys() - {"full_scale", "role", "required", "maximum", "source"}
        if unknown: raise ValueError(f"metric {name!r} has unknown settings: {sorted(unknown)}")
        if name in known: out[name] = replace(known[name], **values)
        elif "full_scale" in values: out[name] = MetricSpec(**values)
        else: raise ValueError(f"metric {name!r} needs full_scale")
    return out

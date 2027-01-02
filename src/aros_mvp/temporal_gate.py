"""Temporal intervention gate: per-resource baselines plus persistence.

Answers "is this unusual for this resource, and has it lasted?" before a resource
may be considered for intervention. Advisory only: it has no action interface.
Missing samples are NaN. They are never imputed and never count as evidence.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass
import warnings
import numpy as np

@dataclass(frozen=True)
class GateConfig:
    threshold: float
    required: int = 1          # samples over threshold needed ...
    window: int = 1            # ... among the last `window` samples
    use_baseline: bool = True
    baseline_window: int = 24
    baseline_gap: int = 6      # newest samples kept out of the baseline

    def __post_init__(self):
        if not 1 <= self.required <= self.window:
            raise ValueError("required must be between 1 and window")
        if self.baseline_window < 4 or self.baseline_gap < 0:
            raise ValueError("baseline_window must be >= 4 and baseline_gap >= 0")

def deviations(series: np.ndarray, config: GateConfig) -> np.ndarray:
    """Deviation from each resource's trailing median. Axes: [..., time, resource].

    Without enough history (half of baseline_window observed) the result is NaN,
    so a newly seen resource cannot trigger an intervention.
    """
    series = np.asarray(series, dtype=float)
    if not config.use_baseline:
        return series.copy()
    out = np.full(series.shape, np.nan)
    width, gap = config.baseline_window, config.baseline_gap
    for t in range(width + gap, series.shape[-2]):
        history = series[..., t - gap - width:t - gap, :]
        enough = np.sum(~np.isnan(history), axis=-2) * 2 >= width
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            median = np.nanmedian(history, axis=-2)
        out[..., t, :] = np.where(enough, series[..., t, :] - median, np.nan)
    return out

def apply_persistence(deviation: np.ndarray, config: GateConfig) -> tuple[np.ndarray, np.ndarray]:
    """Return (triggered, mean deviation over the window). Same axes as the input."""
    over = np.nan_to_num(deviation, nan=-np.inf) >= config.threshold
    seen, filled = ~np.isnan(deviation), np.nan_to_num(deviation, nan=0.0)
    def rolling(values):
        total = np.cumsum(values, axis=-2, dtype=float)
        if config.window < values.shape[-2]:
            lagged = total[..., :-config.window, :].copy()
            total[..., config.window:, :] -= lagged
        return total
    triggered = np.rint(rolling(over)) >= config.required
    return triggered, rolling(filled) / np.maximum(np.rint(rolling(seen)), 1)

class TemporalGate:
    """Streaming form of the same calculation for one fixed set of resources."""
    def __init__(self, resource_ids: list[str], config: GateConfig):
        if not resource_ids or len(set(resource_ids)) != len(resource_ids):
            raise ValueError("resource_ids must be non-empty and unique")
        self.resource_ids, self.config = list(resource_ids), config
        self._history = deque(maxlen=config.baseline_window + config.baseline_gap + config.window)

    def update(self, pressures: dict[str, float]) -> dict[str, float]:
        """Add one sample per resource; return gated resources and mean deviation."""
        unknown = pressures.keys() - set(self.resource_ids)
        if unknown:
            raise ValueError(f"unknown resources: {sorted(unknown)}")
        self._history.append([pressures.get(r, np.nan) for r in self.resource_ids])
        triggered, level = apply_persistence(deviations(np.array(self._history), self.config), self.config)
        return {r: float(level[-1, i]) for i, r in enumerate(self.resource_ids) if triggered[-1, i]}

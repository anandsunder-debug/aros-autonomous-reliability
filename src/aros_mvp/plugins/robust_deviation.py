"""History scorer: how far did each metric move from its own recent normal?

score = (largest recent value - baseline median) / baseline spread, where spread is the
interquartile range. When that is zero, as for bursty metrics that are usually idle, the
standard deviation is used, so an ordinary burst is not mistaken for a huge deviation. A
metric that never varied in the baseline has no scale and is skipped. Higher means worse.
"""
from __future__ import annotations
from datetime import timedelta
from fnmatch import fnmatchcase
import math
from .. import __version__
from ..connectors import ConnectorManifest
from ..scoring import Scores

def _quantile(ordered: list[float], q: float) -> float:
    position = (len(ordered) - 1) * q; low = math.floor(position); high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)

def deviation(baseline: list[float], recent: list[float]) -> float | None:
    """Robust z-score of the largest recent value; None when the baseline never varied."""
    ordered = sorted(baseline)
    if ordered[0] == ordered[-1]: return None
    spread = _quantile(ordered, .75) - _quantile(ordered, .25)
    if spread <= 0:
        mean = math.fsum(ordered) / len(ordered)
        spread = math.sqrt(math.fsum((v - mean) ** 2 for v in ordered) / len(ordered))
    return (max(recent) - _quantile(ordered, .5)) / spread

class RobustDeviationScorer:
    """Keeps history between cycles, so a single run needs a connector that returns series.

    Pressure is log10(1 + deviation) / 2: a deviation of 99 spreads gives 1.0.
    """
    manifest = ConnectorManifest("robust-deviation", __version__, capabilities=frozenset({"scoring"}), metadata={"history": "true"})

    def __init__(self, settings: dict | None = None):
        settings = dict(settings or {})
        self.recent = timedelta(seconds=settings.pop("recent_seconds", 300))
        self.baseline = timedelta(seconds=settings.pop("baseline_seconds", 1800))
        self.minimum = settings.pop("min_baseline_samples", 20)
        self.include, self.exclude = settings.pop("include", ["*"]), settings.pop("exclude", [])
        if settings: raise ValueError(f"unknown settings: {sorted(settings)}")
        if self.recent <= timedelta(0) or self.baseline <= timedelta(0): raise ValueError("windows must be positive")
        if isinstance(self.minimum, bool) or not isinstance(self.minimum, int) or self.minimum < 4: raise ValueError("min_baseline_samples must be an integer of at least 4")
        for patterns in (self.include, self.exclude):
            if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns): raise ValueError("include and exclude must be lists of patterns")
        self._history: dict[tuple[str, str], dict] = {}

    def _wanted(self, metric: str) -> bool:
        return any(fnmatchcase(metric, p) for p in self.include) and not any(fnmatchcase(metric, p) for p in self.exclude)

    def score(self, context, resources, telemetry):
        for t in telemetry:
            if not self._wanted(t.metric): continue
            if not math.isfinite(t.value): raise ValueError(f"non-finite sample for {t.resource_id}")
            series = self._history.setdefault((t.resource_id, t.metric), {})
            if series.setdefault(t.observed_at, float(t.value)) != float(t.value):
                raise ValueError(f"conflicting samples of {t.metric} for {t.resource_id}")
        known = {r.resource_id for r in resources}
        latest = max((max(s) for s in self._history.values()), default=None)
        found: dict[str, dict[str, float]] = {}
        for (resource, metric), series in list(self._history.items()):
            split, oldest = latest - self.recent, latest - self.recent - self.baseline
            for at in [a for a in series if a <= oldest]: del series[at]
            if not series or resource not in known:
                del self._history[resource, metric]; continue
            recent = [v for at, v in series.items() if at > split]; normal = [v for at, v in series.items() if at <= split]
            if not recent or len(normal) < self.minimum: continue
            value = deviation(normal, recent)
            if value is not None: found.setdefault(resource, {})[metric] = value
        pressures, excluded, evidence = {}, {}, {}
        for resource in sorted(known):
            if resource not in found: excluded[resource] = ["insufficient_history"]; continue
            top = sorted(found[resource].items(), key=lambda item: (-item[1], item[0]))[:3]
            pressures[resource] = math.log10(1 + max(top[0][1], 0.0)) / 2
            evidence[resource] = {f"deviation:{name}": round(value, 4) for name, value in top}
        return Scores(pressures, excluded, evidence)

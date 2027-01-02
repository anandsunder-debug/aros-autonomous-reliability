"""Snapshot scorer: each metric against a fixed full-scale value."""
from __future__ import annotations
from .. import __version__
from ..adaptation import DEFAULT_METRIC_SPECS, DEFAULT_PROFILE, score_thresholds
from ..connectors import ConnectorManifest
from ..profile import Profile, metrics_from_settings

class ThresholdScorer:
    """Settings: ``metrics`` (the full metric set; default: the connector's) and ``on_missing``."""
    manifest = ConnectorManifest("threshold", __version__, capabilities=frozenset({"scoring"}))

    def __init__(self, settings: dict | None = None):
        settings = dict(settings or {})
        metrics = settings.pop("metrics", None); self.on_missing = settings.pop("on_missing", "exclude")
        if settings: raise ValueError(f"unknown settings: {sorted(settings)}")
        if self.on_missing not in ("exclude", "reject"): raise ValueError("on_missing must be reject or exclude")
        self._configured = metrics is not None
        self.metrics = DEFAULT_PROFILE.metrics
        if self._configured: self.metrics = Profile(metrics_from_settings(metrics, DEFAULT_METRIC_SPECS), {}).metrics

    def use_profile(self, profile: Profile) -> None:
        """Adopt the connector's metrics unless the configuration named its own."""
        if not self._configured: self.metrics = profile.metrics

    def score(self, context, resources, telemetry):
        return score_thresholds(resources, telemetry, self.metrics, self.on_missing)

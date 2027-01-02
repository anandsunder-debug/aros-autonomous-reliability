"""Reject telemetry that is too old, or dated in the future, before normalization."""
from __future__ import annotations
from datetime import datetime, timedelta
from ..connectors import Telemetry

def split_by_freshness(telemetry: list[Telemetry], now: datetime, max_age_seconds: float,
                       max_future_seconds: float = 60.0) -> tuple[list[Telemetry], list[Telemetry]]:
    """Return (usable, rejected). The small future allowance covers clock skew."""
    if not max_age_seconds > 0 or max_future_seconds < 0:
        raise ValueError("max_age_seconds must be positive and max_future_seconds non-negative")
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    oldest, newest = now - timedelta(seconds=max_age_seconds), now + timedelta(seconds=max_future_seconds)
    usable = [t for t in telemetry if oldest <= t.observed_at <= newest]
    rejected = [t for t in telemetry if not oldest <= t.observed_at <= newest]
    return usable, rejected

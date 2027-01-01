"""Backward-compatible public exports for AROS generic normalization."""
from .adaptation import DEFAULT_METRICS, DEFAULT_RESOURCE_KINDS, REQUIRED_METRICS, normalize_for_structural_engine

__all__ = ["DEFAULT_METRICS", "DEFAULT_RESOURCE_KINDS", "REQUIRED_METRICS", "normalize_for_structural_engine"]
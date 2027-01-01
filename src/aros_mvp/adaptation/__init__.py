"""Vendor-neutral adaptation primitives for AROS."""
from .mappings import DEFAULT_METRICS, DEFAULT_RESOURCE_KINDS, REQUIRED_METRICS
from .normalization import normalize_for_structural_engine

__all__ = ["DEFAULT_METRICS", "DEFAULT_RESOURCE_KINDS", "REQUIRED_METRICS", "normalize_for_structural_engine"]
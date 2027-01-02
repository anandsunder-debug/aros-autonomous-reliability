"""Vendor-neutral adaptation primitives for AROS."""
from .mappings import DEFAULT_METRICS, DEFAULT_RESOURCE_KINDS, REQUIRED_METRICS
from .normalization import NormalizationResult, compute_pressure, normalize_for_structural_engine, normalize_with_report

__all__ = ["DEFAULT_METRICS", "DEFAULT_RESOURCE_KINDS", "REQUIRED_METRICS", "NormalizationResult", "compute_pressure", "normalize_for_structural_engine", "normalize_with_report"]
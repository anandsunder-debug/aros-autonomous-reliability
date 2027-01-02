"""Vendor-neutral adaptation primitives for AROS."""
from .mappings import DEFAULT_METRIC_SPECS, DEFAULT_METRICS, DEFAULT_PROFILE, DEFAULT_RESOURCE_KINDS, REQUIRED_METRICS
from .freshness import split_by_freshness
from .normalization import NormalizationResult, assemble_graph, score_thresholds, compute_pressure, normalize_for_structural_engine, normalize_with_report

__all__ = ["DEFAULT_METRIC_SPECS", "DEFAULT_PROFILE", "assemble_graph", "score_thresholds", "DEFAULT_METRICS", "DEFAULT_RESOURCE_KINDS", "REQUIRED_METRICS", "NormalizationResult", "compute_pressure", "normalize_for_structural_engine", "normalize_with_report", "split_by_freshness"]
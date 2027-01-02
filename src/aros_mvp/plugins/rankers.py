"""Rankers: topology-aware (v0.9), explained-away and evidence-only."""
from __future__ import annotations
import math
from .. import __version__
from ..connectors import ConnectorManifest
from ..core import rank_explained_away, rank_root_causes

class TopologyRanker:
    """Local pressure plus downstream consistency. Settings override the v0.9 weights."""
    manifest = ConnectorManifest("topology", __version__, capabilities=frozenset({"ranking"}))

    def __init__(self, settings: dict | None = None):
        self.weights = {"propagation_weight": .08, "reach_weight": .015, "affected_threshold": .25}
        unknown = (settings or {}).keys() - self.weights.keys()
        if unknown: raise ValueError(f"unknown settings: {sorted(unknown)}")
        self.weights.update(settings or {})
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 for v in self.weights.values()):
            raise ValueError("ranker settings must be non-negative numbers")

    def rank(self, context, nodes, edges):
        return rank_root_causes(nodes, edges, top_k=max(1, len(nodes)), **self.weights)

class ExplainedAwayRanker:
    """Discounts a resource whose dependency is also affected. Independent of system size."""
    manifest = ConnectorManifest("explained-away", __version__, capabilities=frozenset({"ranking"}))

    def __init__(self, settings: dict | None = None):
        self.options = {"discount": .5, "affected_threshold": .25}
        unknown = (settings or {}).keys() - self.options.keys()
        if unknown: raise ValueError(f"unknown settings: {sorted(unknown)}")
        self.options.update(settings or {})
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 for v in self.options.values()) or self.options["discount"] > 1:
            raise ValueError("ranker settings must be non-negative numbers, and discount at most 1")

    def rank(self, context, nodes, edges):
        return rank_explained_away(nodes, edges, top_k=max(1, len(nodes)), **self.options)

class EvidenceRanker:
    """Ranks by local pressure alone: the baseline that topology has to beat."""
    manifest = ConnectorManifest("evidence-only", __version__, capabilities=frozenset({"ranking"}))

    def rank(self, context, nodes, edges):
        return [{"node_id": n.node_id, "score": n.pressure, "local_pressure": n.pressure}
                for n in sorted(nodes, key=lambda n: (-n.pressure, n.node_id))]

"""Contracts between the runtime and plugins.

Plugins (objects with a ConnectorManifest as ``.manifest``) implement
``execute(context, action)`` and ``verify(context, receipts)``. ``action`` carries
``idempotency_key`` and ``context.correlation_id`` is the cycle ID.

Objects without a manifest keep the older direct form: ``execute(action, key)`` and
``verify(cycle_id, receipts)``. The manifest decides; signatures are never guessed.
"""
from __future__ import annotations
from dataclasses import replace
import math
from typing import Any, Protocol
from .connectors import CAPABILITY_METHODS, ConnectorContext, ConnectorManifest

class DirectActionProvider(Protocol):
    def execute(self, action: dict, idempotency_key: str) -> Any: ...

class DirectVerifier(Protocol):
    def verify(self, cycle_id: str, receipts: list[dict[str, Any]]) -> dict[str, Any]: ...

def _is_plugin(component: object, capability: str, method: str) -> bool:
    if not callable(getattr(component, method, None)):
        raise TypeError(f"component has no {method}() method")
    manifest = getattr(component, "manifest", None)
    if not isinstance(manifest, ConnectorManifest):
        return False
    if capability not in manifest.capabilities:
        raise ValueError(f"plugin {manifest.name!r} does not declare the {capability!r} capability")
    return True

def _scoped(context: ConnectorContext | None, cycle_id: str) -> ConnectorContext:
    if context is None:
        raise ValueError("a ConnectorContext is required to use a plugin for actions or verification")
    return replace(context, correlation_id=cycle_id)

class _PluginActions:
    def __init__(self, plugin, context): self.plugin, self.context = plugin, context
    def execute(self, action, idempotency_key):
        return self.plugin.execute(self.context, {**action, "idempotency_key": idempotency_key})

class _PluginVerifier:
    def __init__(self, plugin, context): self.plugin, self.context = plugin, context
    def verify(self, cycle_id, receipts):
        return self.plugin.verify(self.context, receipts)

def bind_action_provider(provider, context: ConnectorContext | None, cycle_id: str):
    """Return an object with the direct form, adapting a plugin when given one."""
    if provider is None or not _is_plugin(provider, "actions", "execute"): return provider
    return _PluginActions(provider, _scoped(context, cycle_id))

def check_capability(plugin, capability: str) -> None:
    """Require a manifest that declares the capability and a matching method."""
    if not _is_plugin(plugin, capability, CAPABILITY_METHODS[capability]):
        raise TypeError(f"a {capability} plugin must expose a ConnectorManifest as .manifest")

def validate_ranking(ranked: Any, node_ids: set[str]) -> list[dict]:
    """Check plugin output: known, unique nodes with finite scores, highest first."""
    if not isinstance(ranked, list) or not all(isinstance(r, dict) and "node_id" in r and "score" in r for r in ranked):
        raise ValueError("ranker must return a list of dicts with node_id and score")
    ids = [r["node_id"] for r in ranked]
    if len(set(ids)) != len(ids) or not set(ids) <= node_ids: raise ValueError("ranking has duplicate or unknown nodes")
    scores = [r["score"] for r in ranked]
    if not all(isinstance(s, (int, float)) and not isinstance(s, bool) and math.isfinite(s) for s in scores):
        raise ValueError("ranking scores must be finite numbers")
    if any(a < b for a, b in zip(scores, scores[1:])): raise ValueError("ranking must be sorted by descending score")
    return ranked

def rank_with(ranker, context: ConnectorContext | None, cycle_id: str, nodes: list, edges: list) -> list[dict]:
    return validate_ranking(ranker.rank(_scoped(context, cycle_id), list(nodes), list(edges)), {n.node_id for n in nodes})

def bind_verifier(verifier, context: ConnectorContext | None, cycle_id: str):
    if verifier is None or not _is_plugin(verifier, "verification", "verify"): return verifier
    return _PluginVerifier(verifier, _scoped(context, cycle_id))

"""Explicitly enabled Python entry-point extensions for AROS connectors."""
from __future__ import annotations
from importlib.metadata import entry_points
from typing import Iterable
from .connectors import ConnectorManifest, ConnectorRegistry

ENTRY_POINT_GROUP = "aros.connectors"
_CAPABILITY_METHODS = {
    "discovery": "discover", "telemetry": "collect", "topology": "dependencies",
    "actions": "execute", "verification": "verify",
}

class ExtensionLoadError(RuntimeError):
    """An enabled connector extension could not be safely loaded."""

def load_connector_extensions(registry: ConnectorRegistry, *, allowed: Iterable[str], discovered=None) -> list[ConnectorManifest]:
    """Load only allowlisted installed entry points.

    Each entry point resolves to a zero-argument factory returning an object with
    a ConnectorManifest in .manifest. Loading executes trusted Python code; this
    allowlist is an enablement control, not a security sandbox.
    """
    allowlist = frozenset(allowed)
    if any(not isinstance(name, str) or not name.strip() for name in allowlist):
        raise ValueError("extension allowlist names must be non-empty strings")
    if discovered is None:
        discovered = entry_points(group=ENTRY_POINT_GROUP)
    elif hasattr(discovered, "select"):
        discovered = discovered.select(group=ENTRY_POINT_GROUP)
    loaded = []
    for point in sorted(discovered, key=lambda item: item.name):
        if point.name not in allowlist:
            continue
        try:
            factory = point.load()
            if not callable(factory):
                raise ExtensionLoadError("entry point must resolve to a zero-argument factory")
            connector = factory()
            manifest = getattr(connector, "manifest", None)
            if not isinstance(manifest, ConnectorManifest):
                raise ExtensionLoadError("factory result must expose ConnectorManifest as .manifest")
            if manifest.name != point.name:
                raise ExtensionLoadError(f"entry-point name {point.name!r} does not match manifest {manifest.name!r}")
            for capability in manifest.capabilities:
                method = _CAPABILITY_METHODS[capability]
                if not callable(getattr(connector, method, None)):
                    raise ExtensionLoadError(f"connector {manifest.name!r} declares {capability!r} but lacks {method}()")
            registry.register(manifest, connector)
            loaded.append(manifest)
        except Exception as exc:
            if isinstance(exc, ExtensionLoadError):
                raise
            raise ExtensionLoadError(f"failed to load enabled connector {point.name!r}: {exc}") from exc
    missing = allowlist - {manifest.name for manifest in loaded}
    if missing:
        raise ExtensionLoadError(f"allowlisted connector extensions not installed: {sorted(missing)}")
    return loaded

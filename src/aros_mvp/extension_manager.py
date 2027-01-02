"""Explicitly enabled Python entry-point plugins."""
from __future__ import annotations
from importlib.metadata import entry_points
from typing import Any, Iterable, Mapping
from .connectors import CAPABILITY_METHODS, ConnectorManifest, ConnectorRegistry

ENTRY_POINT_GROUP = "aros.connectors"           # original group, still supported
PLUGIN_GROUPS = ("aros.plugins", ENTRY_POINT_GROUP)

class ExtensionLoadError(RuntimeError):
    """An enabled plugin could not be safely loaded."""

def _instantiate(point, settings: Mapping[str, Any] | None):
    """Load trusted code, build the plugin and check it against its own manifest."""
    try:
        factory = point.load()
        if not callable(factory):
            raise ExtensionLoadError("entry point must resolve to a zero-argument factory")
        plugin = factory() if settings is None else factory(dict(settings))
        manifest = getattr(plugin, "manifest", None)
        if not isinstance(manifest, ConnectorManifest):
            raise ExtensionLoadError("factory result must expose ConnectorManifest as .manifest")
        if manifest.name != point.name:
            raise ExtensionLoadError(f"entry-point name {point.name!r} does not match manifest {manifest.name!r}")
        for capability in manifest.capabilities:
            method = CAPABILITY_METHODS[capability]
            if not callable(getattr(plugin, method, None)):
                raise ExtensionLoadError(f"connector {manifest.name!r} declares {capability!r} but lacks {method}()")
        return plugin
    except ExtensionLoadError:
        raise
    except Exception as exc:
        raise ExtensionLoadError(f"failed to load enabled connector {point.name!r}: {exc}") from exc

def available_plugins() -> list[dict[str, str]]:
    """Installed plugin names and where they come from. Runs no plugin code."""
    return sorted(({"name": p.name, "package": p.dist.name if p.dist else "unknown", "group": group}
                   for group in PLUGIN_GROUPS for p in entry_points(group=group)), key=lambda x: (x["name"], x["package"]))

def load_plugin(name: str, settings: Mapping[str, Any] | None = None, *, requires: Iterable[str] = (), discovered=None):
    """Load one named plugin. Naming it is what enables it; nothing else is imported.

    The factory is called with ``settings`` when they are given, otherwise with no
    arguments. Two installed plugins with the same name are refused, not guessed at.
    """
    points = [p for group in PLUGIN_GROUPS for p in entry_points(group=group)] if discovered is None else list(discovered)
    matches = [p for p in points if p.name == name]
    if not matches: raise ExtensionLoadError(f"plugin not installed: {name!r}")
    if len(matches) > 1: raise ExtensionLoadError(f"plugin name {name!r} is provided more than once")
    plugin = _instantiate(matches[0], settings)
    missing = sorted(set(requires) - plugin.manifest.capabilities)
    if missing: raise ExtensionLoadError(f"plugin {name!r} lacks required capabilities: {missing}")
    return plugin

def load_connector_extensions(registry: ConnectorRegistry, *, allowed: Iterable[str], discovered=None,
                              settings: Mapping[str, Mapping[str, Any]] | None = None) -> list[ConnectorManifest]:
    """Load only allowlisted installed entry points into a registry.

    Each entry point resolves to a factory returning an object with a ConnectorManifest
    in .manifest. ``settings`` maps plugin names to their settings. Loading executes
    trusted Python code; this allowlist is an enablement control, not a security sandbox.
    """
    allowlist = frozenset(allowed)
    if any(not isinstance(name, str) or not name.strip() for name in allowlist):
        raise ValueError("extension allowlist names must be non-empty strings")
    settings = settings or {}
    if settings.keys() - allowlist:
        raise ValueError(f"settings given for plugins that are not allowed: {sorted(settings.keys() - allowlist)}")
    if discovered is None:
        discovered = entry_points(group=ENTRY_POINT_GROUP)
    elif hasattr(discovered, "select"):
        discovered = discovered.select(group=ENTRY_POINT_GROUP)
    loaded = []
    for point in sorted(discovered, key=lambda item: item.name):
        if point.name not in allowlist:
            continue
        connector = _instantiate(point, settings.get(point.name))
        try: registry.register(connector.manifest, connector)
        except ValueError as exc:
            raise ExtensionLoadError(f"failed to load enabled connector {point.name!r}: {exc}") from exc
        loaded.append(connector.manifest)
    missing = allowlist - {manifest.name for manifest in loaded}
    if missing:
        raise ExtensionLoadError(f"allowlisted connector extensions not installed: {sorted(missing)}")
    return loaded

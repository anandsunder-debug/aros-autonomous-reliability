"""AROS v0.13 vendor-neutral enterprise connector contracts and registry."""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol, runtime_checkable

CONNECTOR_API_VERSION = "1.0"

# Every plugin type and the method it must provide.
CAPABILITY_METHODS = {
    "discovery": "discover", "telemetry": "collect", "topology": "dependencies",
    "actions": "execute", "verification": "verify",
    "scoring": "score", "ranking": "rank", "gating": "update",
}

@dataclass(frozen=True)
class ConnectorManifest:
    name: str
    version: str
    api_version: str = CONNECTOR_API_VERSION
    capabilities: frozenset[str] = frozenset()
    supported_platforms: frozenset[str] = frozenset()
    metadata: dict[str, str] = field(default_factory=dict)
    def __post_init__(self):
        if not self.name.strip() or not self.version.strip():
            raise ValueError("connector name and version are required")
        if self.api_version != CONNECTOR_API_VERSION:
            raise ValueError(f"unsupported connector API version: {self.api_version}")
        unknown = self.capabilities - CAPABILITY_METHODS.keys()
        if unknown:
            raise ValueError(f"unknown connector capabilities: {sorted(unknown)}")

@dataclass(frozen=True)
class Resource:
    resource_id: str
    resource_type: str
    name: str
    platform: str
    tenant_id: str
    environment: str
    attributes: dict[str, Any] = field(default_factory=dict)
    def __post_init__(self):
        if not all((self.resource_id, self.resource_type, self.name, self.platform, self.tenant_id, self.environment)):
            raise ValueError("resource identity, platform, tenant and environment are required")

@dataclass(frozen=True)
class Telemetry:
    resource_id: str
    metric: str
    value: float
    unit: str
    observed_at: datetime
    source: str
    tenant_id: str
    dimensions: dict[str, str] = field(default_factory=dict)
    def __post_init__(self):
        if not self.resource_id or not self.metric or not self.source or not self.tenant_id:
            raise ValueError("telemetry resource, metric, source and tenant are required")
        if self.observed_at.tzinfo is None:
            raise ValueError("observed_at must be timezone-aware")

@dataclass(frozen=True)
class Dependency:
    source_id: str
    target_id: str
    relation: str
    tenant_id: str
    attributes: dict[str, Any] = field(default_factory=dict)
    def __post_init__(self):
        if not all((self.source_id, self.target_id, self.relation, self.tenant_id)):
            raise ValueError("dependency endpoints, relation and tenant are required")
        if self.source_id == self.target_id:
            raise ValueError("self-dependencies are not permitted")

@dataclass(frozen=True)
class ConnectorContext:
    tenant_id: str
    environment: str
    config: dict[str, Any] = field(default_factory=dict)
    correlation_id: str = ""

@runtime_checkable
class DiscoveryProvider(Protocol):
    def discover(self, context: ConnectorContext) -> list[Resource]: ...

@runtime_checkable
class TelemetryProvider(Protocol):
    def collect(self, context: ConnectorContext, resources: list[Resource]) -> list[Telemetry]: ...

@runtime_checkable
class TopologyProvider(Protocol):
    def dependencies(self, context: ConnectorContext, resources: list[Resource]) -> list[Dependency]: ...

@runtime_checkable
class ActionProvider(Protocol):
    def execute(self, context: ConnectorContext, action: dict[str, Any]) -> dict[str, Any]: ...

@runtime_checkable
class VerificationProvider(Protocol):
    def verify(self, context: ConnectorContext, receipts: list[dict[str, Any]]) -> dict[str, Any]: ...

class ConnectorRegistry:
    """Explicit in-process registry; does not dynamically execute arbitrary plugins."""
    def __init__(self):
        self._connectors: dict[str, tuple[ConnectorManifest, object]] = {}
    def register(self, manifest: ConnectorManifest, connector: object) -> None:
        if manifest.name in self._connectors:
            raise ValueError(f"connector already registered: {manifest.name}")
        self._connectors[manifest.name] = (manifest, connector)
    def get(self, name: str) -> object:
        try:
            return self._connectors[name][1]
        except KeyError as exc:
            raise KeyError(f"connector not registered: {name}") from exc
    def manifest(self, name: str) -> ConnectorManifest:
        return self._connectors[name][0]
    def list_manifests(self) -> list[ConnectorManifest]:
        return [self._connectors[name][0] for name in sorted(self._connectors)]
    def find(self, capability: str) -> list[ConnectorManifest]:
        return [m for m, _ in self._connectors.values() if capability in m.capabilities]

def validate_connector_output(context: ConnectorContext, resources: list[Resource],
                              telemetry: list[Telemetry], dependencies: list[Dependency]) -> None:
    """Reject cross-tenant data and broken resource references before core ingestion."""
    resource_ids = set()
    for resource in resources:
        if resource.tenant_id != context.tenant_id or resource.environment != context.environment:
            raise ValueError("resource crossed tenant or environment boundary")
        if resource.resource_id in resource_ids:
            raise ValueError(f"duplicate resource id: {resource.resource_id}")
        resource_ids.add(resource.resource_id)
    for sample in telemetry:
        if sample.tenant_id != context.tenant_id or sample.resource_id not in resource_ids:
            raise ValueError("telemetry tenant mismatch or unknown resource")
    for edge in dependencies:
        if edge.tenant_id != context.tenant_id or edge.source_id not in resource_ids or edge.target_id not in resource_ids:
            raise ValueError("dependency tenant mismatch or unknown endpoint")

def utc_now() -> datetime:
    return datetime.now(timezone.utc)

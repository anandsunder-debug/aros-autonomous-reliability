import pytest
from datetime import datetime, timezone
from aros_mvp.connectors import ConnectorContext, ConnectorManifest, ConnectorRegistry, Dependency, Resource, Telemetry, validate_connector_output

def context():
    return ConnectorContext("tenant-a", "prod")

def resources():
    return [Resource("api-1", "service", "api", "kubernetes", "tenant-a", "prod"),
            Resource("db-1", "database", "db", "postgres", "tenant-a", "prod")]

def test_registry_registers_and_discovers_capabilities():
    registry = ConnectorRegistry()
    manifest = ConnectorManifest("example", "1.2.0", capabilities=frozenset({"discovery", "telemetry"}))
    connector = object()
    registry.register(manifest, connector)
    assert registry.get("example") is connector
    assert registry.find("telemetry") == [manifest]
    assert registry.list_manifests() == [manifest]

def test_registry_rejects_duplicate_and_unknown_capability():
    registry = ConnectorRegistry()
    manifest = ConnectorManifest("example", "1.0")
    registry.register(manifest, object())
    with pytest.raises(ValueError):
        registry.register(manifest, object())
    with pytest.raises(ValueError):
        ConnectorManifest("bad", "1.0", capabilities=frozenset({"magic"}))

def test_normalized_outputs_pass_validation():
    rs = resources()
    ts = [Telemetry("api-1", "http.server.duration", 42, "ms", datetime.now(timezone.utc), "otel", "tenant-a")]
    ds = [Dependency("api-1", "db-1", "calls", "tenant-a")]
    validate_connector_output(context(), rs, ts, ds)

def test_cross_tenant_resource_is_rejected():
    rs = [Resource("api-1", "service", "api", "kubernetes", "tenant-b", "prod")]
    with pytest.raises(ValueError, match="tenant"):
        validate_connector_output(context(), rs, [], [])

def test_unknown_telemetry_resource_and_dependency_are_rejected():
    rs = resources()
    bad = Telemetry("missing", "cpu", 50, "%", datetime.now(timezone.utc), "prometheus", "tenant-a")
    with pytest.raises(ValueError, match="unknown resource"):
        validate_connector_output(context(), rs, [bad], [])
    with pytest.raises(ValueError, match="unknown endpoint"):
        validate_connector_output(context(), rs, [], [Dependency("api-1", "missing", "calls", "tenant-a")])

def test_naive_timestamp_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        Telemetry("api-1", "cpu", 50, "%", datetime.now(), "prometheus", "tenant-a")

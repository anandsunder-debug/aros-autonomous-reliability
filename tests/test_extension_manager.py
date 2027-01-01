from dataclasses import dataclass
import pytest
from aros_mvp.connectors import ConnectorManifest, ConnectorRegistry
from aros_mvp.extension_manager import ENTRY_POINT_GROUP, ExtensionLoadError, load_connector_extensions

@dataclass
class FakeEntryPoint:
    name: str
    target: object
    group: str = ENTRY_POINT_GROUP
    def load(self):
        return self.target

class DiscoveryPlugin:
    manifest = ConnectorManifest(name="sample-discovery", version="1.0", capabilities=frozenset({"discovery"}))
    def discover(self, context):
        return []

def test_loads_only_allowlisted_entry_points():
    registry = ConnectorRegistry()
    points = [FakeEntryPoint("not-enabled", lambda: object()), FakeEntryPoint("sample-discovery", DiscoveryPlugin)]
    loaded = load_connector_extensions(registry, allowed={"sample-discovery"}, discovered=points)
    assert [item.name for item in loaded] == ["sample-discovery"]
    assert isinstance(registry.get("sample-discovery"), DiscoveryPlugin)

def test_missing_allowlisted_extension_fails_closed():
    with pytest.raises(ExtensionLoadError, match="not installed"):
        load_connector_extensions(ConnectorRegistry(), allowed={"missing"}, discovered=[])

def test_capability_must_be_implemented():
    class Broken:
        manifest = ConnectorManifest(name="broken", version="1.0", capabilities=frozenset({"telemetry"}))
    with pytest.raises(ExtensionLoadError, match="collect"):
        load_connector_extensions(ConnectorRegistry(), allowed={"broken"}, discovered=[FakeEntryPoint("broken", Broken)])

def test_manifest_must_match_entry_point_name():
    class WrongName(DiscoveryPlugin):
        manifest = ConnectorManifest(name="different-name", version="1.0", capabilities=frozenset({"discovery"}))
    with pytest.raises(ExtensionLoadError, match="does not match"):
        load_connector_extensions(ConnectorRegistry(), allowed={"sample-discovery"}, discovered=[FakeEntryPoint("sample-discovery", WrongName)])

def test_unallowlisted_plugin_is_never_loaded():
    class Explosive(FakeEntryPoint):
        def load(self):
            raise AssertionError("unallowlisted plugin must not load")
    load_connector_extensions(ConnectorRegistry(), allowed=set(), discovered=[Explosive("untrusted", None)])

def test_duplicate_registration_fails_closed():
    registry = ConnectorRegistry()
    registry.register(DiscoveryPlugin.manifest, DiscoveryPlugin())
    with pytest.raises(ExtensionLoadError, match="already registered"):
        load_connector_extensions(registry, allowed={"sample-discovery"}, discovered=[FakeEntryPoint("sample-discovery", DiscoveryPlugin)])

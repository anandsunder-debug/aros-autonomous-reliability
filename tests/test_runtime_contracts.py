"""Regression tests for plugin contracts, evidence integrity and failure handling."""
import ast, multiprocessing, sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest
import aros_mvp
from aros_mvp import core, v09
from aros_mvp.adaptation import normalize_for_structural_engine
from aros_mvp.connector_cycle import run_connector_cycle
from aros_mvp.connectors import ConnectorContext, ConnectorManifest, Dependency, Resource, Telemetry
from aros_mvp.core import ActionReceipt, NodeSignal, execute_plan, rank_root_causes
from aros_mvp.runtime import AROSRuntime, RuntimePolicy, RuntimeStore

NOW = datetime(2027, 1, 2, tzinfo=timezone.utc)
CONTEXT = ConnectorContext("t", "e")
NODES = [NodeSignal("db", "database", .95, 450, .05, 60), NodeSignal("api", "api", .2, 60, .01, 5)]
EDGES = [("db", "api")]
POLICY = RuntimePolicy("simulation", frozenset({"shed_database_load"}))

class Plugin:
    """One object that supports every capability, as an external package would."""
    def __init__(self, age=0, receipt=None, capabilities=("discovery", "telemetry", "topology", "actions", "verification")):
        self.manifest = ConnectorManifest("demo", "1", capabilities=frozenset(capabilities))
        self.age, self.receipt, self.calls, self.verified = age, {"status": "executed"} if receipt is None else receipt, [], []
    def discover(self, context):
        return [Resource("api", "service", "api", "x", "t", "e"), Resource("db", "database", "db", "x", "t", "e")]
    def collect(self, context, resources):
        values = {"api": (400, .02, 5, .2), "db": (450, .05, 60, .5)}
        return [Telemetry(r, m, v, "u", NOW - timedelta(seconds=self.age), "x", "t") for r, row in values.items()
                for m, v in zip(("latency_ms", "error_rate", "queue_depth", "cpu_utilization"), row)]
    def dependencies(self, context, resources): return [Dependency("api", "db", "calls", "t")]
    def execute(self, context, action): self.calls.append((context, action)); return self.receipt
    def verify(self, context, receipts): self.verified.append((context, receipts)); return {"status": "VERIFIED"}

@pytest.fixture
def store(tmp_path): return RuntimeStore(tmp_path / "x.db")

def types(store, cycle): return [e["event_type"] for e in store.events(cycle)]

def test_one_plugin_serves_actions_and_verification(store):
    plugin = Plugin()
    result = AROSRuntime(store, POLICY, plugin).run_cycle(NODES, EDGES, plugin, "c", context=CONTEXT)
    context, action = plugin.calls[0]
    assert context.correlation_id == "c" and context.tenant_id == "t" and action["idempotency_key"].startswith("aros:c:db:")
    assert result["dispatch"]["status"] == "DISPATCHED" and result["dispatch"]["receipts"][0]["target"] == "db"
    assert plugin.verified[0][0].correlation_id == "c" and result["verification"]["status"] == "VERIFIED"

@pytest.mark.parametrize("plugin,context,error", [
    (Plugin(), None, "ConnectorContext is required"),
    (Plugin(capabilities=("telemetry",)), CONTEXT, "does not declare")])
def test_incompatible_plugin_rejected_before_any_action(store, plugin, context, error):
    with pytest.raises(ValueError, match=error):
        AROSRuntime(store, POLICY).run_cycle(NODES, EDGES, plugin, "c", context=context)
    assert plugin.calls == [] and types(store, "c") == ["cycle_failed"]

@pytest.mark.parametrize("receipt", [None, "ok", {}, {"status": ""}, {"status": "executed", "target": "other"}])
def test_unusable_receipt_is_recorded_as_unknown_outcome(store, receipt):
    plugin = Plugin(); plugin.receipt = receipt
    result = AROSRuntime(store, POLICY).run_cycle(NODES, EDGES, plugin, "c", context=CONTEXT)
    assert len(plugin.calls) == 1 and result["dispatch"]["status"] == "FAILED"
    assert result["dispatch"]["failure"]["error"] == "invalid_receipt" and result["dispatch"]["failure"]["outcome"] == "unknown"
    assert "dispatch_recorded" in types(store, "c")

def test_direct_provider_form_still_works():
    class Direct:
        def execute(self, action, idempotency_key): return ActionReceipt("r", action["target"], action["action"], "executed", 1, .4)
    assert execute_plan({"actions": [{"target": "db", "action": "x"}]}, Direct())["receipts"][0]["pressure_after"] == .4

def test_idempotency_key_differs_by_cycle_and_repeats_within_one(store):
    plugin = Plugin(); runtime = AROSRuntime(store, POLICY)
    for cycle in ("a", "b", "a"): runtime.run_cycle(NODES, EDGES, plugin, cycle, context=CONTEXT)
    a, b, again = (action["idempotency_key"] for _, action in plugin.calls)
    assert a != b and a == again

def test_unavailable_verifier_keeps_dispatch_evidence(store):
    class Down:
        def verify(self, cycle_id, receipts): raise TimeoutError("token=secret")
    result = AROSRuntime(store, POLICY, Down()).run_cycle(NODES, EDGES, Plugin(), "c", context=CONTEXT)
    assert result["verification"] == {"status": "ERROR", "reason": "independent_verifier_failed", "error": "TimeoutError"}
    assert store.get_cycle("c")["result"]["dispatch"]["status"] == "DISPATCHED"
    assert "secret" not in str(store.events("c"))

def test_crash_while_acting_leaves_evidence(store):
    class Dies:
        def execute(self, action, key): raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt): AROSRuntime(store, POLICY).run_cycle(NODES, EDGES, Dies(), "c")
    assert types(store, "c")[-1] == "dispatch_started"

@pytest.mark.parametrize("method,stage", [("discover", "discover"), ("collect", "collect"), ("dependencies", "topology")])
def test_connector_failure_is_recorded_then_raised(store, method, stage):
    plugin = Plugin()
    def fail(*args): raise TimeoutError("token=secret")
    setattr(plugin, method, fail)
    with pytest.raises(TimeoutError): run_connector_cycle(AROSRuntime(store), plugin, CONTEXT, now=NOW, cycle_id="c")
    assert store.events("c")[0]["payload"] == {"stage": stage, "error": "TimeoutError"}

@pytest.mark.parametrize("age,ok", [(0, True), (299, True), (301, False), (-30, True), (-120, False)])
def test_stale_and_future_telemetry_rejected(store, age, ok):
    def run(): return run_connector_cycle(AROSRuntime(store), Plugin(age), CONTEXT, now=NOW, cycle_id="c")
    if ok: assert run()["ranking"][0]["node_id"] == "db"
    else:
        with pytest.raises(ValueError, match="stale"): run()
        assert store.events("c")[0]["payload"]["stage"] == "freshness"

def test_partly_stale_resource_is_reported(store):
    class Mixed(Plugin):
        def collect(self, context, resources):
            fresh = super().collect(context, resources); self.age = 9999
            return [t for t in fresh if t.resource_id == "db"] + [t for t in super().collect(context, resources) if t.resource_id == "api"]
    coverage = run_connector_cycle(AROSRuntime(store), Mixed(), CONTEXT, now=NOW)["normalization"]
    assert set(coverage["excluded"]) == {"api"} and coverage["rejected_samples"] == 4

@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_non_finite_values_rejected(bad):
    with pytest.raises(ValueError, match="non-finite"): rank_root_causes([NodeSignal("a", "api", bad, 0, 0, 0)], [])
    metrics = dict(latency_ms=50, error_rate=.1, queue_depth=1, cpu_utilization=.1)
    for name in metrics:
        telemetry = [Telemetry("a", m, bad if m == name else v, "u", NOW, "x", "t") for m, v in metrics.items()]
        with pytest.raises(ValueError, match="invalid metric range"):
            normalize_for_structural_engine([Resource("a", "service", "a", "x", "t", "e")], telemetry, [])

def _write(path, worker):
    store = RuntimeStore(path)
    for i in range(25): store.append(str(worker), "e", {"i": i})

def test_parallel_processes_keep_one_valid_chain(tmp_path):
    path = str(tmp_path / "p.db"); spawn = multiprocessing.get_context("spawn")
    workers = [spawn.Process(target=_write, args=(path, i)) for i in range(4)]
    for w in workers: w.start()
    for w in workers: w.join(60)
    store = RuntimeStore(path)
    assert [w.exitcode for w in workers] == [0] * 4 and store.verify_chain() and store.head()["event_count"] == 100

def sql(store, statement):
    with sqlite3.connect(store.path) as db: db.execute(statement)

@pytest.mark.parametrize("statement", ["DELETE FROM events WHERE seq>3", "DELETE FROM events WHERE seq=2", "DELETE FROM events",
                                       "DELETE FROM chain_head", "UPDATE events SET payload='broken' WHERE seq=1"])
def test_tampering_detected_even_after_reopening(store, statement):
    for i in range(5): store.append("c", "e", {"i": i})
    assert store.verify_chain(); sql(store, statement)
    assert not store.verify_chain() and not RuntimeStore(store.path).verify_chain()

def test_external_anchor_detects_rewritten_history(store, tmp_path):
    for i in range(3): store.append("c", "e", {"i": i})
    anchor = store.head(); store.append("c", "e", {"i": 3}); assert store.verify_chain(anchor)
    other = RuntimeStore(tmp_path / "other.db")
    for i in range(4): other.append("c", "e", {"i": i + 9})
    assert other.verify_chain() and not other.verify_chain(anchor)

def test_v09_names_are_the_core_objects():
    for name in ("NodeSignal", "ActionReceipt", "rank_root_causes", "build_action_plan", "execute_plan"):
        assert getattr(v09, name) is getattr(core, name)

def test_live_modules_do_not_import_experiments():
    root = Path(aros_mvp.__file__).parent
    experiments = {"v04", "v05", "v07", "v09", "v10", "v11", "benchmark", "adversarial", "simulation", "mig_simulation", "temporal_benchmark"}
    names = ("runtime", "evidence", "contracts", "connectors", "connector_cycle", "extension_manager", "prometheus_kubernetes",
             "temporal_gate", "profile", "scoring", "pipeline", "main", "testkit")
    live = [*(p for d in ("core", "adaptation", "plugins") for p in root.glob(f"{d}/*.py")), *(root / f"{n}.py" for n in names)]
    for path in live:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom): assert not experiments & set((node.module or "").split(".")), path

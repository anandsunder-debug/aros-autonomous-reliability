"""Plugins with settings, declared profiles, config-driven pipelines and the testkit."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import pytest
from aros_mvp import extension_manager as em, main as cli, pipeline as pl
from aros_mvp.adaptation import DEFAULT_PROFILE, normalize_with_report, split_by_freshness
from aros_mvp.connectors import ConnectorContext, ConnectorManifest, ConnectorRegistry, Dependency, Resource, Telemetry
from aros_mvp.core import NodeSignal, build_action_plan
from aros_mvp.plugins.rankers import EvidenceRanker, ExplainedAwayRanker, TopologyRanker
from aros_mvp.plugins.robust_deviation import RobustDeviationScorer, deviation
from aros_mvp.plugins.threshold import ThresholdScorer
from aros_mvp.profile import MetricSpec, Profile, metrics_from_settings
from aros_mvp.prometheus_kubernetes import PrometheusKubernetesConnector
from aros_mvp.runtime import AROSRuntime, RuntimeStore
from aros_mvp.scoring import Scores
from aros_mvp.testkit import check_plugin, sample_resources, sample_series

CONTEXT = ConnectorContext("t", "e")
NOW = datetime(2027, 1, 2, tzinfo=timezone.utc)

class Broker:
    """A connector with its own vocabulary: no latency, errors, queue depth or CPU."""
    manifest = ConnectorManifest("broker", "1.2", capabilities=frozenset({"discovery", "telemetry", "topology", "verification"}))
    profile = Profile({"lag": MetricSpec(1000), "disk": MetricSpec(1, role="corroborating", required=False, maximum=1)},
                      {"topic": "stream", "consumer": "reader"}, {"stream": "add_partition"})
    def __init__(self, settings=None): self.lag = (settings or {}).get("lag", 900); self.verified = 0
    def discover(self, c): return [Resource("orders", "topic", "orders", "mq", "t", "e"), Resource("billing", "consumer", "billing", "mq", "t", "e")]
    def collect(self, c, r): return [Telemetry("orders", "lag", self.lag, "n", NOW, "mq", "t"), Telemetry("billing", "lag", 300, "n", NOW, "mq", "t")]
    def dependencies(self, c, r): return [Dependency("billing", "orders", "reads", "t")]
    def verify(self, c, receipts): self.verified += 1; return {"status": "NO_ACTION"}

class Point:
    dist = None
    def __init__(self, name, target): self.name, self.target = name, target
    def load(self): return self.target

@pytest.fixture
def installed(monkeypatch):
    real = em.entry_points
    def add(name, target):
        monkeypatch.setattr(em, "entry_points", lambda group: [*real(group=group), *([Point(name, target)] if group == "aros.plugins" else [])])
    return add

def config(**extra):
    return {"version": 1, "store": "x.db", "context": {"tenant_id": "t", "environment": "e"}, "plugins": {"connector": {"name": "broker"}}, **extra}

# --- declared metrics, kinds and actions

def test_connector_vocabulary_needs_no_core_change(installed, tmp_path):
    installed("broker", Broker)
    result = pl.build_pipeline(config(), tmp_path).run_once(now=NOW)
    assert result["ranking"][0]["node_id"] == "orders"
    assert result["decision"]["proposed_actions"][0]["action"] == "add_partition"
    assert result["decision"]["status"] == "ABSTAIN" and result["dispatch"]["status"] == "NOT_DISPATCHED"

def test_config_overrides_kinds_and_actions(installed, tmp_path):
    installed("broker", Broker)
    p = pl.build_pipeline(config(kinds={"topic": "log"}, actions={"log": "expand"}), tmp_path)
    assert p.run_once(now=NOW)["decision"]["proposed_actions"][0]["action"] == "expand"

def test_queue_depth_is_optional_when_declared():
    metrics = metrics_from_settings({"latency_ms": {}, "error_rate": {}, "queue_depth": {"required": False}}, DEFAULT_PROFILE.metrics)
    samples = [Telemetry("a", m, v, "u", NOW, "x", "t") for m, v in (("latency_ms", 400), ("error_rate", .01))]
    resources = [Resource("a", "service", "a", "x", "t", "e")]
    node = normalize_with_report(resources, samples, [], profile=Profile(metrics, DEFAULT_PROFILE.kinds)).nodes[0]
    assert node.pressure == .8 and node.queue_depth is None
    with pytest.raises(ValueError, match="queue_depth"): normalize_with_report(resources, samples, [])

def test_corroborating_metric_alone_is_not_enough():
    result = ThresholdScorer({"metrics": {"latency_ms": {"required": False}, "cpu": {"full_scale": 1, "role": "corroborating"}}}).score(
        CONTEXT, [Resource("a", "service", "a", "x", "t", "e")], [Telemetry("a", "cpu", .9, "u", NOW, "x", "t")])
    assert result.excluded == {"a": ["any symptom metric"]}

@pytest.mark.parametrize("bad", [{}, {"x": {}}, {"x": {"full_scale": 0}}, {"x": {"full_scale": True}}, {"x": {"full_scale": 1, "typo": 1}},
                                 {"x": {"full_scale": 1, "role": "corroborating"}}, {"a": {"full_scale": 1, "source": "s"}, "b": {"full_scale": 1, "source": "s"}}])
def test_invalid_metric_settings_rejected(bad):
    with pytest.raises(ValueError): ThresholdScorer({"metrics": bad})

# --- loading

def test_settings_reach_the_plugin_and_names_enable_it():
    never = Point("other", None); never.load = lambda: pytest.fail("loaded a plugin that was not named")
    assert em.load_plugin("broker", {"lag": 5}, discovered=[never, Point("broker", Broker)]).lag == 5
    registry = ConnectorRegistry()
    em.load_connector_extensions(registry, allowed={"broker"}, discovered=[Point("broker", Broker)], settings={"broker": {"lag": 7}})
    assert registry.get("broker").lag == 7
    with pytest.raises(ValueError, match="not allowed"): em.load_connector_extensions(registry, allowed=set(), discovered=[], settings={"x": {}})

def test_loader_fails_closed():
    point = Point("broker", Broker)
    for points, requires, error in (([], (), "not installed"), ([point, point], (), "more than once"), ([point], ("ranking",), "lacks required")):
        with pytest.raises(em.ExtensionLoadError, match=error): em.load_plugin("broker", requires=requires, discovered=points)

def test_builtin_plugins_use_entry_points():
    names = {p["name"] for p in em.available_plugins()}
    assert {"threshold", "robust-deviation", "topology", "explained-away", "evidence-only", "temporal", "prometheus-kubernetes"} <= names
    connector = em.load_plugin("prometheus-kubernetes", {"kubernetes_url": "https://k", "prometheus_url": "https://p"}, requires=("topology",))
    assert isinstance(connector, PrometheusKubernetesConnector)

# --- scorers, rankers and gate

def test_bursty_idle_metric_does_not_dominate():
    idle = [0.0] * 85 + [40000.0] * 15
    assert deviation(idle, [46000.0]) < 4 and deviation([1.0] * 50, [9.0]) is None
    assert deviation([1, 2, 3, 4, 5], [13]) == 5

def test_history_builds_across_cycles_and_matches_one_batch():
    series = sample_series(CONTEXT); resources = sample_resources(CONTEXT)
    batch = RobustDeviationScorer().score(CONTEXT, resources, series)
    scorer = RobustDeviationScorer(); first = scorer.score(CONTEXT, resources, series[:8])
    assert set(first.excluded) == {"api", "db"}
    for i in range(8, len(series), 8): last = scorer.score(CONTEXT, resources, series[i:i + 8])
    assert last == batch and batch.pressures["db"] > batch.pressures["api"]

def test_history_scorer_rejects_bad_samples_and_forgets_old_data():
    resources = sample_resources(CONTEXT); scorer = RobustDeviationScorer()
    def one(v, at=NOW): return [Telemetry("api", "m", v, "u", at, "x", "t")]
    with pytest.raises(ValueError, match="conflicting"): scorer.score(CONTEXT, resources, one(1) + one(2))
    with pytest.raises(ValueError, match="non-finite"): scorer.score(CONTEXT, resources, one(float("nan"), NOW + timedelta(1)))
    scorer.score(CONTEXT, resources, one(1, NOW + timedelta(days=9)))
    assert sum(len(s) for s in scorer._history.values()) == 1
    scorer.score(CONTEXT, [], []); assert not scorer._history

def test_freshness_keeps_history_only_for_live_series():
    def s(metric, age): return Telemetry("a", metric, 1, "u", NOW - timedelta(seconds=age), "x", "t")
    live, dead, future = [s("m", 0), s("m", 900)], [s("n", 900), s("n", 950)], [s("m", -999)]
    assert split_by_freshness(live + dead + future, NOW, 300, keep_history=True) == (live, dead + future)
    assert split_by_freshness(live, NOW, 300) == (live[:1], live[1:])

def test_rankers_are_swappable_and_configurable():
    nodes, edges = [NodeSignal("a", "api", .8), NodeSignal("b", "database", .78), NodeSignal("c", "api", .6)], [("b", "a"), ("b", "c")]
    assert EvidenceRanker().rank(CONTEXT, nodes, edges)[0]["node_id"] == "a"
    assert TopologyRanker().rank(CONTEXT, nodes, edges)[0]["node_id"] == "b"
    flat = TopologyRanker({"propagation_weight": 0, "reach_weight": 0})
    assert flat.rank(CONTEXT, nodes, edges)[0]["node_id"] == "a"
    for bad in ({"typo": 1}, {"reach_weight": -1}, {"reach_weight": "x"}):
        with pytest.raises(ValueError): TopologyRanker(bad)

@pytest.mark.parametrize("output", [None, [{"node_id": "a"}], [{"node_id": "ghost", "score": 1}], [{"node_id": "a", "score": float("nan")}],
                                    [{"node_id": "a", "score": 1}, {"node_id": "b", "score": 2}], [{"node_id": "a", "score": 1}] * 2])
def test_bad_ranking_stops_the_cycle_with_evidence(tmp_path, output):
    class Bad(EvidenceRanker):
        def rank(self, *a): return output
    store = RuntimeStore(tmp_path / "x.db")
    with pytest.raises(ValueError): AROSRuntime(store, ranker=Bad()).run_cycle([NodeSignal("a", "api", 1), NodeSignal("b", "api", 1)], [], cycle_id="c", context=CONTEXT)
    assert store.events("c")[-1]["payload"]["stage"] == "assess"

def test_gate_limits_proposed_actions():
    nodes = [NodeSignal("a", "database", .9), NodeSignal("b", "database", .8)]
    assert [a["target"] for a in build_action_plan(nodes, [], eligible={"b"})["actions"]] == ["b"]
    assert build_action_plan(nodes, [], eligible=set())["actions"] == []

def test_temporal_gate_runs_from_config(installed, tmp_path):
    pytest.importorskip("numpy"); broker = Broker(); installed("broker", lambda: broker); broker.lag = 100
    gate = {"name": "temporal", "settings": {"threshold": .4, "required": 2, "window": 3, "baseline_window": 6, "baseline_gap": 2}}
    p = pl.build_pipeline(config(plugins={"connector": {"name": "broker"}, "gate": gate}), tmp_path)
    for _ in range(12): assert p.run_once(now=NOW)["normalization"]["eligible"] == []
    broker.lag = 950
    first, second = p.run_once(now=NOW), p.run_once(now=NOW)
    assert first["decision"]["proposed_actions"] == [] and second["normalization"]["eligible"] == ["orders"]
    assert second["decision"]["proposed_actions"][0]["target"] == "orders"

def test_scorer_output_is_checked(installed, tmp_path):
    class Odd:
        manifest = ConnectorManifest("odd", "1", capabilities=frozenset({"scoring"}))
        out = Scores({"orders": .9})
        def score(self, *a): return self.out
    installed("broker", Broker); p = pl.build_pipeline(config(), tmp_path); p.plugins["scorer"] = Odd()
    assert p.run_once(now=NOW)["normalization"]["excluded"] == {"billing": ["not_scored"]}
    for bad in ({}, Scores({"ghost": 1}), Scores({"orders": float("inf")}), Scores({"orders": -1}), Scores({"orders": 1}, {"orders": ["x"]})):
        p.plugins["scorer"].out = bad
        with pytest.raises(ValueError): p.run_once(now=NOW, cycle_id="bad")
        assert p.runtime.store.events("bad")[-1]["payload"]["stage"] == "score"

# --- configuration and command line

def test_evidence_names_plugins_but_never_settings(installed, tmp_path):
    installed("broker", Broker)
    plugins = {"connector": {"name": "broker", "settings": {"token": "hunter2"}}}
    p = pl.build_pipeline(config(plugins=plugins), tmp_path); p.run_once(now=NOW, cycle_id="c")
    events = p.runtime.store.events("c")
    assert events[0]["event_type"] == "pipeline_recorded" and events[0]["payload"]["connector"] == {"name": "broker", "version": "1.2"}
    assert "hunter2" not in json.dumps(events) and p.runtime.store.verify_chain()

def test_same_plugin_in_two_slots_is_one_instance(installed, tmp_path):
    installed("broker", Broker)
    p = pl.build_pipeline(config(plugins={"connector": {"name": "broker"}, "verifier": {"name": "broker"}}), tmp_path)
    assert p.plugins["connector"] is p.plugins["verifier"]
    assert p.run_once(now=NOW)["verification"]["status"] == "NO_ACTION" and p.plugins["connector"].verified == 1

@pytest.mark.parametrize("change,error", [
    ({"version": 2}, "version"), ({"typo": 1}, "unknown top-level"), ({"store": ""}, "store"), ({"context": {"tenant_id": "t"}}, "environment"),
    ({"policy": {"mode": "simulation"}}, "observe-only"), ({"policy": {"minimum_pressure": 9}}, "policy"), ({"policy": {"allowed_actions": ["x"]}}, "unknown keys"),
    ({"cycle": {"forward_relations": "hosts"}}, "list"), ({"kinds": {"a": 1}}, "names"), ({"plugins": {}}, "connector"),
    ({"plugins": {"connector": {}}}, "needs a name"), ({"plugins": {"connector": {"name": "broker"}, "actuator": {"name": "x"}}}, "unknown keys"),
    ({"plugins": {"connector": {"name": "broker", "settings": 1}}}, "table")])
def test_invalid_config_rejected_before_loading_plugins(monkeypatch, tmp_path, change, error):
    monkeypatch.setattr(pl, "load_plugin", lambda *a, **k: pytest.fail("loaded a plugin from an invalid config"))
    with pytest.raises(pl.ConfigError, match=error): pl.build_pipeline({**config(), **change}, tmp_path)
    assert not list(tmp_path.iterdir())

def test_example_config_is_valid(tmp_path):
    example = tmp_path / "aros.toml"
    text = (Path(__file__).parent.parent / "examples/prometheus-kubernetes.toml").read_text(encoding="utf-8")
    example.write_text(text, encoding="utf-8")
    with pytest.raises(em.ExtensionLoadError, match="token_file"): pl.load_pipeline(example)  # a missing token file fails closed
    (tmp_path / "token").write_text("t")
    example.write_text(text.replace("/var/run/secrets/kubernetes.io/serviceaccount/token", (tmp_path / "token").as_posix())
                       .replace('kubernetes_ca_file = ', '# '), encoding="utf-8")
    p = pl.load_pipeline(example)
    assert p.describe().keys() == {"connector", "scorer", "ranker"} and set(p.plugins["scorer"].metrics) == {"latency_ms", "error_rate", "cpu_utilization"}
    assert p.plugins["scorer"].metrics["latency_ms"].relative_to == "latency_normal_ms"

def test_command_line(installed, tmp_path, capsys):
    installed("broker", lambda: Broker()); path = tmp_path / "a.toml"
    path.write_text('version = 1\nstore = "x.db"\n[context]\ntenant_id = "t"\nenvironment = "e"\n[cycle]\nmax_age_seconds = 1e9\n[plugins.connector]\nname = "broker"\n')
    assert cli.main(["plugins"]) == 0 and "topology" in capsys.readouterr().out
    assert cli.main(["check", "--config", str(path)]) == 0 and json.loads(capsys.readouterr().out)["status"] == "OK"
    assert cli.main(["run", "--config", str(path), "--cycles", "2", "--interval", "0"]) == 0
    assert [json.loads(x)["status"] for x in capsys.readouterr().out.splitlines()] == ["COMPLETED"] * 2
    path.write_text(path.read_text().replace("1e9", "1"))
    assert cli.main(["run", "--config", str(path)]) == 1 and json.loads(capsys.readouterr().out)["status"] == "FAILED"
    assert cli.main(["check", "--config", str(tmp_path / "none.toml")]) == 2

# --- testkit

@pytest.mark.parametrize("build", [Broker, ThresholdScorer, RobustDeviationScorer, TopologyRanker, ExplainedAwayRanker, EvidenceRanker])
def test_testkit_accepts_conforming_plugins(build):
    plugin = build(); assert check_plugin(plugin, CONTEXT) == plugin.manifest.capabilities

def test_testkit_accepts_temporal_gate():
    pytest.importorskip("numpy")
    from aros_mvp.plugins.temporal import TemporalGatePlugin
    assert check_plugin(TemporalGatePlugin({"threshold": .4}), CONTEXT) == {"gating"}

def test_testkit_catches_faults_and_never_acts():
    class Actor:
        manifest = ConnectorManifest("actor", "1", capabilities=frozenset({"actions"})); calls = 0
        def execute(self, c, a): self.calls += 1; return {"status": "executed"}
    actor = Actor(); assert check_plugin(actor, CONTEXT) == set() and actor.calls == 0
    assert check_plugin(actor, CONTEXT, allow_actions=True) == {"actions"} and actor.calls == 1
    class Mutates(EvidenceRanker):
        def rank(self, c, nodes, edges): edges.clear(); return super().rank(c, nodes, edges)
    with pytest.raises(AssertionError, match="modified"): check_plugin(Mutates(), CONTEXT)
    class Ghost(Broker):
        def dependencies(self, c, r): return [Dependency("orders", "ghost", "x", "t")]
    with pytest.raises(ValueError, match="unknown endpoint"): check_plugin(Ghost(), CONTEXT)

# --- size-independent ranking and per-resource scales

def _star(dependents):
    """A hub used by many resources, and a real fault that nothing depends on."""
    nodes = [NodeSignal("hub", "api", .6), NodeSignal("fault", "api", 1.0), *(NodeSignal(f"d{i}", "api", .5) for i in range(dependents))]
    return nodes, [("hub", f"d{i}") for i in range(dependents)]

@pytest.mark.parametrize("dependents", [1, 10, 200])
def test_explained_away_does_not_depend_on_system_size(dependents):
    ranked = ExplainedAwayRanker().rank(CONTEXT, *_star(dependents))
    scores = {r["node_id"]: r["score"] for r in ranked}
    assert ranked[0]["node_id"] == "fault" and scores["hub"] == .6 and scores["d0"] == .25

def test_v09_bonus_grows_with_system_size():
    assert TopologyRanker().rank(CONTEXT, *_star(1))[0]["node_id"] == "fault"
    assert TopologyRanker().rank(CONTEXT, *_star(200))[0]["node_id"] == "hub"  # the flaw this ranker avoids

def test_explained_away_follows_a_chain_to_its_source():
    nodes = [NodeSignal("web", "api", .9), NodeSignal("cart", "api", .85), NodeSignal("db", "database", .8)]
    ranked = ExplainedAwayRanker().rank(CONTEXT, nodes, [("db", "cart"), ("cart", "web")])
    assert ranked[0] == {"node_id": "db", "score": .8, "local_pressure": .8, "explained_by": None}
    assert ranked[-1]["explained_by"] in {"db", "cart"}

def test_explained_away_ignores_healthy_dependencies_cycles_and_self_links():
    nodes = [NodeSignal("a", "api", .9), NodeSignal("b", "api", .2)]
    assert ExplainedAwayRanker().rank(CONTEXT, nodes, [("b", "a"), ("a", "b"), ("a", "a")])[0]["score"] == .9

@pytest.mark.parametrize("bad", [{"discount": 1.1}, {"discount": -1}, {"typo": 1}, {"discount": True}])
def test_explained_away_rejects_bad_settings(bad):
    with pytest.raises(ValueError): ExplainedAwayRanker(bad)

RELATIVE = {"latency_ms": {"full_scale": 10, "relative_to": "latency_normal_ms"}}

def _latency(**values):
    resources = [Resource(r, "service", r, "x", "t", "e") for r in values]
    return resources, [Telemetry(r, m, v, "ms", NOW, "x", "t") for r, pair in values.items()
                       for m, v in zip(("latency_ms", "latency_normal_ms"), pair) if v is not None]

def test_relative_scale_sees_a_fast_service_slow_down():
    resources, samples = _latency(fast=(16.5, 3), slow=(900, 900), quicker=(10, 50))
    scores = ThresholdScorer({"metrics": RELATIVE}).score(CONTEXT, resources, samples)
    assert scores.pressures == {"fast": .5, "slow": 0, "quicker": 0}
    assert scores.metrics["fast"] == {"latency_ms": 16.5, "latency_normal_ms": 3}
    fixed = ThresholdScorer({"metrics": {"latency_ms": {"full_scale": 5400}}}).score(CONTEXT, resources, [s for s in samples if s.metric == "latency_ms"])
    assert fixed.pressures["fast"] < fixed.pressures["slow"]  # one scale for all gets this backwards

def test_relative_scale_floor_missing_and_invalid_normals():
    scorer = ThresholdScorer({"metrics": RELATIVE})
    assert scorer.score(CONTEXT, *_latency(a=(2, .1))).pressures["a"] == pytest.approx(1 / 9, abs=1e-6)
    assert scorer.score(CONTEXT, *_latency(a=(2, None))).excluded == {"a": ["latency_normal_ms"]}
    with pytest.raises(ValueError, match="normal value"): scorer.score(CONTEXT, *_latency(a=(2, float("nan"))))
    resources, samples = _latency(a=(2, 1))
    with pytest.raises(ValueError, match="duplicate"): scorer.score(CONTEXT, resources, samples + samples[1:])
    optional = {"latency_ms": {**RELATIVE["latency_ms"], "required": False}, "error_rate": {}}
    resources, samples = _latency(a=(99, None))
    result = ThresholdScorer({"metrics": optional}).score(CONTEXT, resources, samples + [Telemetry("a", "error_rate", .05, "u", NOW, "x", "t")])
    assert result.pressures == {"a": .5}  # an unscalable optional metric is skipped, not guessed

@pytest.mark.parametrize("bad", [{"full_scale": 1, "relative_to": "n"}, {"full_scale": 10, "relative_to": ""}, {"full_scale": 10, "relative_to": "latency_ms"},
                                 {"full_scale": 10, "relative_to": "n", "minimum_normal": 0}])
def test_invalid_relative_settings_rejected(bad):
    with pytest.raises(ValueError): ThresholdScorer({"metrics": {"latency_ms": bad}})

from aros_mvp.v05 import (
    build_topology, build_scenarios, observe, structural_scores,
    choose_structural_action, run_episode, run_v05
)

def test_topology_is_connected_dag_with_expected_sizes():
    for size in (20, 30, 50):
        nodes, edges = build_topology(size)
        assert len(nodes) == size
        assert len(edges) >= size - 1
        assert all(int(a[1:]) < int(b[1:]) for a,b in edges)

def test_cohort_contains_healthy_and_multi_fault_cases():
    scenarios = build_scenarios(9203, 100, 30)
    assert sum(not s.roots for s in scenarios) == 20
    assert any(len(s.roots) == 2 for s in scenarios)

def test_controller_uses_topology_and_telemetry_only():
    nodes, edges = build_topology(30)
    s = next(x for x in build_scenarios(9203,100,30) if x.roots and x.action_effective)
    obs = observe(nodes, edges, s, set())
    target, trace = choose_structural_action(nodes, edges, obs)
    assert target in {n.node_id for n in nodes}
    assert trace["target"] == target
    assert "roots" not in trace and "root_classes" not in trace

def test_healthy_topology_does_not_trigger():
    nodes, edges = build_topology(20)
    s = next(x for x in build_scenarios(9203,100,20) if not x.roots)
    obs = observe(nodes, edges, s, set())
    target, _ = choose_structural_action(nodes, edges, obs)
    assert target is None

def test_action_is_allowlisted_and_trace_explains_target():
    nodes, edges = build_topology(30)
    s = next(x for x in build_scenarios(9203,100,30) if x.roots and x.action_effective)
    result = run_episode(s,30,"aros_v05")
    assert result["action"] in {"reroute_path","shed_ingress_load","scale_worker","shed_database_load","shift_cache_traffic"}
    assert result["target"] is not None
    assert result["decision_trace"]["reason"]

def test_v05_replay_is_deterministic_and_compares_baselines():
    a=run_v05(30,(9203,),20)
    b=run_v05(30,(9203,),20)
    assert a == b
    assert {x["policy"] for x in a["cohorts"]["9203"]["policies"]} == {
        "aros_v05","reactive_local","generic_scale","no_action"
    }

def test_healthy_controls_have_no_false_interventions():
    report=run_v05(100,(9203,),20)
    for row in report["cohorts"]["9203"]["policies"]:
        assert row["healthy_false_intervention_rate"]["estimate"] == 0.0

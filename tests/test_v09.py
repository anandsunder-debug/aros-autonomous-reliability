import pytest
from aros_mvp.v09 import NodeSignal, rank_root_causes, build_action_plan, execute_plan
from aros_mvp.mig_sim_provider import MIGSimulationProvider

def signals():
    return [
        NodeSignal("db-a", "database", .95, 180, .03, 55),
        NodeSignal("worker-a", "worker", .72, 140, .02, 42),
        NodeSignal("api-a", "api", .30, 90, .004, 12),
        NodeSignal("cache-a", "cache", .10, 60, .002, 4),
    ]

def test_root_cause_ranking_uses_topology_and_telemetry():
    ranked = rank_root_causes(signals(), [("db-a","worker-a"),("worker-a","api-a"),("cache-a","api-a")])
    assert ranked[0]["node_id"] == "db-a"
    assert ranked[0]["affected_downstream"] == 2

def test_plan_is_bounded_and_component_specific():
    plan = build_action_plan(signals(), [("db-a","worker-a"),("worker-a","api-a")], max_actions=2)
    assert len(plan["actions"]) == 2
    assert plan["actions"][0]["action"] == "shed_database_load"
    assert len({x["target"] for x in plan["actions"]}) == len(plan["actions"])

def test_no_action_when_healthy():
    healthy = [NodeSignal("api","api",.1,60,.001,2)]
    assert build_action_plan(healthy, [], max_actions=2)["status"] == "NO_ACTION"

def test_invalid_plan_bound_rejected():
    with pytest.raises(ValueError):
        build_action_plan(signals(), [], max_actions=4)

def test_provider_executes_and_independent_recovery_not_claimed():
    plan = build_action_plan(signals(), [], max_actions=2)
    provider = MIGSimulationProvider({"db-a": .95, "worker-a": .72})
    result = execute_plan(plan, provider)
    assert result["status"] == "DISPATCHED"
    assert len(result["receipts"]) == 2
    assert result["claimed_recovery"] is False

def test_duplicate_idempotency_key_does_not_apply_twice():
    provider = MIGSimulationProvider({"db-a": 1.0})
    action = {"target":"db-a","action":"shed_database_load","expected_relief":.5}
    a = provider.execute(action, "same-key")
    b = provider.execute(action, "same-key")
    assert a == b
    assert provider.calls == 1
    assert provider.state["db-a"] == .5

def test_partial_plan_stops_after_rejection():
    plan = {"actions":[{"target":"db-a","action":"shed_database_load","expected_relief":.5},
                       {"target":"worker-a","action":"scale_worker","expected_relief":.4}]}
    provider = MIGSimulationProvider({"db-a":1.0,"worker-a":1.0}, fail_targets={"worker-a"})
    result = execute_plan(plan, provider)
    assert result["status"] == "PARTIAL"
    assert len(result["receipts"]) == 2
    assert result["failure"]["error"] == "provider_non_execution"

def test_provider_timeout_is_reported_not_retried():
    plan = {"actions":[{"target":"db-a","action":"shed_database_load","expected_relief":.5}]}
    provider = MIGSimulationProvider({"db-a":1.0}, timeout_targets={"db-a"})
    result = execute_plan(plan, provider)
    assert result["status"] == "FAILED"
    assert result["failure"]["error"] == "TimeoutError"
    assert provider.calls == 1

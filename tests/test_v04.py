from aros_mvp.v04 import (
    Telemetry, build_cohort, classify_fault, choose_action, run_episode, run_v04
)

def test_classifier_uses_telemetry_signatures():
    assert classify_fault(Telemetry(6, 126, .022, 37, .795))[0] == "cascading_dependency"
    assert classify_fault(Telemetry(5, 90, .003, 28, .898))[0] == "database_saturation"
    assert classify_fault(Telemetry(6, 107, .030, 21, .432))[0] == "partial_network_degradation"

def test_action_selection_is_fault_specific_and_explainable():
    cases = [
        (Telemetry(6,126,.022,37,.795), "worker_scale_out"),
        (Telemetry(5,90,.003,28,.898), "database_load_shed"),
        (Telemetry(6,107,.030,21,.432), "network_reroute"),
    ]
    for telemetry, expected in cases:
        action, trace = choose_action(telemetry)
        assert action == expected
        assert trace["confidence"] >= .8
        assert expected in trace["scores"]

def test_healthy_control_does_not_trigger():
    action, trace = choose_action(Telemetry(3, 64, .002, 8, .42))
    assert action is None

def test_policy_does_not_expose_fault_label_to_decision_trace():
    scenario = next(s for s in build_cohort(6101, 100) if s.fault_type == "partial_network_degradation" and s.action_effective)
    result = run_episode(scenario, "aros_v04")
    assert "fault_type" not in result["decision_trace"]
    assert result["action"] == "network_reroute"

def test_all_fault_classes_have_distinct_actions_and_recovery():
    scenarios = build_cohort(6101, 100)
    for fault, action in [
        ("cascading_dependency", "worker_scale_out"),
        ("database_saturation", "database_load_shed"),
        ("partial_network_degradation", "network_reroute"),
    ]:
        s = next(x for x in scenarios if x.fault_type == fault and x.action_effective)
        result = run_episode(s, "aros_v04")
        assert result["action"] == action
        assert result["recovered"] is True, (fault, s.severity, result["telemetry_trace"])

def test_heldout_report_reproducible_and_has_baselines():
    a = run_v04(30, (6101,))
    b = run_v04(30, (6101,))
    assert a == b
    assert {p["policy"] for p in a["cohorts"]["6101"]["policies"]} == {
        "aros_v04", "tuned_predictive", "tuned_reactive", "no_action"
    }

def test_healthy_controls_have_no_false_interventions():
    report = run_v04(100, (6101,))
    for policy in report["cohorts"]["6101"]["policies"]:
        assert policy["healthy_false_intervention_rate"]["estimate"] == 0.0

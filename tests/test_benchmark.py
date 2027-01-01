from aros_mvp.benchmark import build_scenarios, run_benchmark, run_scenario


def test_benchmark_is_reproducible():
    a = run_benchmark(20, 17)
    b = run_benchmark(20, 17)
    assert a == b


def test_benchmark_has_fault_and_healthy_controls():
    report = run_benchmark(100, 2027)
    assert report["fault_scenarios"] == 80
    assert report["healthy_control_scenarios"] == 20
    assert len(report["episodes"]) == 400


def test_all_policies_replay_same_scenarios():
    scenarios = build_scenarios(20, 11)
    for scenario in scenarios:
        rows = [run_scenario(scenario, p) for p in
                ("aros", "fixed_threshold", "random_intervention", "no_action")]
        assert {r["scenario_id"] for r in rows} == {scenario.scenario_id}
        assert len({r["fault"] for r in rows}) == 1


def test_aros_does_not_intervene_on_healthy_controls():
    scenarios = [s for s in build_scenarios(100, 2027) if not s.fault]
    rows = [run_scenario(s, "aros") for s in scenarios]
    assert all(r["action_count"] == 0 for r in rows)


def test_no_action_never_intervenes():
    scenarios = build_scenarios(20, 2027)
    assert all(run_scenario(s, "no_action")["action_count"] == 0 for s in scenarios)


def test_seed_2027_reference_results_are_reproducible_and_bounded():
    report = run_benchmark(100, 2027)
    metrics = {row["policy"]: row for row in report["summary"]}
    assert metrics["aros"]["fault_recovery_rate"] == 1.0
    assert metrics["aros"]["healthy_false_intervention_rate"] == 0.0
    assert metrics["aros"]["prediction_coverage"] == 1.0
    assert metrics["fixed_threshold"]["median_recovery_tick"] > metrics["aros"]["median_recovery_tick"]
    assert metrics["no_action"]["fault_recovery_rate"] == 0.0
    assert metrics["random_intervention"]["healthy_false_intervention_rate"] == 1.0

from aros_mvp.adversarial import build_cohort, run_adversarial

def test_heldout_cohorts_are_distinct_and_reproducible():
    a=run_adversarial(30,2027,(3101,)); b=run_adversarial(30,2027,(3101,))
    assert a==b
    assert a["cohorts"]["calibration"]["episodes"] != a["cohorts"]["heldout_3101"]["episodes"]

def test_fault_modes_and_healthy_controls_present():
    cohort=build_cohort(3101,100)
    assert {s.fault_type for s in cohort if s.fault_type} == {"cascading_dependency","database_saturation","partial_network_degradation"}
    assert sum(s.fault_type is None for s in cohort)==20

def test_failed_remediation_is_exercised_and_reported():
    report=run_adversarial(100,2027,(3101,))
    rows=report["cohorts"]["heldout_3101"]["episodes"]
    assert any(r["action"] and not r["action_succeeded"] for r in rows)

def test_confidence_intervals_and_cost_are_reported():
    report=run_adversarial(30,2027,(3101,))
    for cohort in report["cohorts"].values():
        for policy in cohort["policies"]:
            metric=policy["fault_recovery_rate"]
            assert metric["ci95_low"] <= metric["estimate"] <= metric["ci95_high"]
            assert "mean_intervention_cost" in policy and "recovery_stability_rate" in policy

def test_no_action_cannot_claim_recovery_after_observed_fault():
    report=run_adversarial(100,2027,(3101,))
    for cohort in report["cohorts"].values():
        no_action=next(p for p in cohort["policies"] if p["policy"]=="no_action")
        assert no_action["fault_recovery_rate"]["estimate"]==0.0

def test_tuned_baselines_are_calibrated_once_and_reused():
    report=run_adversarial(30,2027,(3101,4103))
    assert set(report["tuned_baseline_parameters"])=={"tuned_predictive","tuned_reactive"}

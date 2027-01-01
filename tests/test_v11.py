import pytest
from aros_mvp.v11 import run_v11, evaluate_episode
from aros_mvp.v05 import build_scenarios

def test_v11_is_deterministic():
    a = run_v11(20, (19139,), (20,), ("layered",), (1, 2))
    b = run_v11(20, (19139,), (20,), ("layered",), (1, 2))
    assert a == b

def test_hidden_labels_not_exposed_to_controller():
    scenario = next(x for x in build_scenarios(19139, 100, 20) if x.roots)
    row = evaluate_episode(scenario, 20, "hub", 2, 1913901)
    assert "hidden_roots" not in row
    assert "structural_selected" in row

def test_healthy_controls_do_not_claim_recovery_by_intervention():
    scenario = next(x for x in build_scenarios(19139, 100, 20) if not x.roots)
    row = evaluate_episode(scenario, 20, "layered", 2, 1913901)
    assert row["healthy_false_intervention"] is False

def test_budget_and_topology_validation():
    with pytest.raises(ValueError):
        run_v11(20, (1,), (20,), ("layered",), (4,))
    with pytest.raises(ValueError):
        run_v11(20, (1,), (20,), ("unknown",), (1,))

def test_corruption_parameters_are_deterministic_and_reported():
    report = run_v11(20, (20143,), (20,), ("hub",), (1,), .2, .1, .1, True)
    assert report["observation_model"]["missing_rate"] == .1
    assert len(report["cohorts"]) == 1

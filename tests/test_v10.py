import pytest
from aros_mvp.v05 import build_scenarios
from aros_mvp.v10 import evaluate_episode, run_v10

def test_localization_scores_are_evaluator_side_and_bounded():
    s=next(x for x in build_scenarios(16127,100,20) if x.roots)
    row=evaluate_episode(s,20,2)
    assert row["top1_hit"] in (True,False)
    assert row["top3_hit"] in (True,False)
    assert 0 <= row["top3_root_recall"] <= 1
    assert "hidden_roots_evaluator_only" in row

def test_healthy_controls_never_intervene():
    s=next(x for x in build_scenarios(16127,100,20) if not x.roots)
    for budget in (1,2,3):
        row=evaluate_episode(s,20,budget)
        assert row["action_count"] == 0
        assert row["healthy_false_intervention"] is False

def test_action_budget_is_respected():
    s=next(x for x in build_scenarios(17129,100,50) if len(x.roots)==2)
    for budget in (1,2,3):
        row=evaluate_episode(s,50,budget)
        assert row["action_count"] <= budget

def test_replay_is_deterministic_across_unseen_topologies():
    a=run_v10(20,(16127,),(20,50),(1,2))
    b=run_v10(20,(16127,),(20,50),(1,2))
    assert a == b

def test_invalid_action_budget_rejected():
    with pytest.raises(ValueError):
        run_v10(20,(16127,),(20,),(4,))

def test_invalid_topology_rejected():
    with pytest.raises(ValueError):
        run_v10(20,(16127,),(40,),(1,))

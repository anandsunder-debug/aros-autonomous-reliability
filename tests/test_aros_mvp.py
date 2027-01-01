from aros_mvp.engine import run_episode
from aros_mvp.audit import EventLedger
from aros_mvp.simulation import ServiceSimulator
from aros_mvp.agent import ReliabilityAgent

def test_end_to_end_episode_is_independently_verified():
    result = run_episode()
    assert result["audit"]["integrity_pass"]
    assert result["audit"]["fault_independently_observed"]
    assert result["audit"]["prediction_recorded_before_fault"]
    assert result["audit"]["independently_confirmed_actions"] == 1
    assert result["audit"]["recovery_independently_confirmed"]

def test_agent_does_not_receive_ground_truth():
    sim = ServiceSimulator()
    agent = ReliabilityAgent()
    obs = sim.step()
    assert not hasattr(obs, "fault_onset_tick")
    assert "fault_onset_tick" not in obs.as_agent_payload()

def test_event_ledger_detects_tampering():
    ledger = EventLedger()
    ledger.append("x", {"v": 1}, 1)
    assert ledger.verify()
    ledger._events[0]["payload"]["v"] = 9
    assert not ledger.verify()

def test_action_is_bounded():
    sim = ServiceSimulator()
    try:
        sim.execute("delete_database")
    except ValueError:
        pass
    else:
        assert False, "unapproved action unexpectedly executed"

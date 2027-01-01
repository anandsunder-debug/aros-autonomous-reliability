import pytest
from aros_mvp.runtime import AROSRuntime, RuntimePolicy, RuntimeStore
from aros_mvp.v09 import NodeSignal
from aros_mvp.mig_sim_provider import MIGSimulationProvider

def sample():
    return [NodeSignal("db","database",.98,180,.03,60),NodeSignal("worker","worker",.72,140,.02,40),NodeSignal("api","api",.25,80,.003,8)]
class Verifier:
    def verify(self,cycle_id,receipts):
        return {"status":"VERIFIED" if receipts else "NO_ACTION","receipt_count":len(receipts),"authority":"test_independent_verifier"}

def test_default_runtime_is_observe_only_and_persistent(tmp_path):
    store=RuntimeStore(tmp_path/"runtime.db")
    result=AROSRuntime(store).run_cycle(sample(),[("db","worker"),("worker","api")],cycle_id="c1")
    assert result["decision"]["status"]=="ABSTAIN"
    assert result["dispatch"]["receipts"]==[]
    assert result["verification"]["status"]=="PENDING"
    assert store.get_cycle("c1")["status"]=="COMPLETED"
    assert store.verify_chain()

def test_simulation_actions_require_allowlist_and_verifier(tmp_path):
    policy=RuntimePolicy(mode="simulation",allowed_actions=frozenset({"shed_database_load"}),minimum_pressure=.7,minimum_score_margin=0)
    provider=MIGSimulationProvider({"db":.98})
    result=AROSRuntime(RuntimeStore(tmp_path/"runtime.db"),policy,Verifier()).run_cycle(sample(),[("db","worker"),("worker","api")],provider,"c2")
    assert len(result["dispatch"]["receipts"])==1
    assert result["verification"]["authority"]=="test_independent_verifier"
    assert result["production_actuation"] is False

def test_low_confidence_abstains(tmp_path):
    policy=RuntimePolicy(mode="simulation",allowed_actions=frozenset({"shed_database_load"}),minimum_score_margin=99)
    provider=MIGSimulationProvider({"db":.98})
    result=AROSRuntime(RuntimeStore(tmp_path/"r.db"),policy).run_cycle(sample(),[("db","worker"),("worker","api")],provider)
    assert result["decision"]["status"]=="ABSTAIN" and provider.calls==0

def test_invalid_policy_rejected():
    with pytest.raises(ValueError): RuntimePolicy(mode="production")
    with pytest.raises(ValueError): RuntimePolicy(mode="observe_only",allowed_actions=frozenset({"scale_worker"}))

def test_runtime_rejects_empty_telemetry(tmp_path):
    with pytest.raises(ValueError): AROSRuntime(RuntimeStore(tmp_path/"r.db")).run_cycle([],[])

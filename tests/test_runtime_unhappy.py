import json
import sqlite3
import pytest

from aros_mvp.runtime import AROSRuntime, RuntimePolicy, RuntimeStore
from aros_mvp.v09 import NodeSignal
from aros_mvp.mig_sim_provider import MIGSimulationProvider


def sample():
    return [
        NodeSignal("db", "database", .98, 180, .03, 60),
        NodeSignal("worker", "worker", .72, 140, .02, 40),
        NodeSignal("api", "api", .25, 80, .003, 8),
    ]


def policy():
    return RuntimePolicy(
        mode="simulation",
        allowed_actions=frozenset({"shed_database_load", "scale_worker"}),
        minimum_pressure=.7,
        minimum_score_margin=0,
        max_actions=2,
    )


class RecordingVerifier:
    def __init__(self, status="NO_ACTION"):
        self.status = status
        self.calls = []

    def verify(self, cycle_id, receipts):
        self.calls.append((cycle_id, receipts))
        return {"status": self.status, "receipt_count": len(receipts)}


def test_provider_timeout_is_recorded_and_not_claimed_as_recovery(tmp_path):
    provider = MIGSimulationProvider({"db": .98}, timeout_targets={"db"})
    verifier = RecordingVerifier()
    result = AROSRuntime(
        RuntimeStore(tmp_path / "timeout.db"), policy(), verifier
    ).run_cycle(sample(), [("db", "worker"), ("worker", "api")], provider, "timeout")

    assert result["dispatch"]["status"] == "FAILED"
    assert result["dispatch"]["failure"]["error"] == "TimeoutError"
    assert result["dispatch"]["receipts"] == []
    assert result["dispatch"]["claimed_recovery"] is False
    assert verifier.calls == [("timeout", [])]
    assert result["verification"]["status"] == "NO_ACTION"


def test_provider_rejection_preserves_rejected_receipt(tmp_path):
    provider = MIGSimulationProvider({"db": .98}, fail_targets={"db"})
    result = AROSRuntime(
        RuntimeStore(tmp_path / "reject.db"), policy(), RecordingVerifier()
    ).run_cycle(sample(), [("db", "worker"), ("worker", "api")], provider, "reject")

    assert result["dispatch"]["status"] == "FAILED"
    assert len(result["dispatch"]["receipts"]) == 1
    assert result["dispatch"]["receipts"][0]["status"] == "rejected"
    assert result["dispatch"]["claimed_recovery"] is False


def test_partial_dispatch_stops_after_first_failed_action(tmp_path):
    class FirstExecThenTimeout:
        def __init__(self):
            self.calls = 0
        def execute(self, action, idempotency_key):
            self.calls += 1
            if self.calls == 1:
                from aros_mvp.v09 import ActionReceipt
                return ActionReceipt("receipt-1", action["target"], action["action"],
                                     "executed", .98, .4)
            raise TimeoutError("second action timed out")

    provider = FirstExecThenTimeout()
    result = AROSRuntime(
        RuntimeStore(tmp_path / "partial.db"), policy(), RecordingVerifier()
    ).run_cycle(sample(), [("db", "worker"), ("worker", "api")], provider, "partial")

    assert result["dispatch"]["status"] == "PARTIAL"
    assert len(result["dispatch"]["receipts"]) == 1
    assert result["dispatch"]["failure"]["error"] == "TimeoutError"
    assert result["dispatch"]["claimed_recovery"] is False
    assert provider.calls == 2


def test_missing_verifier_leaves_execution_unverified(tmp_path):
    provider = MIGSimulationProvider({"db": .98})
    result = AROSRuntime(
        RuntimeStore(tmp_path / "no-verifier.db"), policy()
    ).run_cycle(sample(), [("db", "worker"), ("worker", "api")], provider, "unverified")

    assert result["dispatch"]["status"] == "DISPATCHED"
    assert result["verification"]["status"] == "PENDING"
    assert result["production_actuation"] is False


def test_unknown_topology_edge_is_rejected_without_cycle_record(tmp_path):
    store = RuntimeStore(tmp_path / "bad-topology.db")
    runtime = AROSRuntime(store)
    with pytest.raises(ValueError, match="unknown node"):
        runtime.run_cycle(sample(), [("db", "missing")], cycle_id="bad-edge")
    assert store.get_cycle("bad-edge") is None
    assert store.verify_chain()


def test_corrupted_event_payload_breaks_hash_chain(tmp_path):
    path = tmp_path / "corrupt.db"
    store = RuntimeStore(path)
    store.append("c1", "telemetry_observed", {"pressure": .9})
    with sqlite3.connect(path) as db:
        db.execute("UPDATE events SET payload=? WHERE seq=1",
                   (json.dumps({"pressure": 0.0}),))
    assert store.verify_chain() is False


def test_invalid_verifier_result_is_rejected_and_not_saved(tmp_path):
    class InvalidVerifier:
        def verify(self, cycle_id, receipts):
            return {"unexpected": "missing status"}

    store = RuntimeStore(tmp_path / "invalid-verifier.db")
    runtime = AROSRuntime(store, policy(), InvalidVerifier())
    provider = MIGSimulationProvider({"db": .98})
    with pytest.raises(ValueError, match="must return a status object"):
        runtime.run_cycle(sample(), [("db", "worker"), ("worker", "api")],
                          provider, "bad-verifier")
    assert store.get_cycle("bad-verifier") is None
    # Earlier events remain as an auditable incomplete cycle.
    assert store.verify_chain()

"""Tests for the temporal intervention gate and its benchmark."""
import numpy as np
import pytest
from aros_mvp import temporal_benchmark as tb
from aros_mvp.temporal_gate import GateConfig, TemporalGate, apply_persistence, deviations
from aros_mvp.v09 import NodeSignal, rank_root_causes
from aros_mvp.v11 import _topology

CONFIG = GateConfig(.3, 3, 4, baseline_window=8, baseline_gap=2)

def triggers(x, config=CONFIG): return apply_persistence(deviations(np.asarray(x, float), config), config)[0]

def test_service_that_normally_runs_hot_is_quiet():
    assert not triggers(np.full((40, 1), .9)).any()

def test_sustained_rise_triggers_but_a_spike_does_not():
    spike, rise = np.full((40, 1), .2), np.full((40, 1), .2)
    spike[25:27], rise[25:] = .9, .9
    assert not triggers(spike).any()
    assert int(triggers(rise)[:, 0].argmax()) == 27

def test_missing_samples_are_not_evidence():
    x = np.full((40, 1), .2); x[25:28] = .9; x[26] = np.nan; x[28:] = np.nan
    assert not triggers(x).any()

def test_new_resource_cannot_trigger():
    x = np.full((40, 1), np.nan); x[25:] = 1.4
    assert not triggers(x)[:32].any()

def test_gate_never_uses_future_samples():
    x = np.random.default_rng(1).uniform(0, 1, (50, 4)); y = x.copy(); y[30:] = 1.5
    assert np.array_equal(triggers(x)[:30], triggers(y)[:30])

@pytest.mark.parametrize("config", [CONFIG, GateConfig(.5, use_baseline=False), GateConfig(.1, 10, 12)])
def test_streaming_matches_batch(config):
    x = np.random.default_rng(2).uniform(0, 1, (80, 3)); x[np.random.default_rng(3).random(x.shape) < .15] = np.nan
    x[50:, 1] += .6
    triggered, level = apply_persistence(deviations(x, config), config)
    ids, gate = ["a", "b", "c"], TemporalGate(["a", "b", "c"], config)
    for t, row in enumerate(x):
        got = gate.update({r: v for r, v in zip(ids, row) if not np.isnan(v)})
        assert got.keys() == {ids[i] for i in range(3) if triggered[t, i]}
        for r, v in got.items(): assert v == pytest.approx(level[t, ids.index(r)])
    assert triggered.any()

def test_invalid_inputs_rejected():
    for bad in ({"required": 3, "window": 2}, {"baseline_window": 2}, {"baseline_gap": -1}):
        with pytest.raises(ValueError): GateConfig(.3, **bad)
    with pytest.raises(ValueError): TemporalGate(["a", "a"], CONFIG)
    with pytest.raises(ValueError): TemporalGate(["a"], CONFIG).update({"ghost": 1.0})

@pytest.mark.parametrize("family", ["layered", "hub", "backbone"])
def test_vectorised_ranking_matches_v09(family):
    nodes, edges = _topology(20, family); rng = np.random.default_rng(4)
    for _ in range(10):
        p = rng.uniform(0, 1.2, 20)
        want = {r["node_id"]: r["score"] for r in rank_root_causes([NodeSignal(n.node_id, n.kind, v, 0, 0, 0) for n, v in zip(nodes, p)], edges, 20)}
        got = tb.rank_scores(p, tb._reach(nodes, edges))
        assert [want[n.node_id] for n in nodes] == pytest.approx(got, abs=2e-6)

def test_simulation_is_deterministic_and_twin_matches_before_fault():
    a, b = tb.simulate(1, 20, 20, "hub"), tb.simulate(1, 20, 20, "hub")
    assert np.array_equal(a[0], b[0], equal_nan=True)
    faulty, healthy, onset, roots, _ = a
    assert roots.any(1).all()
    for e, t in enumerate(onset):
        assert np.array_equal(faulty[e, :t], healthy[e, :t], equal_nan=True)
        assert np.nanmean(faulty[e, t:] - healthy[e, t:]) > 0

def test_seed_sets_are_disjoint_from_each_other_and_v11():
    assert not set(tb.CALIBRATION_SEEDS) & set(tb.HELDOUT_SEEDS)
    assert not {19139, 20143, 21149} & set(tb.CALIBRATION_SEEDS + tb.HELDOUT_SEEDS)

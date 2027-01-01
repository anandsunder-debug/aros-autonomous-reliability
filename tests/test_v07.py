from aros_mvp.v07 import forecast, series_for, calibrate, run_v07, predict_episode

def test_forecast_uses_only_observed_history():
    assert forecast([0.2, 0.3, 0.4], 3) == 0.5

def test_healthy_scenarios_have_no_fault_onset():
    rows=series_for(2027,100,20)
    healthy=[r for r in rows if not r["fault"]]
    assert len(healthy)==20
    assert all(r["onset"] is None for r in healthy)

def test_calibration_returns_candidate_threshold():
    rows=series_for(2027,100,20)
    threshold, grid=calibrate(rows)
    assert threshold in [0.40,0.45,0.50,0.55,0.60,0.65,0.70,0.75,0.80,0.85,0.90]
    assert len(grid)==11

def test_prediction_does_not_expose_ground_truth_to_alarm_logic():
    row={"id":"x","fault":True,"points":[0.1,0.3,0.5,0.7],"onset":4}
    result=predict_episode(row,0.65)
    assert result["alarm_tick"] is not None
    assert "roots" not in result

def test_v07_replay_is_deterministic_and_has_heldout_cohorts():
    a=run_v07(30,2027,(13101,),20)
    b=run_v07(30,2027,(13101,),20)
    assert a==b
    assert "13101" in a["cohorts"]
    assert a["evidence_class"]=="synthetic_simulator_only"

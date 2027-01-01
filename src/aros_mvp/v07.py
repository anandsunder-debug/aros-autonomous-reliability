"""AROS v0.7 predictive and calibration-adaptive intelligence benchmark.

Synthetic only. Calibration cohorts select a frozen forecast threshold; held-out
cohorts evaluate it without exposing fault labels or evaluator outcomes to policy.
"""
from __future__ import annotations
import argparse, json, random, statistics
from pathlib import Path
from .v05 import build_topology, build_scenarios, observe

def pressure_at(base: float, tick: int, growth: float) -> float:
    return max(0.0, base * (0.30 + growth * tick))

def series_for(seed: int, count: int, size: int):
    nodes, edges = build_topology(size)
    scenarios = build_scenarios(seed, count, size)
    rows = []
    for s in scenarios:
        base_obs = observe(nodes, edges, s, set())
        base = max(o.pressure for o in base_obs.values())
        growth = 0.105 + (int(s.scenario_id[-3:]) % 5) * 0.012 if s.roots else 0.0
        points = [pressure_at(base, t, growth) for t in range(1, 9)]
        onset = next((t for t, p in enumerate(points, 1) if p >= 0.65), None)
        rows.append({"id": s.scenario_id, "fault": bool(s.roots), "points": points,
                     "onset": onset, "roots": list(s.roots)})
    return rows

def forecast(points: list[float], tick: int) -> float:
    """One-step linear trend forecast, using only telemetry observed so far."""
    if tick < 2: return points[tick-1]
    return max(0.0, points[tick-1] + (points[tick-1] - points[tick-2]))

def predict_episode(row: dict, threshold: float) -> dict:
    first_alarm = None
    for tick in range(2, 8):
        if forecast(row["points"], tick) >= threshold:
            first_alarm = tick
            break
    onset = row["onset"]
    hit = first_alarm is not None and onset is not None and first_alarm <= onset
    false_alarm = first_alarm is not None and onset is None
    lead = onset - first_alarm if hit else None
    return {"id": row["id"], "fault": row["fault"], "onset": onset,
            "alarm_tick": first_alarm, "hit": hit, "false_alarm": false_alarm, "lead": lead}

def score(rows: list[dict], threshold: float) -> dict:
    preds = [predict_episode(r, threshold) for r in rows]
    fault = [p for p in preds if p["fault"]]
    healthy = [p for p in preds if not p["fault"]]
    tp = sum(p["hit"] for p in fault)
    fn = len(fault) - tp
    fp = sum(p["false_alarm"] or (p["alarm_tick"] is not None and p["fault"] and not p["hit"]) for p in preds)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    leads = [p["lead"] for p in fault if p["lead"] is not None]
    return {"threshold": threshold, "fault_count": len(fault), "healthy_count": len(healthy),
            "true_early_warnings": tp, "missed_faults": fn, "false_alarms": fp,
            "healthy_false_alarm_rate": sum(p["alarm_tick"] is not None for p in healthy) / max(1,len(healthy)),
            "precision": precision, "recall": recall,
            "mean_warning_lead_ticks": statistics.fmean(leads) if leads else None}

def calibrate(rows: list[dict]) -> tuple[float, list[dict]]:
    candidates = [round(x, 2) for x in (0.40,0.45,0.50,0.55,0.60,0.65,0.70,0.75,0.80,0.85,0.90)]
    scored = [score(rows, t) for t in candidates]
    # Maximize F1; ties prefer fewer false alarms, then the higher threshold.
    def key(x):
        p,r=x["precision"],x["recall"]
        f1=2*p*r/(p+r) if p+r else 0.0
        return (f1, -x["false_alarms"], x["threshold"])
    best=max(scored,key=key)
    return best["threshold"], scored

def run_v07(episodes: int=100, calibration_seed: int=2027,
            heldout_seeds: tuple[int,...]=(13101,14103,15107), size: int=30) -> dict:
    calibration = series_for(calibration_seed, episodes, size)
    adaptive_threshold, calibration_grid = calibrate(calibration)
    cohorts={}
    for seed in heldout_seeds:
        rows=series_for(seed,episodes,size)
        cohorts[str(seed)]={"fixed_forecast":score(rows,0.65),
                            "calibrated_forecast":score(rows,adaptive_threshold)}
    return {"benchmark":"AROS v0.7 predictive and calibration-adaptive intelligence",
            "evidence_class":"synthetic_simulator_only","calibration_seed":calibration_seed,
            "heldout_seeds":list(heldout_seeds),"episodes_per_cohort":episodes,
            "topology_size":size,"adaptive_threshold":adaptive_threshold,
            "calibration_grid":calibration_grid,"cohorts":cohorts,
            "design_notes":["One-step linear trend forecast uses telemetry history only.",
                "Adaptive threshold is selected on a separate calibration cohort and frozen on held-out cohorts.",
                "Fault labels and onset ticks are evaluator-private and used only for scoring.",
                "No online production learning, causal validation, or real infrastructure integration.",
                "Synthetic pressure dynamics and a single forecast horizon limit generalization."]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--episodes",type=int,default=100)
    p.add_argument("--calibration-seed",type=int,default=2027)
    p.add_argument("--heldout-seeds",type=int,nargs="+",default=[13101,14103,15107])
    p.add_argument("--topology-size",type=int,choices=[20,30,50],default=30)
    p.add_argument("--output",default="artifacts/aros-v07-100.json")
    a=p.parse_args()
    report=run_v07(a.episodes,a.calibration_seed,tuple(a.heldout_seeds),a.topology_size)
    path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print("adaptive threshold:",report["adaptive_threshold"])
    for seed,cohort in report["cohorts"].items():
        print("heldout",seed)
        for name,result in cohort.items():
            print(name,"precision",round(result["precision"],3),"recall",round(result["recall"],3),
                  "false alarms",result["false_alarms"],"lead",result["mean_warning_lead_ticks"])
    print("report:",path)

if __name__=="__main__": main()

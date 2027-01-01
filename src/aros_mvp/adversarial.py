"""Held-out adversarial benchmark for AROS. Synthetic evidence only."""
from __future__ import annotations
import argparse, json, random, statistics
from dataclasses import dataclass
from pathlib import Path

POLICIES = ("aros", "tuned_predictive", "tuned_reactive", "no_action")
FAULTS = ("cascading_dependency", "database_saturation", "partial_network_degradation")
SLO_LATENCY, SLO_ERROR, SLO_QUEUE = 100.0, 0.01, 25

@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    seed: int
    fault_type: str | None
    severity: float
    action_effective: bool
    onset: int = 5


def build_cohort(seed: int, count: int = 100) -> list[Scenario]:
    if count < 20: raise ValueError("count must be >=20")
    rng = random.Random(seed)
    fault_n = round(count * .8)
    kinds = [FAULTS[i % len(FAULTS)] for i in range(fault_n)]
    rng.shuffle(kinds)
    return [Scenario(f"s{seed}-{i:03d}", seed*1009+i,
        kinds[i] if i < fault_n else None,
        rng.uniform(.85,1.25) if i < fault_n else rng.uniform(0,.12),
        rng.random() >= .12 if i < fault_n else True) for i in range(count)]


def telemetry(s: Scenario, tick: int, acted_at: int | None, succeeded: bool) -> tuple[float,float,int]:
    if s.fault_type is None: return 58 + (tick % 4)*3, .002, 5 + tick % 7
    age=max(0,tick-s.onset)
    if s.fault_type == "cascading_dependency": latency,error,queue=78+age*48,.004+age*.018,20+age*17
    elif s.fault_type == "database_saturation": latency,error,queue=90+age*54,.003+age*.012,28+age*14
    else: latency,error,queue=72+age*35,.008+age*.022,12+age*9
    latency*=s.severity; error=min(.5,error*s.severity); queue=int(queue*s.severity)
    if acted_at is not None and succeeded:
        dt=tick-acted_at
        latency=max(55,latency*.38-dt*7); error=max(.001,error*.15-dt*.002); queue=max(4,int(queue*.25)-dt*2)
    return latency,error,queue


def choose(policy: str, tick: int, latency: float, error: float, queue: int, params: dict | None = None) -> bool:
    if policy == "aros": return tick >= 5 and latency >= 190 and error >= .025 and queue >= 45
    params=params or {}
    if policy in ("tuned_predictive","tuned_reactive"):
        return tick >= params.get("min_tick",4) and latency >= params["latency"] and error >= params["error"] and queue >= params["queue"]
    if policy == "no_action": return False
    raise ValueError(policy)


def run_episode(s: Scenario, policy: str, params: dict | None = None) -> dict:
    acted_at=None; action_success=False; healthy_streak=0; recovery=None; samples=[]; degradation_seen=False
    for tick in range(1,16):
        latency,error,queue=telemetry(s,tick,acted_at,action_success)
        if acted_at is None and choose(policy,tick,latency,error,queue,params):
            acted_at=tick; action_success=s.action_effective
            latency,error,queue=telemetry(s,tick,acted_at,action_success)
        healthy=latency<=SLO_LATENCY and error<=SLO_ERROR and queue<=SLO_QUEUE
        if s.fault_type is not None and tick>=s.onset and not healthy: degradation_seen=True
        healthy_streak=healthy_streak+1 if healthy and degradation_seen else 0
        if s.fault_type is not None and degradation_seen and healthy_streak>=3 and recovery is None: recovery=tick-2
        samples.append(latency)
    return {"scenario_id":s.scenario_id,"fault_type":s.fault_type,"fault":s.fault_type is not None,
      "action":acted_at is not None,"action_tick":acted_at,"action_succeeded":action_success,
      "recovered":recovery is not None,"recovery_tick":recovery,"mean_latency_ms":statistics.fmean(samples),
      "recovery_stability_ticks":3 if recovery is not None else 0,"action_cost":1.0 if acted_at is not None else 0.0}


def _ci(values: list[float], seed: int, reps: int=2000) -> dict:
    if not values: return {"estimate":None,"ci95_low":None,"ci95_high":None}
    rng=random.Random(seed); n=len(values); boots=[statistics.fmean(rng.choice(values) for __ in range(n)) for _ in range(reps)]
    boots.sort()
    return {"estimate":statistics.fmean(values),"ci95_low":boots[int(.025*reps)],"ci95_high":boots[min(reps-1,int(.975*reps))]}


def summarize(rows: list[dict], policy: str, seed: int) -> dict:
    faults=[r for r in rows if r["fault"]]; healthy=[r for r in rows if not r["fault"]]
    rec=[r for r in faults if r["recovered"]]
    return {"policy":policy,"episodes":len(rows),"fault_episodes":len(faults),"healthy_controls":len(healthy),
      "fault_recovery_rate":_ci([float(r["recovered"]) for r in faults],seed+1),
      "healthy_false_intervention_rate":_ci([float(r["action"]) for r in healthy],seed+2),
      "mean_latency_ms":_ci([r["mean_latency_ms"] for r in rows],seed+3),
      "mean_intervention_cost":_ci([r["action_cost"] for r in rows],seed+4),
      "median_recovery_tick":statistics.median([r["recovery_tick"] for r in rec]) if rec else None,
      "recovery_stability_rate":sum(r["recovered"] and r["recovery_stability_ticks"]==3 for r in faults)/len(faults) if faults else 0,
      "failed_action_rate":sum(r["action"] and not r["action_succeeded"] for r in rows)/len(rows),
      "fault_type_recovery":{kind:{"recovered":sum(r["recovered"] for r in faults if r["fault_type"]==kind),
       "episodes":sum(r["fault_type"]==kind for r in faults),
       "rate":sum(r["recovered"] for r in faults if r["fault_type"]==kind)/max(1,sum(r["fault_type"]==kind for r in faults))} for kind in FAULTS}}


def tune_baseline(scenarios: list[Scenario], policy: str) -> dict:
    if policy=="tuned_predictive": grid=[(l,e,q,4) for l in (105,125,145,165) for e in (.008,.012,.02) for q in (28,38,48)]
    elif policy=="tuned_reactive": grid=[(l,e,q,5) for l in (180,220,260,300) for e in (.02,.03,.04) for q in (45,60,75)]
    else: raise ValueError(policy)
    best=None
    for lat,err,q,tick in grid:
        params={"latency":lat,"error":err,"queue":q,"min_tick":tick}
        rows=[run_episode(s,policy,params) for s in scenarios]
        faults=[r for r in rows if r["fault"]]; healthy=[r for r in rows if not r["fault"]]
        recovery=sum(r["recovered"] for r in faults)/max(1,len(faults))
        false=sum(r["action"] for r in healthy)/max(1,len(healthy))
        action=sum(r["action"] for r in rows)/max(1,len(rows))
        score=recovery-.5*false-.02*action
        if best is None or score>best[0]: best=(score,params)
    return {**best[1],"calibration_score":best[0]}


def run_adversarial(count: int=100, train_seed: int=2027, heldout_seeds: tuple[int,...]=(3101,4103,5107)) -> dict:
    cohorts={"calibration":build_cohort(train_seed,count),**{f"heldout_{s}":build_cohort(s,count) for s in heldout_seeds}}
    tuned={p:tune_baseline(cohorts["calibration"],p) for p in ("tuned_predictive","tuned_reactive")}
    output={}
    for name,scenarios in cohorts.items():
        policy_rows={p:[run_episode(s,p,tuned.get(p)) for s in scenarios] for p in POLICIES}
        output[name]={"seed":scenarios[0].seed,"scenario_count":len(scenarios),
          "fault_types":{k:sum(s.fault_type==k for s in scenarios) for k in FAULTS},
          "policies":[summarize(policy_rows[p],p,train_seed+i*101) for i,p in enumerate(POLICIES)],
          "episodes":[r for p in POLICIES for r in policy_rows[p]]}
    return {"benchmark":"AROS adversarial held-out evaluation v0.3","calibration_seed":train_seed,
      "heldout_seeds":list(heldout_seeds),"scenario_count_per_cohort":count,"tuned_baseline_parameters":tuned,
      "cohorts":output,"protocol_notes":[
       "Synthetic fault signatures and remediation effects are explicit simulator assumptions.",
       "Policy thresholds are fixed before held-out cohorts; held-out results are not used for tuning.",
       "Failed remediation is represented by a deterministic per-scenario ineffective action.",
       "Confidence intervals are percentile bootstrap intervals over episodes; clustered scenario dependence is not modelled.",
       "Intervention cost is a normalized unit per action, not a monetary or operational cost.",
       "Recovery stability means three consecutive SLO-compliant ticks, not long-term production stability.",
       "No production generalization or causal superiority is established."]}


def main():
    p=argparse.ArgumentParser(); p.add_argument("--episodes",type=int,default=100); p.add_argument("--train-seed",type=int,default=2027)
    p.add_argument("--heldout-seeds",type=int,nargs="+",default=[3101,4103,5107]); p.add_argument("--output",default="artifacts/adversarial-100.json")
    a=p.parse_args(); report=run_adversarial(a.episodes,a.train_seed,tuple(a.heldout_seeds))
    path=Path(a.output); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(report,indent=2),encoding="utf-8")
    for cohort,body in report["cohorts"].items():
        print("\n"+cohort)
        for row in body["policies"]: print(row["policy"],"recovery=",row["fault_recovery_rate"]["estimate"],"false_intervention=",row["healthy_false_intervention_rate"]["estimate"],"failed_action=",row["failed_action_rate"])
    print(f"Adversarial report: {path}")
if __name__=="__main__": main()

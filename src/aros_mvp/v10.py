"""AROS v0.10 held-out structural intelligence evaluation.

The controller receives only topology and telemetry. Scenario root labels and
action effectiveness are retained by the evaluator and used only for scoring.
All action effects are synthetic simulator assumptions.
"""
from __future__ import annotations
import argparse, json, statistics
from pathlib import Path
from .v05 import build_topology, build_scenarios, observe, Observation, ACTIONS
from .core import NodeSignal, rank_root_causes

def _signals(nodes, obs):
    return [NodeSignal(n.node_id,n.kind,obs[n.node_id].pressure,
                       obs[n.node_id].latency_ms,obs[n.node_id].error_rate,
                       obs[n.node_id].queue_depth) for n in nodes]

def _healthy(obs):
    return all(o.latency_ms <= 100 and o.error_rate <= .01 and o.queue_depth <= 25
               for o in obs.values())

def evaluate_episode(scenario, size: int, max_actions: int, threshold: float=.55):
    nodes, edges = build_topology(size)
    before = observe(nodes, edges, scenario, set())
    ranked = rank_root_causes(_signals(nodes,before), edges, top_k=len(nodes))
    ranking = [x["node_id"] for x in ranked]
    truth = set(scenario.roots)
    top1 = bool(truth.intersection(ranking[:1])) if truth else None
    top3 = bool(truth.intersection(ranking[:3])) if truth else None
    topk_recall = (len(truth.intersection(ranking[:3])) / len(truth)) if truth else None
    # Plan candidates are telemetry-ranked nodes above the pressure threshold.
    selected = [node_id for node_id in ranking
                if before[node_id].pressure >= threshold][:max_actions]
    executed = bool(selected and scenario.roots)
    mitigated = set(selected) if executed and scenario.action_effective else set()
    after = observe(nodes, edges, scenario, mitigated)
    recovered = bool(scenario.roots and _healthy(after))
    # Healthy controls must remain untouched; no action is allowed below threshold.
    return {
        "scenario_id": scenario.scenario_id, "fault": bool(truth),
        "hidden_roots_evaluator_only": sorted(truth),
        "top1_hit": top1, "top3_hit": top3, "top3_root_recall": topk_recall,
        "ranked_candidates": ranking[:5], "selected_targets": selected,
        "action_count": len(selected), "action_effective": bool(executed and scenario.action_effective),
        "recovered": recovered, "healthy_false_intervention": bool(not truth and selected),
        "recovery_tick": 3 if recovered else None,
        "evidence_class": "synthetic_simulator_only",
    }

def _rate(rows, field):
    vals=[float(r[field]) for r in rows if r["fault"]]
    return statistics.fmean(vals) if vals else None

def run_v10(episodes: int=100, seeds: tuple[int,...]=(16127,17129,18131),
            topology_sizes: tuple[int,...]=(20,50), action_budgets: tuple[int,...]=(1,2,3)):
    if episodes < 20: raise ValueError("episodes must be >=20")
    if not topology_sizes or any(x not in (20,30,50) for x in topology_sizes):
        raise ValueError("topology sizes must be selected from 20, 30, 50")
    if not action_budgets or any(x not in (1,2,3) for x in action_budgets):
        raise ValueError("action budgets must be selected from 1, 2, 3")
    cohorts={}
    for size in topology_sizes:
        for seed in seeds:
            scenarios=build_scenarios(seed,episodes,size)
            by_budget={}
            for budget in action_budgets:
                rows=[evaluate_episode(s,size,budget) for s in scenarios]
                faults=[r for r in rows if r["fault"]]
                healthy=[r for r in rows if not r["fault"]]
                by_budget[str(budget)]={
                    "max_actions":budget,
                    "fault_recovery_rate":_rate(rows,"recovered"),
                    "top1_localization_accuracy":_rate(rows,"top1_hit"),
                    "top3_localization_accuracy":_rate(rows,"top3_hit"),
                    "mean_top3_root_recall":statistics.fmean(r["top3_root_recall"] for r in faults),
                    "healthy_false_intervention_rate":statistics.fmean(float(r["healthy_false_intervention"]) for r in healthy),
                    "mean_actions_per_fault":statistics.fmean(r["action_count"] for r in faults),
                    "partial_recovery_rate":statistics.fmean(float(r["recovered"] and r["action_count"] < len(r["hidden_roots_evaluator_only"])) for r in faults),
                    "episodes":rows,
                }
            cohorts[f"n{size}-s{seed}"]={
                "topology_size":size,"seed":seed,"scenario_count":episodes,
                "fault_scenarios":sum(bool(s.roots) for s in scenarios),
                "healthy_controls":sum(not s.roots for s in scenarios),
                "multi_root_scenarios":sum(len(s.roots)>1 for s in scenarios),
                "budgets":by_budget,
            }
    return {
        "benchmark":"AROS v0.10 structural intelligence evaluation",
        "evidence_class":"synthetic_simulator_only",
        "heldout_seeds":list(seeds),"topology_sizes":list(topology_sizes),
        "action_budgets":list(action_budgets),"scenario_count_per_cohort":episodes,
        "cohorts":cohorts,
        "limitations":[
            "Root localization is scored against evaluator-private synthetic root labels.",
            "Telemetry propagation and remediation effects are generated by the v0.5 simulator.",
            "The current v0.9 ranker is heuristic; scores are not calibrated probabilities.",
            "Recovery is a synthetic post-action SLO check, not real time-to-repair.",
            "No production telemetry, real MIG actuator, or production recovery is evaluated.",
            "No claim of causal superiority or statistical generalization is made.",
        ],
    }

def main():
    parser=argparse.ArgumentParser(description="AROS v0.10 held-out structural intelligence evaluation")
    parser.add_argument("--episodes",type=int,default=100)
    parser.add_argument("--heldout-seeds",type=int,nargs="+",default=[16127,17129,18131])
    parser.add_argument("--topology-sizes",type=int,nargs="+",choices=[20,30,50],default=[20,50])
    parser.add_argument("--action-budgets",type=int,nargs="+",choices=[1,2,3],default=[1,2,3])
    parser.add_argument("--output",default="artifacts/aros-v10-evaluation.json")
    args=parser.parse_args()
    report=run_v10(args.episodes,tuple(args.heldout_seeds),tuple(args.topology_sizes),tuple(args.action_budgets))
    path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2),encoding="utf-8")
    for key,cohort in report["cohorts"].items():
        print(key,"faults",cohort["fault_scenarios"],"healthy",cohort["healthy_controls"],
              "multi-root",cohort["multi_root_scenarios"])
        for budget,result in cohort["budgets"].items():
            print("budget",budget,"recovery",result["fault_recovery_rate"],
                  "top1",result["top1_localization_accuracy"],"top3",result["top3_localization_accuracy"],
                  "false-intervention",result["healthy_false_intervention_rate"])
    print("report:",path)

if __name__=="__main__": main()

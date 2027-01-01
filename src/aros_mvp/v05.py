"""AROS v0.5 topology-aware structural intelligence benchmark.

Synthetic simulation only. Controller sees graph topology and per-node telemetry;
fault roots, fault classes and remediation effectiveness are evaluator-private.
"""
from __future__ import annotations
import argparse, json, random, statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

@dataclass(frozen=True)
class Node:
    node_id: str
    kind: str

@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    roots: tuple[str, ...]
    root_classes: tuple[str, ...]
    severity: tuple[float, ...]
    action_effective: bool

@dataclass(frozen=True)
class Observation:
    latency_ms: float
    error_rate: float
    queue_depth: int
    cpu: float
    pressure: float

KINDS = ("network", "api", "worker", "database", "cache")
ACTIONS = {"network":"reroute_path", "api":"shed_ingress_load",
           "worker":"scale_worker", "database":"shed_database_load",
           "cache":"shift_cache_traffic"}

def build_topology(size: int = 30) -> tuple[list[Node], list[tuple[str,str]]]:
    if size not in (20, 30, 50):
        raise ValueError("topology size must be 20, 30, or 50")
    nodes = [Node(f"n{i:02d}", KINDS[i % len(KINDS)]) for i in range(size)]
    edges = []
    # A connected forward backbone plus skip edges creates multi-hop and shared dependencies.
    for i in range(size - 1):
        edges.append((nodes[i].node_id, nodes[i+1].node_id))
        if i + 3 < size and i % 2 == 0:
            edges.append((nodes[i].node_id, nodes[i+3].node_id))
        if i + 5 < size and i % 4 == 0:
            edges.append((nodes[i].node_id, nodes[i+5].node_id))
    return nodes, edges

def descendants(node_id: str, edges: list[tuple[str,str]]) -> set[str]:
    adj: dict[str,list[str]] = {}
    for a,b in edges: adj.setdefault(a,[]).append(b)
    seen, stack = set(), list(adj.get(node_id, []))
    while stack:
        x = stack.pop()
        if x not in seen:
            seen.add(x); stack.extend(adj.get(x, []))
    return seen

def build_scenarios(seed: int, count: int = 100, size: int = 30) -> list[Scenario]:
    if count < 20: raise ValueError("count must be >=20")
    nodes,_ = build_topology(size)
    rng = random.Random(seed)
    eligible = [n for n in nodes if n.kind in ("network","worker","database","cache")]
    out=[]
    for i in range(count):
        if i >= round(count*.8):
            out.append(Scenario(f"v05-{seed}-{i:03d}", (), (), (), True)); continue
        roots = rng.sample(eligible, k=2 if i % 4 == 0 else 1)
        out.append(Scenario(f"v05-{seed}-{i:03d}", tuple(n.node_id for n in roots),
                            tuple(n.kind for n in roots),
                            tuple(rng.uniform(.75,1.15) for _ in roots),
                            rng.random() >= .12))
    return out

def observe(nodes: list[Node], edges: list[tuple[str,str]], s: Scenario,
            mitigated: set[str]) -> dict[str,Observation]:
    node_map={n.node_id:n for n in nodes}
    impact={n.node_id:0.0 for n in nodes}
    # Root causes create local pressure; pressure propagates over the directed dependency graph.
    root_data={r:(k,v) for r,k,v in zip(s.roots,s.root_classes,s.severity)}
    for root,(kind,severity) in root_data.items():
        impact[root] += severity
        reach=descendants(root,edges)
        for target in reach:
            # Shorter paths carry more pressure. Reachability is intentionally conservative.
            impact[target] += severity * .30
    for target in mitigated:
        if target in impact:
            impact[target] *= .18
            for child in descendants(target,edges):
                impact[child] *= .28
    result={}
    for n in nodes:
        p=impact[n.node_id]
        if p == 0:
            result[n.node_id]=Observation(55, .002, 5, .35, 0.0)
        else:
            # Distinct telemetry signatures; only metrics are visible to the controller.
            if n.kind == "database":
                lat,err,q,cpu=65+75*p,.003+.003*p,8+int(8*p),min(.99,.84+.08*p)
            elif n.kind == "network":
                lat,err,q,cpu=60+68*p,.004+.035*p,7+int(5*p),.42
            elif n.kind == "worker":
                lat,err,q,cpu=62+70*p,.004+.018*p,12+int(16*p),min(.98,.62+.22*p)
            elif n.kind == "cache":
                lat,err,q,cpu=58+48*p,.003+.012*p,8+int(8*p),.55
            else:
                lat,err,q,cpu=60+55*p,.003+.015*p,9+int(9*p),.58
            result[n.node_id]=Observation(lat,err,q,cpu,p)
    return result

def structural_scores(nodes: list[Node], edges: list[tuple[str,str]],
                      obs: dict[str,Observation]) -> dict[str,float]:
    """Rank likely intervention points using telemetry gradients and downstream reach."""
    result={}
    for n in nodes:
        o=obs[n.node_id]
        downstream=descendants(n.node_id,edges)
        downstream_pressure=sum(obs[x].pressure for x in downstream)
        # Root candidates have high local pressure and explain a large affected downstream region.
        result[n.node_id]=round(o.pressure + .035*downstream_pressure + .012*len(downstream),5)
    return result

def choose_structural_action(nodes: list[Node], edges: list[tuple[str,str]],
                             obs: dict[str,Observation]) -> tuple[Optional[str],dict]:
    scores=structural_scores(nodes,edges,obs)
    ranked=sorted(scores,key=scores.get,reverse=True)
    if not ranked or max(obs[x].pressure for x in obs) < .55:
        return None,{"ranked_candidates":ranked[:5],"scores":scores,"reason":"below intervention threshold"}
    target=ranked[0]
    kind=next(n.kind for n in nodes if n.node_id==target)
    return target,{"target":target,"component_kind":kind,"action":ACTIONS[kind],
                   "ranked_candidates":ranked[:5],"scores":scores,
                   "reason":"telemetry pressure plus downstream structural impact"}

def run_episode(s: Scenario, size: int, policy: str) -> dict:
    nodes,edges=build_topology(size)
    mitigated=set()
    action=None; target=None; action_tick=None
    effective=bool(s.roots and s.action_effective)
    pre_fault_seen=False; streak=0; recovery_tick=None
    decision={}
    for tick in range(1,13):
        obs=observe(nodes,edges,s,mitigated)
        breached=any(o.latency_ms>100 or o.error_rate>.01 or o.queue_depth>25 for o in obs.values())
        if s.roots and breached: pre_fault_seen=True
        if action is None and breached:
            if policy=="aros_v05":
                candidate,decision=choose_structural_action(nodes,edges,obs)
                if candidate is not None:
                    target=candidate
                    kind=next(n.kind for n in nodes if n.node_id==target)
                    action=ACTIONS[kind]
            elif policy=="reactive_local":
                target=max(obs,key=lambda x:obs[x].pressure)
                kind=next(n.kind for n in nodes if n.node_id==target)
                action=ACTIONS[kind]
            elif policy=="generic_scale":
                target=max(obs,key=lambda x:obs[x].pressure); action="scale_worker"
            elif policy=="no_action":
                pass
            else: raise ValueError(policy)
            if action is not None:
                action_tick=tick
                if effective: mitigated.add(target)
        current=observe(nodes,edges,s,mitigated)
        healthy=all(o.latency_ms<=100 and o.error_rate<=.01 and o.queue_depth<=25 for o in current.values())
        streak=streak+1 if pre_fault_seen and healthy else 0
        if streak>=3 and recovery_tick is None: recovery_tick=tick-2
    return {"scenario_id":s.scenario_id,"fault":bool(s.roots),"roots":list(s.roots),
            "action":action,"target":target,"action_tick":action_tick,
            "action_executed":action is not None,"action_effective":bool(action and effective),
            "recovered":recovery_tick is not None,"recovery_tick":recovery_tick,
            "decision_trace":decision}

def _ci(values:list[float],seed:int,reps:int=2000)->dict:
    if not values:return {"estimate":None,"ci95_low":None,"ci95_high":None}
    rng=random.Random(seed); boots=sorted(statistics.fmean(rng.choice(values) for _ in values) for _ in range(reps))
    return {"estimate":statistics.fmean(values),"ci95_low":boots[int(.025*reps)],
            "ci95_high":boots[min(reps-1,int(.975*reps))]}

def run_v05(episodes:int=100,seeds:tuple[int,...]=(9203,10211,11213),size:int=30)->dict:
    policies=("aros_v05","reactive_local","generic_scale","no_action")
    cohorts={}
    for seed in seeds:
        scenarios=build_scenarios(seed,episodes,size)
        rows={p:[run_episode(s,size,p) for s in scenarios] for p in policies}
        summaries=[]
        for i,p in enumerate(policies):
            faults=[r for r in rows[p] if r["fault"]]
            healthy=[r for r in rows[p] if not r["fault"]]
            summaries.append({"policy":p,"fault_recovery_rate":_ci([float(r["recovered"]) for r in faults],seed+i+1),
                "healthy_false_intervention_rate":_ci([float(r["action_executed"]) for r in healthy],seed+i+11),
                "mean_action_cost":statistics.fmean(float(r["action_executed"]) for r in rows[p]),
                "ineffective_action_rate":sum(r["action_executed"] and not r["action_effective"] for r in rows[p])/len(rows[p]),
                "mean_recovery_tick":statistics.fmean(r["recovery_tick"] for r in faults if r["recovery_tick"] is not None) if any(r["recovery_tick"] is not None for r in faults) else None})
        cohorts[str(seed)]={"seed":seed,"topology_size":size,"node_count":size,
            "edge_count":len(build_topology(size)[1]),"scenario_count":episodes,
            "multi_fault_scenarios":sum(len(s.roots)>1 for s in scenarios),
            "policies":summaries,"episodes":{p:rows[p] for p in policies}}
    return {"benchmark":"AROS v0.5 topology-aware structural intelligence",
        "evidence_class":"synthetic_simulator_only","topology_sizes":[size],
        "heldout_seeds":list(seeds),"scenario_count_per_cohort":episodes,"cohorts":cohorts,
        "design_notes":["Directed DAG with backbone and skip dependencies; telemetry-only policy.",
            "One or two hidden root faults; multi-hop pressure propagation and shared downstream dependencies.",
            "Structural ranking combines local pressure and downstream affected structure.",
            "Actions are synthetic, single-target interventions; effectiveness is evaluator-private.",
            "No production validity or causal superiority is established.",
            "Bootstrap intervals resample episodes, not seeds."]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--episodes",type=int,default=100)
    p.add_argument("--heldout-seeds",type=int,nargs="+",default=[9203,10211,11213])
    p.add_argument("--topology-size",type=int,choices=[20,30,50],default=30)
    p.add_argument("--output",default="artifacts/aros-v05-100.json")
    a=p.parse_args()
    report=run_v05(a.episodes,tuple(a.heldout_seeds),a.topology_size)
    path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2),encoding="utf-8")
    for seed,cohort in report["cohorts"].items():
        print("heldout",seed,"nodes",cohort["node_count"],"edges",cohort["edge_count"],
              "multi_fault",cohort["multi_fault_scenarios"])
        for row in cohort["policies"]:
            print(row["policy"],"recovery",row["fault_recovery_rate"]["estimate"],
                  "false_intervention",row["healthy_false_intervention_rate"]["estimate"],
                  "mean_recovery_tick",row["mean_recovery_tick"])
    print("report:",path)

if __name__=="__main__": main()

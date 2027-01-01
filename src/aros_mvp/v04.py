"""AROS v0.4 fault-aware structural intervention benchmark.

Synthetic evidence only. The policy receives telemetry features, never Scenario.fault_type
or Scenario.action_effective. The evaluator uses those private fields only after execution.
"""
from __future__ import annotations
import argparse, json, random, statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

FAULTS = ("cascading_dependency", "database_saturation", "partial_network_degradation")
ACTIONS = {
    "worker_scale_out": "scale_worker_one_replica",
    "database_load_shed": "shed_database_concurrency",
    "network_reroute": "reroute_away_from_degraded_path",
}
SLO_LATENCY, SLO_ERROR, SLO_QUEUE = 100.0, 0.01, 25

@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    fault_type: Optional[str]
    severity: float
    action_effective: bool
    onset: int = 5

@dataclass(frozen=True)
class Telemetry:
    tick: int
    latency_ms: float
    error_rate: float
    queue_depth: int
    cpu_utilization: float

def build_cohort(seed: int, count: int = 100) -> list[Scenario]:
    if count < 20:
        raise ValueError("count must be >=20")
    rng = random.Random(seed)
    fault_n = round(count * .8)
    kinds = [FAULTS[i % len(FAULTS)] for i in range(fault_n)]
    rng.shuffle(kinds)
    return [Scenario(f"v04-{seed}-{i:03d}", kinds[i] if i < fault_n else None,
                     rng.uniform(.85, 1.25) if i < fault_n else rng.uniform(0, .12),
                     rng.random() >= .12 if i < fault_n else True)
            for i in range(count)]

def raw_telemetry(s: Scenario, tick: int) -> Telemetry:
    if s.fault_type is None:
        return Telemetry(tick, 58 + tick % 4 * 3, .002, 5 + tick % 7, .42)
    if tick < s.onset:
        return Telemetry(tick, 58 + tick % 4 * 3, .002, 5 + tick % 7, .42)
    age = tick - s.onset
    if s.fault_type == "cascading_dependency":
        latency, error, queue, cpu = 78 + age*48, .004 + age*.018, 20 + age*17, .74 + age*.055
    elif s.fault_type == "database_saturation":
        latency, error, queue, cpu = 90 + age*54, .003 + age*.012, 28 + age*14, .88 + age*.018
    else:
        latency, error, queue, cpu = 72 + age*35, .008 + age*.022, 12 + age*9, .42 + age*.012
    return Telemetry(tick, latency*s.severity, min(.5, error*s.severity),
                     int(queue*s.severity), min(.99, cpu))

def classify_fault(t: Telemetry) -> tuple[str, float]:
    """Telemetry-only classifier; explicit, inspectable feature rules."""
    if t.cpu_utilization >= .84 and t.error_rate < .04:
        return "database_saturation", .90
    if t.cpu_utilization < .70 and t.error_rate >= .018:
        return "partial_network_degradation", .90
    if t.queue_depth >= 25 and t.latency_ms >= 100:
        return "cascading_dependency", .82
    return "uncertain", .35

def counterfactual_scores(t: Telemetry, fault: str) -> dict[str, float]:
    """Expected normalized benefit minus fixed action risk/cost; not ground truth."""
    benefit = {
        "cascading_dependency": {"worker_scale_out": .82, "database_load_shed": .30, "network_reroute": .12},
        "database_saturation": {"worker_scale_out": .18, "database_load_shed": .88, "network_reroute": .10},
        "partial_network_degradation": {"worker_scale_out": .08, "database_load_shed": .12, "network_reroute": .86},
        "uncertain": {"worker_scale_out": .10, "database_load_shed": .10, "network_reroute": .10},
    }[fault]
    pressure = min(1.0, max(0.0, (t.latency_ms - 100)/180))
    return {name: round(value * (.5 + .5*pressure) - .08, 4) for name, value in benefit.items()}

def choose_action(t: Telemetry) -> tuple[Optional[str], dict]:
    fault, confidence = classify_fault(t)
    scores = counterfactual_scores(t, fault)
    best = max(scores, key=scores.get)
    # Fail closed when classification is uncertain or the service is still within SLO.
    breached = t.latency_ms > SLO_LATENCY or t.error_rate > SLO_ERROR or t.queue_depth > SLO_QUEUE
    if confidence < .8 or not breached:
        return None, {"fault_hypothesis": fault, "confidence": confidence, "scores": scores}
    return best, {"fault_hypothesis": fault, "confidence": confidence, "scores": scores}

def apply_action(t: Telemetry, action: str, effective: bool) -> Telemetry:
    if not effective:
        return t
    if action == "worker_scale_out":
        return Telemetry(t.tick, min(85, max(45, t.latency_ms*.18)), min(.009, max(.001, t.error_rate*.05)),
                         min(20, max(3, int(t.queue_depth*.08))), max(.35, t.cpu_utilization*.72))
    if action == "database_load_shed":
        return Telemetry(t.tick, min(85, max(45, t.latency_ms*.18)), min(.009, max(.001, t.error_rate*.05)),
                         min(20, max(3, int(t.queue_depth*.08))), max(.35, t.cpu_utilization*.78))
    if action == "network_reroute":
        return Telemetry(t.tick, min(85, max(45, t.latency_ms*.20)), min(.009, max(.001, t.error_rate*.05)),
                         min(20, max(3, int(t.queue_depth*.20))), t.cpu_utilization)
    raise ValueError(f"action outside policy envelope: {action}")

def baseline_action(t: Telemetry, policy: str) -> Optional[str]:
    if policy == "no_action":
        return None
    if policy == "tuned_predictive":
        trigger = t.latency_ms >= 105 and t.error_rate >= .008 and t.queue_depth >= 28
    elif policy == "tuned_reactive":
        trigger = t.latency_ms >= 180 and t.error_rate >= .02 and t.queue_depth >= 45
    else:
        raise ValueError(policy)
    return "worker_scale_out" if trigger else None

def run_episode(s: Scenario, policy: str) -> dict:
    action = None
    action_tick = None
    action_effective = False
    recovered_at = None
    degraded_seen = False
    streak = 0
    trace = []
    decision = {}
    for tick in range(1, 16):
        t = raw_telemetry(s, tick)
        pre_action_degraded = (t.latency_ms > SLO_LATENCY or t.error_rate > SLO_ERROR or t.queue_depth > SLO_QUEUE)
        if action is not None and action_effective:
            t = apply_action(t, action, True)
        if action is None:
            if policy == "aros_v04":
                selected, decision = choose_action(t)
            else:
                selected = baseline_action(t, policy)
            if selected is not None:
                action, action_tick, action_effective = selected, tick, s.action_effective
                # Apply the action to the current observed state; evaluator receipt is separate.
                t = apply_action(t, action, action_effective)
        degraded = t.latency_ms > SLO_LATENCY or t.error_rate > SLO_ERROR or t.queue_depth > SLO_QUEUE
        if s.fault_type is not None and tick >= s.onset and pre_action_degraded:
            degraded_seen = True
        healthy = t.latency_ms <= SLO_LATENCY and t.error_rate <= SLO_ERROR and t.queue_depth <= SLO_QUEUE
        streak = streak + 1 if healthy and degraded_seen else 0
        if degraded_seen and streak >= 3 and recovered_at is None:
            recovered_at = tick - 2
        trace.append({"tick": tick, "latency_ms": round(t.latency_ms, 2),
                      "error_rate": round(t.error_rate, 4), "queue_depth": t.queue_depth,
                      "cpu_utilization": round(t.cpu_utilization, 3)})
    return {"scenario_id": s.scenario_id, "fault_type": s.fault_type,
            "fault": s.fault_type is not None, "action": action,
            "action_tick": action_tick, "action_executed": action is not None,
            "action_effective": bool(action and action_effective),
            "recovered": recovered_at is not None, "recovery_tick": recovered_at,
            "stable_three_ticks": recovered_at is not None,
            "action_cost": 1.0 if action else 0.0, "decision_trace": decision,
            "telemetry_trace": trace}

def _ci(values: list[float], seed: int, reps: int = 2000) -> dict:
    if not values:
        return {"estimate": None, "ci95_low": None, "ci95_high": None}
    rng = random.Random(seed)
    boots = sorted(statistics.fmean(rng.choice(values) for _ in values) for _ in range(reps))
    return {"estimate": statistics.fmean(values), "ci95_low": boots[int(.025*reps)],
            "ci95_high": boots[min(reps-1, int(.975*reps))]}

def summarize(rows: list[dict], policy: str, seed: int) -> dict:
    faults = [r for r in rows if r["fault"]]
    healthy = [r for r in rows if not r["fault"]]
    return {"policy": policy, "episodes": len(rows), "fault_episodes": len(faults),
            "healthy_controls": len(healthy),
            "fault_recovery_rate": _ci([float(r["recovered"]) for r in faults], seed+1),
            "healthy_false_intervention_rate": _ci([float(r["action"] is not None) for r in healthy], seed+2),
            "mean_action_cost": _ci([r["action_cost"] for r in rows], seed+3),
            "failed_action_rate": sum(r["action"] is not None and not r["action_effective"] for r in rows)/max(1,len(rows)),
            "fault_type_recovery": {kind: sum(r["recovered"] for r in faults if r["fault_type"] == kind)/
                                    max(1, sum(r["fault_type"] == kind for r in faults))
                                    for kind in FAULTS}}

def run_v04(episodes: int = 100, seeds: tuple[int, ...] = (6101, 7103, 8107)) -> dict:
    policies = ("aros_v04", "tuned_predictive", "tuned_reactive", "no_action")
    cohorts = {}
    for seed in seeds:
        scenarios = build_cohort(seed, episodes)
        rows = {p: [run_episode(s, p) for s in scenarios] for p in policies}
        cohorts[str(seed)] = {"seed": seed, "scenario_count": episodes,
                              "fault_counts": {k: sum(s.fault_type == k for s in scenarios) for k in FAULTS},
                              "policies": [summarize(rows[p], p, seed+i*101) for i,p in enumerate(policies)],
                              "episodes": [r for p in policies for r in rows[p]]}
    return {"benchmark": "AROS v0.4 fault-aware structural intervention",
            "evidence_class": "synthetic_simulator_only", "heldout_seeds": list(seeds),
            "scenario_count_per_cohort": episodes, "cohorts": cohorts,
            "design_notes": ["Policy sees telemetry only; fault labels and action effectiveness are evaluator-private.",
                             "Three distinct simulated action effects are used.",
                             "Counterfactual scores are transparent heuristic estimates, not learned causal effects.",
                             "Baseline policies retain generic worker scale-out behavior.",
                             "Bootstrap intervals resample episodes and do not model seed clustering.",
                             "No production or external validity is claimed."]}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--episodes", type=int, default=100)
    p.add_argument("--heldout-seeds", type=int, nargs="+", default=[6101,7103,8107])
    p.add_argument("--output", default="artifacts/aros-v04-100.json")
    a = p.parse_args()
    report = run_v04(a.episodes, tuple(a.heldout_seeds))
    path = Path(a.output); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for seed, cohort in report["cohorts"].items():
        print("heldout", seed)
        for row in cohort["policies"]:
            print(row["policy"], "recovery", row["fault_recovery_rate"]["estimate"],
                  "false_intervention", row["healthy_false_intervention_rate"]["estimate"],
                  "fault_types", row["fault_type_recovery"])
    print("report:", path)

if __name__ == "__main__":
    main()

"""AROS v0.11 adversarial observation and topology evaluation.

Synthetic benchmark only. Controller receives perturbed telemetry and public graph
structure. Root labels and remediation effectiveness remain evaluator-private.
"""
from __future__ import annotations
import argparse, json, random, statistics
from pathlib import Path
from .v05 import build_topology, build_scenarios, observe
from .core import NodeSignal, rank_root_causes

def _topology(size: int, family: str):
    nodes, edges = build_topology(size)
    if family == "backbone":
        return nodes, edges
    # Deterministic DAG rewiring: preserve acyclicity while changing dependency shape.
    out = set(edges)
    if family == "layered":
        out = set()
        for i in range(size):
            for jump in (2, 4, 7):
                j = i + jump
                if j < size and (i * 7 + j) % 3 != 0:
                    out.add((nodes[i].node_id, nodes[j].node_id))
        for i in range(size - 1):
            out.add((nodes[i].node_id, nodes[i + 1].node_id))
    elif family == "hub":
        out = {(nodes[i].node_id, nodes[i + 1].node_id) for i in range(size - 1)}
        hubs = list(range(2, size, max(3, size // 8)))
        for h in hubs:
            for j in range(h + 1, size):
                if (h + j) % 3 == 0:
                    out.add((nodes[h].node_id, nodes[j].node_id))
    else:
        raise ValueError("unknown topology family")
    return nodes, sorted(out)

def _perturb(nodes, edges, scenario, seed, noise, missing, delay, confounding):
    """Return telemetry-only observations; no scenario labels enter this function."""
    truth = observe(nodes, edges, scenario, set())
    rng = random.Random(seed)
    raw = {}
    for n in nodes:
        o = truth[n.node_id]
        p = o.pressure
        # Attenuate the distinctive local root signature; symptoms remain correlated.
        p = min(1.5, .42 * p + .58 * (sum(truth[x].pressure for a, x in edges if a == n.node_id) / max(1, sum(1 for a, _ in edges if a == n.node_id))))
        if confounding and rng.random() < .16:
            p += rng.uniform(.22, .48)
        p = max(0.0, p + rng.gauss(0, noise))
        raw[n.node_id] = [p, max(0.0, o.latency_ms + rng.gauss(0, noise * 55)),
                          max(0.0, o.error_rate + rng.gauss(0, noise * .025)),
                          max(0, int(round(o.queue_depth + rng.gauss(0, noise * 18))))]
    # Missing samples are imputed with neutral baseline; delayed samples are stale/noisy.
    for n in nodes:
        if rng.random() < missing:
            raw[n.node_id] = [.05, 60.0, .002, 5]
        elif rng.random() < delay:
            raw[n.node_id][0] *= .65
            raw[n.node_id][1] = 60 + .65 * (raw[n.node_id][1] - 60)
    return [NodeSignal(n.node_id, n.kind, *raw[n.node_id]) for n in nodes]

def _recover(nodes, edges, scenario, selected):
    # Evaluator-private intervention effect; only true selected roots are mitigated.
    roots_hit = set(selected).intersection(scenario.roots)
    mitigated = roots_hit if scenario.action_effective else set()
    after = observe(nodes, edges, scenario, mitigated)
    healthy = all(o.latency_ms <= 100 and o.error_rate <= .01 and o.queue_depth <= 25 for o in after.values())
    return bool(healthy), len(roots_hit)

def evaluate_episode(scenario, size, family, budget, seed, noise=.16,
                     missing=.10, delay=.10, confounding=True):
    nodes, edges = _topology(size, family)
    signals = _perturb(nodes, edges, scenario, seed, noise, missing, delay, confounding)
    ranked = rank_root_causes(signals, edges, top_k=len(nodes))
    ranking = [x["node_id"] for x in ranked]
    # Candidate threshold uses only observed telemetry.
    selected = [x.node_id for x in sorted(signals, key=lambda x: (-x.pressure, x.node_id))
                if x.pressure >= .55][:budget]
    pressure_by_id = {x.node_id: x.pressure for x in signals}
    structural = [node_id for node_id in ranking if pressure_by_id[node_id] >= .55][:budget]
    reactive = selected
    truth = set(scenario.roots)
    healthy_truth = not truth
    structural_hit = len(set(structural) & truth)
    reactive_hit = len(set(reactive) & truth)
    s_ok, s_hits = _recover(nodes, edges, scenario, structural)
    r_ok, r_hits = _recover(nodes, edges, scenario, reactive)
    return {
        "scenario_id": scenario.scenario_id, "fault": bool(truth),
        "structural_top1_hit": bool(truth.intersection(ranking[:1])) if truth else None,
        "structural_top3_recall": len(truth.intersection(ranking[:3])) / len(truth) if truth else None,
        "structural_selected": structural, "reactive_selected": reactive,
        "structural_root_hits": structural_hit, "reactive_root_hits": reactive_hit,
        "structural_recovered": s_ok, "reactive_recovered": r_ok,
        "no_action_recovered": _recover(nodes, edges, scenario, [])[0],
        "healthy_false_intervention": bool(healthy_truth and structural),
        "action_effective": bool(scenario.action_effective),
        "evidence_class": "synthetic_simulator_only"
    }

def _mean(rows, key):
    vals = [float(x[key]) for x in rows if x["fault"]]
    return statistics.fmean(vals) if vals else None

def run_v11(episodes=100, seeds=(19139, 20143, 21149), sizes=(20, 50),
            families=("layered", "hub"), budgets=(1, 2), noise=.16,
            missing=.10, delay=.10, confounding=True):
    if episodes < 20: raise ValueError("episodes must be >=20")
    if any(x not in (20, 30, 50) for x in sizes): raise ValueError("invalid topology size")
    if any(x not in (1, 2, 3) for x in budgets): raise ValueError("invalid action budget")
    if any(x not in ("layered", "hub", "backbone") for x in families): raise ValueError("invalid topology family")
    cohorts = {}
    for size in sizes:
        for family in families:
            for seed in seeds:
                scenarios = build_scenarios(seed, episodes, size)
                for budget in budgets:
                    rows = [evaluate_episode(s, size, family, budget,
                            seed * 100000 + i, noise, missing, delay, confounding)
                            for i, s in enumerate(scenarios)]
                    faults = [x for x in rows if x["fault"]]
                    healthy = [x for x in rows if not x["fault"]]
                    key = f"{family}-n{size}-s{seed}-b{budget}"
                    cohorts[key] = {
                        "family": family, "topology_size": size, "seed": seed,
                        "budget": budget, "scenario_count": episodes,
                        "fault_count": len(faults), "healthy_count": len(healthy),
                        "structural_recovery_rate": _mean(rows, "structural_recovered"),
                        "reactive_recovery_rate": _mean(rows, "reactive_recovered"),
                        "no_action_recovery_rate": _mean(rows, "no_action_recovered"),
                        "structural_top1_accuracy": _mean(rows, "structural_top1_hit"),
                        "structural_top3_root_recall": _mean(rows, "structural_top3_recall"),
                        "healthy_false_intervention_rate": statistics.fmean(float(x["healthy_false_intervention"]) for x in healthy),
                        "mean_structural_root_hits": _mean(rows, "structural_root_hits"),
                        "mean_reactive_root_hits": _mean(rows, "reactive_root_hits"),
                        "episodes": rows
                    }
    return {
        "benchmark": "AROS v0.11 adversarial observation and topology evaluation",
        "evidence_class": "synthetic_simulator_only",
        "heldout_seeds": list(seeds), "topology_sizes": list(sizes),
        "topology_families": list(families), "action_budgets": list(budgets),
        "observation_model": {"root_signature_attenuation": .42,
            "noise_sigma_pressure": noise, "missing_rate": missing,
            "delay_rate": delay, "confounding_enabled": confounding},
        "cohorts": cohorts,
        "limitations": [
            "All telemetry corruption and topology families are synthetic.",
            "The v0.9 deterministic ranker is unchanged and is not a calibrated probability model.",
            "Intervention effects are evaluator-side synthetic assumptions.",
            "The evaluator uses hidden root labels only after candidate selection.",
            "No production telemetry, real actuator, causal guarantee, or production recovery is tested."
        ]
    }

def main():
    p = argparse.ArgumentParser(description="AROS v0.11 adversarial held-out evaluation")
    p.add_argument("--episodes", type=int, default=100)
    p.add_argument("--heldout-seeds", type=int, nargs="+", default=[19139, 20143, 21149])
    p.add_argument("--topology-sizes", type=int, nargs="+", choices=[20,30,50], default=[20,50])
    p.add_argument("--topology-families", nargs="+", choices=["layered","hub","backbone"], default=["layered","hub"])
    p.add_argument("--action-budgets", type=int, nargs="+", choices=[1,2,3], default=[1,2])
    p.add_argument("--noise", type=float, default=.16)
    p.add_argument("--missing", type=float, default=.10)
    p.add_argument("--delay", type=float, default=.10)
    p.add_argument("--no-confounding", action="store_true")
    p.add_argument("--output", default="artifacts/aros-v11-evaluation.json")
    a = p.parse_args()
    report = run_v11(a.episodes, tuple(a.heldout_seeds), tuple(a.topology_sizes),
        tuple(a.topology_families), tuple(a.action_budgets), a.noise, a.missing,
        a.delay, not a.no_confounding)
    path = Path(a.output); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for key, row in report["cohorts"].items():
        print(key, "structural", row["structural_recovery_rate"],
              "reactive", row["reactive_recovery_rate"], "top1", row["structural_top1_accuracy"],
              "false-intervention", row["healthy_false_intervention_rate"])
    print("report:", path)

if __name__ == "__main__":
    main()

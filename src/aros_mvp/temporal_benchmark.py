"""Multi-step benchmark for the temporal intervention gate. Synthetic evidence only.

Policies are tuned on calibration seeds under one shared false-intervention limit,
then frozen and scored on held-out seeds. Every episode has a healthy twin that
shares its noise. Root labels are used only for tuning and scoring.
"""
from __future__ import annotations
import argparse, json, math
from dataclasses import asdict, dataclass
from pathlib import Path
import numpy as np
from .temporal_gate import GateConfig, apply_persistence, deviations
from .v05 import build_scenarios, descendants, observe
from .v11 import _topology

STEPS, WARMUP, ONSET_RANGE = 65, 30, (35, 45)
CALIBRATION_SEEDS, HELDOUT_SEEDS = (31013, 32027, 33037), (41011, 42013, 43019)
CALIBRATION_LIMIT = .03   # stricter than the 5% target, leaving room for sampling error
TARGET = .05
THRESHOLDS = tuple(round(.10 + .05 * i, 2) for i in range(29))
PERSISTENCE = ((2, 3), (3, 4), (4, 5), (5, 6), (6, 8), (8, 10), (10, 12))
FAMILIES = {"raised_threshold": (False, ((1, 1),)), "persistence_only": (False, PERSISTENCE),
            "baseline_only": (True, ((1, 1),)), "baseline_and_persistence": (True, PERSISTENCE)}

@dataclass(frozen=True)
class World:
    """Observation model. Noise, missing, delay and confounder size follow v0.11."""
    noise: float = .16
    autocorrelation: float = .6
    missing: float = .10
    delay: float = .10
    confounder_share: float = .16
    confounder_mean_steps: float = 3.0
    max_ramp: int = 5

def _reach(nodes, edges):
    index = {n.node_id: i for i, n in enumerate(nodes)}
    matrix = np.zeros((len(nodes), len(nodes)))
    for n in nodes:
        for d in descendants(n.node_id, edges): matrix[index[n.node_id], index[d]] = 1
    return matrix

def rank_scores(pressure, reach):
    """Vectorised v0.9 rank score, checked against rank_root_causes in the tests."""
    affected = pressure > .25
    return pressure + .08 * ((pressure * affected) @ reach.T) + .015 * (affected @ reach.T)

def simulate(seed, episodes, size, family, world=World()):
    """Return fault series, healthy twins [episode,time,node], onsets, roots, reach."""
    nodes, edges = _topology(size, family)
    rng = np.random.default_rng([seed, size, sum(map(ord, family))])
    scenarios = [s for s in build_scenarios(seed, math.ceil(episodes / .8) + 20, size) if s.roots][:episodes]
    children = np.zeros((size, size)); index = {n.node_id: i for i, n in enumerate(nodes)}
    for a, b in edges: children[index[a], index[b]] = 1
    children /= np.maximum(children.sum(1, keepdims=True), 1)
    shape = (episodes, STEPS, size)
    # Normal operating level differs by service; one in ten normally runs hot.
    usual = np.where(rng.random((episodes, 1, size)) < .1, rng.uniform(.35, .55, (episodes, 1, size)), rng.uniform(.0, .25, (episodes, 1, size)))
    load = rng.uniform(0, .1, (episodes, 1, 1)) * np.sin(2 * np.pi * (np.arange(STEPS)[None, :, None] / rng.uniform(20, 60, (episodes, 1, 1)) + rng.random((episodes, 1, 1))))
    noise = rng.normal(0, world.noise, shape); rho = world.autocorrelation
    for t in range(1, STEPS): noise[:, t] = rho * noise[:, t - 1] + math.sqrt(1 - rho ** 2) * noise[:, t]
    # Benign symptoms that persist for several steps, at the v0.11 prevalence and size.
    bumps, active, size_now = np.zeros(shape), rng.random((episodes, size)) < world.confounder_share, rng.uniform(.22, .48, (episodes, size))
    stop = 1 / world.confounder_mean_steps; start = stop * world.confounder_share / (1 - world.confounder_share)
    for t in range(STEPS):
        draw = rng.random((episodes, size)); begin = ~active & (draw < start)
        size_now = np.where(begin, rng.uniform(.22, .48, (episodes, size)), size_now)
        active = np.where(active, draw >= stop, begin); bumps[:, t] = active * size_now
    onset, ramp = rng.integers(*ONSET_RANGE, episodes), rng.integers(1, world.max_ramp + 1, episodes)
    impact, roots = np.zeros((episodes, size)), np.zeros((episodes, size), bool)
    for e, s in enumerate(scenarios):
        truth = observe(nodes, edges, s, set()); p = np.array([truth[n.node_id].pressure for n in nodes])
        impact[e] = .42 * p + .58 * (children @ p); roots[e] = [n.node_id in s.roots for n in nodes]
    progress = np.clip((np.arange(STEPS)[None] - onset[:, None] + 1) / ramp[:, None], 0, 1)
    lost, late = rng.random(shape) < world.missing, rng.random(shape) < world.delay
    def view(signal):
        x = np.clip(signal, 0, 1.5); stale = x.copy(); stale[:, 1:] = np.where(late[:, 1:], x[:, :-1], x[:, 1:])
        return np.where(lost, np.nan, stale)
    calm = usual + load + noise + bumps
    return view(calm + impact[:, None] * progress[..., None]), view(calm), onset, roots, _reach(nodes, edges)

def first_action(deviation, config, reach):
    """First step with a gated resource, and the highest-ranked gated resource then."""
    triggered, level = apply_persistence(deviation, config); triggered[:, :WARMUP] = False
    any_step = triggered.any(-1); acted = any_step.any(-1); step = np.where(acted, any_step.argmax(-1), -1)
    row = np.arange(len(step)); ranked = np.where(triggered[row, step], rank_scores(level[row, step], reach), -np.inf)
    return step, ranked.argmax(-1)

def score(cohorts, config):
    """cohorts: (fault deviations, healthy deviations, onset, roots, reach) tuples."""
    false, early, detected, correct, delay = [], [], [], [], []
    for faulty, healthy, onset, roots, reach in cohorts:
        false.append(first_action(healthy, config, reach)[0] >= 0)
        step, node = first_action(faulty, config, reach); hit = step >= onset
        early.append((step >= 0) & ~hit); detected.append(hit)
        correct.append(hit & roots[np.arange(len(step)), node]); delay.append((step - onset)[hit])
    def rate(parts):
        x = np.concatenate(parts); n, p, z = len(x), float(x.mean()), 1.96
        mid, half = (p + z*z/(2*n)) / (1 + z*z/n), z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / (1 + z*z/n)
        return {"rate": p, "ci95": [max(0., mid - half), min(1., mid + half)], "n": n}
    delays = np.concatenate(delay)
    return {"false_intervention": rate(false), "acted_before_fault": rate(early), "fault_detected": rate(detected),
            "correct_root_first": rate(correct), "median_delay_steps": float(np.median(delays)) if len(delays) else None}

def load(seeds, episodes, sizes, families, world=World()):
    return [simulate(s, episodes, n, f, world) for s in seeds for n in sizes for f in families]

def _prepare(raw, use_baseline):
    c = GateConfig(0., use_baseline=use_baseline)
    return [(deviations(a, c), deviations(b, c), *rest) for a, b, *rest in raw]

def tune(raw):
    """Most correct first actions, subject to the shared calibration limit."""
    chosen = {}
    for name, (use_baseline, options) in FAMILIES.items():
        data, best = _prepare(raw, use_baseline), None
        for required, window in options:
            for threshold in THRESHOLDS:
                config = GateConfig(threshold, required, window, use_baseline); r = score(data, config)
                if r["false_intervention"]["rate"] > CALIBRATION_LIMIT: continue
                key = (r["correct_root_first"]["rate"], r["fault_detected"]["rate"])
                if best is None or key > best[0]: best = (key, config, r)
        if best is None: raise ValueError(f"no {name} setting meets the calibration limit")
        chosen[name] = (best[1], best[2])
    return chosen

def evaluate(raw, configs):
    data = {b: _prepare(raw, b) for b in {c.use_baseline for c in configs.values()}}
    return {name: score(data[c.use_baseline], c) for name, c in configs.items()}

STRESS = {"longer_false_symptoms": World(confounder_mean_steps=10), "slower_noise": World(autocorrelation=.9),
          "slow_onset_faults": World(max_ramp=20), "more_missing_data": World(missing=.3)}

def run(episodes=100, sizes=(20, 50), families=("layered", "hub"), heldout=True):
    tuned = tune(load(CALIBRATION_SEEDS, episodes, sizes, families))
    configs = {"v011_rule": GateConfig(.55, use_baseline=False), **{k: v[0] for k, v in tuned.items()}}
    report = {"benchmark": "AROS temporal intervention gate", "evidence_class": "synthetic_simulator_only",
        "calibration_seeds": list(CALIBRATION_SEEDS), "calibration_limit": CALIBRATION_LIMIT, "target": TARGET,
        "episodes_per_cohort": episodes, "scored_steps": STEPS - WARMUP,
        "configs": {k: asdict(c) for k, c in configs.items()}, "calibration": {k: v[1] for k, v in tuned.items()}}
    if heldout:
        report["heldout_seeds"] = list(HELDOUT_SEEDS)
        report["heldout"] = evaluate(load(HELDOUT_SEEDS, episodes, sizes, families), configs)
        report["heldout_by_size"] = {str(n): evaluate(load(HELDOUT_SEEDS, episodes, (n,), families), configs) for n in sizes}
        report["unseen_topology"] = evaluate(load(HELDOUT_SEEDS, episodes, sizes, ("backbone",)), configs)
        report["stress"] = {k: evaluate(load(HELDOUT_SEEDS, episodes, sizes, families, w), configs) for k, w in STRESS.items()}
    return report

def _print(title, rows):
    print(title)
    for name, r in rows.items():
        print(f"  {name:26s} false {r['false_intervention']['rate']:.3f}  early {r['acted_before_fault']['rate']:.3f}  detected {r['fault_detected']['rate']:.3f}  correct {r['correct_root_first']['rate']:.3f}  delay {r['median_delay_steps']}")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--episodes", type=int, default=100); p.add_argument("--calibration-only", action="store_true")
    p.add_argument("--output", default="artifacts/aros-temporal-gate.json"); a = p.parse_args()
    report = run(a.episodes, heldout=not a.calibration_only)
    path = Path(a.output); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for k, c in report["configs"].items(): print(k, c)
    _print("calibration", report["calibration"])
    if "heldout" in report:
        _print("heldout", report["heldout"]); _print("unseen_topology", report["unseen_topology"])
        for group in ("heldout_by_size", "stress"):
            for k, rows in report[group].items(): _print(k, rows)

if __name__ == "__main__": main()

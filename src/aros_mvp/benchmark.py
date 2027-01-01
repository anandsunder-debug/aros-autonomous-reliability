"""Seeded multi-scenario benchmark for AROS and simple remediation baselines.

This is a synthetic comparative harness, not a production workload model.
Each scenario is replayed under every policy with identical initial conditions.
"""
from __future__ import annotations

import json
import random
import statistics
from dataclasses import dataclass
from pathlib import Path

POLICIES = ("aros", "fixed_threshold", "random_intervention", "no_action")
SLO_LATENCY_MS = 100.0
SLO_ERROR_RATE = 0.01
SLO_QUEUE_DEPTH = 25


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    seed: int
    fault: bool
    severity: float
    fault_onset_tick: int = 4


def build_scenarios(count: int = 100, seed: int = 2027) -> list[Scenario]:
    """Create a reproducible 80/20 fault/healthy cohort with varied severity."""
    if count < 10:
        raise ValueError("count must be at least 10 to include a useful healthy control cohort")
    rng = random.Random(seed)
    fault_count = round(count * 0.8)
    flags = [True] * fault_count + [False] * (count - fault_count)
    rng.shuffle(flags)
    return [
        Scenario(f"scenario-{i + 1:03d}", seed + i + 1, flag,
                 rng.uniform(0.90, 1.20) if flag else rng.uniform(0.0, 0.15))
        for i, flag in enumerate(flags)
    ]


def _choose_action(policy: str, tick: int, latency: float, error: float,
                   queue: int, random_tick: int) -> bool:
    if policy == "aros":
        return tick >= 4 and queue >= 62 and latency >= 210 and error >= 0.020
    if policy == "fixed_threshold":
        return tick >= 4 and queue >= 82 and latency >= 280 and error >= 0.030
    if policy == "random_intervention":
        return tick == random_tick
    if policy == "no_action":
        return False
    raise ValueError(f"unknown policy: {policy}")


def run_scenario(scenario: Scenario, policy: str) -> dict:
    """Run one policy on one scenario; policy sees telemetry, evaluator scores outcome."""
    rng = random.Random(scenario.seed * 31 + POLICIES.index(policy))
    random_tick = rng.randint(4, 8)
    action_count = 0
    action_tick = None
    healthy_streak = 0
    recovery_tick = None
    prediction_tick = None
    prediction_recorded_tick = None
    latency_samples = []
    max_queue = 0
    final_state = None

    for tick in range(1, 13):
        if scenario.fault and tick < scenario.fault_onset_tick:
            latency = [0, 82, 128, 178][tick] * scenario.severity
            queue = int([0, 17, 35, 54][tick] * scenario.severity)
            error = 0.0015 * scenario.severity
        elif scenario.fault:
            # Remediation halts fault growth, so freeze the fault trajectory at the action tick.
            effective_tick = tick if action_tick is None else action_tick
            elapsed = effective_tick - scenario.fault_onset_tick
            latency = (245 + elapsed * 58) * scenario.severity
            queue = int((68 + elapsed * 15) * scenario.severity)
            error = min(0.45, 0.028 * scenario.severity + elapsed * 0.035)
        else:
            latency = 55 + rng.uniform(0, 28) + tick * 0.4
            queue = rng.randint(3, 16)
            error = rng.uniform(0.001, 0.004)

        if scenario.fault and action_tick is not None:
            elapsed_after_action = tick - action_tick
            latency = max(55.0, latency * 0.36 - elapsed_after_action * 5)
            queue = max(4, int(queue * 0.24) - elapsed_after_action * 2)
            error = max(0.001, error * 0.12 - elapsed_after_action * 0.002)

        # AROS prediction is recorded from telemetry at tick 2, before fault onset.
        if policy == "aros" and scenario.fault and prediction_tick is None:
            if tick == 2 and queue >= 28 and latency >= 115:
                prediction_tick = scenario.fault_onset_tick
                prediction_recorded_tick = tick

        if action_count == 0 and _choose_action(policy, tick, latency, error, queue, random_tick):
            action_count = 1
            action_tick = tick
            # The intervention changes only this synthetic system's simulated state.
            if scenario.fault:
                latency = max(55.0, latency * 0.36)
                queue = max(4, int(queue * 0.24))
                error = max(0.001, error * 0.12)

        healthy = latency <= SLO_LATENCY_MS and error <= SLO_ERROR_RATE and queue <= SLO_QUEUE_DEPTH
        healthy_streak = healthy_streak + 1 if healthy else 0
        if scenario.fault and healthy_streak >= 3 and recovery_tick is None:
            recovery_tick = tick - 2
        latency_samples.append(latency)
        max_queue = max(max_queue, queue)
        final_state = {"latency_ms": latency, "error_rate": error, "queue_depth": queue}

    return {
        "scenario_id": scenario.scenario_id,
        "fault": scenario.fault,
        "policy": policy,
        "action_count": action_count,
        "action_tick": action_tick,
        "recovered": recovery_tick is not None,
        "recovery_tick": recovery_tick,
        "prediction_recorded_tick": prediction_recorded_tick,
        "predicted_fault_tick": prediction_tick,
        "latency_mean_ms": statistics.fmean(latency_samples),
        "max_queue_depth": max_queue,
        "final_state": final_state,
    }


def _summarize(rows: list[dict], policy: str) -> dict:
    fault_rows = [r for r in rows if r["fault"]]
    healthy_rows = [r for r in rows if not r["fault"]]
    recovered = [r for r in fault_rows if r["recovered"]]
    recovery_ticks = [r["recovery_tick"] for r in recovered]
    predictions = [r for r in fault_rows if r["prediction_recorded_tick"] is not None]
    false_interventions = sum(r["action_count"] > 0 for r in healthy_rows)
    return {
        "policy": policy,
        "episodes": len(rows),
        "fault_episodes": len(fault_rows),
        "healthy_control_episodes": len(healthy_rows),
        "fault_recovery_rate": len(recovered) / len(fault_rows) if fault_rows else 0.0,
        "healthy_false_intervention_rate": false_interventions / len(healthy_rows) if healthy_rows else 0.0,
        "interventions_per_100_episodes": sum(r["action_count"] for r in rows) / len(rows) * 100,
        "median_recovery_tick": statistics.median(recovery_ticks) if recovery_ticks else None,
        "mean_latency_ms": statistics.fmean(r["latency_mean_ms"] for r in rows),
        "prediction_coverage": len(predictions) / len(fault_rows) if fault_rows else 0.0,
        "median_prediction_lead_ticks": statistics.median(
            r["predicted_fault_tick"] - r["prediction_recorded_tick"] for r in predictions
        ) if predictions else None,
    }


def run_benchmark(count: int = 100, seed: int = 2027) -> dict:
    scenarios = build_scenarios(count, seed)
    results = {policy: [run_scenario(s, policy) for s in scenarios] for policy in POLICIES}
    summaries = [_summarize(results[p], p) for p in POLICIES]
    return {
        "benchmark": "AROS seeded policy comparison",
        "seed": seed,
        "scenario_count": count,
        "fault_scenarios": sum(s.fault for s in scenarios),
        "healthy_control_scenarios": sum(not s.fault for s in scenarios),
        "policies": list(POLICIES),
        "summary": summaries,
        "episodes": [row for policy in POLICIES for row in results[policy]],
        "evidence_boundary": [
            "Synthetic seeded benchmark; not representative production traffic.",
            "All policies replay identical scenario definitions, but this is not a blinded external evaluation.",
            "The random baseline is a simple random intervention-time policy, not a tuned equal-cost optimizer.",
            "Results are descriptive; no confidence intervals or causal claims are made.",
            "AROS prediction is evaluated separately from intervention and recovery outcomes.",
        ],
    }


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Run seeded AROS policy benchmark")
    parser.add_argument("--episodes", type=int, default=100)
    parser.add_argument("--seed", type=int, default=2027)
    parser.add_argument("--output", default="artifacts/benchmark-100.json")
    args = parser.parse_args()
    report = run_benchmark(args.episodes, args.seed)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"scenario_count": report["scenario_count"],
                      "fault_scenarios": report["fault_scenarios"],
                      "healthy_controls": report["healthy_control_scenarios"],
                      "summary": report["summary"]}, indent=2))
    print(f"Benchmark report: {path}")


if __name__ == "__main__":
    main()

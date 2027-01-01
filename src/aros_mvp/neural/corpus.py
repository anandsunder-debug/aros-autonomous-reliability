"""Deterministic synthetic fault-corpus generator for AROS Neural Phase 1.

Generated records keep model-visible observations separate from simulator-only
labels. They are synthetic pretraining/evaluation material, not production data.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

SCHEMA_VERSION = "aros.neural.trajectory.v1"
FEATURE_NAMES = (
    "latency_ratio", "traffic_ratio", "error_rate",
    "saturation", "queue_ratio", "cpu_utilization",
)
FAULT_TYPES = (
    "cpu_saturation", "latency_injection", "packet_loss",
    "queue_buildup", "dependency_degradation",
)


@dataclass(frozen=True)
class FaultCorpusConfig:
    episodes: int = 128
    nodes: int = 12
    steps: int = 48
    seed: int = 20270101
    fault_probability: float = 0.85
    telemetry_dropout_probability: float = 0.03
    noise_scale: float = 0.025

    def validate(self) -> None:
        if self.episodes < 1 or self.nodes < 4 or self.steps < 12:
            raise ValueError("episodes >= 1, nodes >= 4 and steps >= 12 are required")
        if not 0 <= self.fault_probability <= 1:
            raise ValueError("fault_probability must be in [0, 1]")
        if not 0 <= self.telemetry_dropout_probability < 1:
            raise ValueError("telemetry_dropout_probability must be in [0, 1)")
        if not 0 <= self.noise_scale <= 0.25:
            raise ValueError("noise_scale must be in [0, 0.25]")


def _make_topology(rng: np.random.Generator, n: int, family: str) -> np.ndarray:
    """Return directed adjacency A[source, target]; no inferred edges."""
    a = np.zeros((n, n), dtype=np.float32)
    if family == "ring":
        for i in range(n):
            a[i, (i + 1) % n] = 1
            if n > 5:
                a[i, (i + 2) % n] = 1
    elif family == "star":
        hub = int(rng.integers(0, n))
        for i in range(n):
            if i != hub:
                a[hub, i] = 1
                a[i, hub] = 1
    elif family == "mesh":
        for i in range(n):
            for j in range(n):
                if i != j and (abs(i - j) == 1 or rng.random() < 0.22):
                    a[i, j] = 1
    elif family == "random":
        a = (rng.random((n, n)) < 0.20).astype(np.float32)
        np.fill_diagonal(a, 0)
        # Ensure no isolated node while keeping the generated graph directed.
        for i in range(n):
            if not np.any(a[i]):
                a[i, int((i + 1) % n)] = 1
    else:
        raise ValueError(f"unsupported topology family: {family}")
    return a


def _reference_action(fault_type: str) -> str:
    """A transparent heuristic teacher label; deliberately not called optimal."""
    return {
        "cpu_saturation": "shed_load",
        "latency_injection": "rate_limit",
        "packet_loss": "reroute_path",
        "queue_buildup": "scale_worker",
        "dependency_degradation": "isolate_dependency",
    }[fault_type]


def _episode(rng: np.random.Generator, cfg: FaultCorpusConfig,
             episode_index: int) -> dict[str, Any]:
    n, steps = cfg.nodes, cfg.steps
    family = ("ring", "random", "star", "mesh")[episode_index % 4]
    adjacency = _make_topology(rng, n, family)
    base = rng.uniform(0.16, 0.43, size=n).astype(np.float32)
    traffic_base = rng.uniform(0.15, 0.55, size=n).astype(np.float32)
    telemetry = np.zeros((steps, n, len(FEATURE_NAMES)), dtype=np.float32)
    observed = np.ones_like(telemetry, dtype=np.bool_)

    has_fault = bool(rng.random() < cfg.fault_probability)
    fault_type = str(rng.choice(FAULT_TYPES)) if has_fault else "healthy_control"
    root = int(rng.integers(0, n)) if has_fault else -1
    injection = int(rng.integers(max(4, steps // 6), max(5, (steps * 2) // 3))) if has_fault else -1
    stress = np.zeros(n, dtype=np.float32)
    fault_severity = float(rng.uniform(0.35, 0.65)) if has_fault else 0.0

    incoming_degree = np.maximum(adjacency.sum(axis=0), 1.0)
    for t in range(steps):
        if has_fault and t == injection:
            stress[root] = fault_severity
        if has_fault and t >= injection:
            if fault_type == "cpu_saturation":
                stress[root] = min(1.0, stress[root] + 0.025)
            elif fault_type == "latency_injection":
                stress[root] = min(1.0, stress[root] + 0.018)
            elif fault_type == "packet_loss":
                stress[root] = min(1.0, stress[root] + 0.020)
            elif fault_type == "queue_buildup":
                stress[root] = min(1.0, stress[root] + 0.022)
            else:
                stress[root] = min(1.0, stress[root] + 0.028)

        propagated = (adjacency.T @ stress) / incoming_degree
        stress = np.clip(0.86 * stress + 0.12 * propagated, 0, 1)
        if has_fault and t >= injection:
            stress[root] = min(1.0, stress[root] + 0.012)

        noise = rng.normal(0, cfg.noise_scale, size=(n, len(FEATURE_NAMES))).astype(np.float32)
        latency = np.clip(0.12 + 0.88 * stress + noise[:, 0], 0, 1.5)
        traffic = np.clip(traffic_base + 0.28 * stress + noise[:, 1], 0, 1.5)
        errors = np.clip(0.008 + 0.72 * stress + noise[:, 2], 0, 1)
        saturation = np.clip(base + 0.82 * stress + noise[:, 3], 0, 1.5)
        queue = np.clip(base + 0.78 * stress + noise[:, 4], 0, 1.5)
        cpu = np.clip(base + 0.86 * stress + noise[:, 5], 0, 1.5)
        if has_fault and t >= injection:
            if fault_type == "cpu_saturation":
                cpu[root] = min(1.5, cpu[root] + 0.22)
                saturation[root] = min(1.5, saturation[root] + 0.18)
            elif fault_type == "latency_injection":
                latency[root] = min(1.5, latency[root] + 0.30)
            elif fault_type == "packet_loss":
                errors[root] = min(1.0, errors[root] + 0.28)
                latency[root] = min(1.5, latency[root] + 0.10)
            elif fault_type == "queue_buildup":
                queue[root] = min(1.5, queue[root] + 0.30)
            # Dependency degradation is expressed through graph propagation.

        telemetry[t] = np.stack([latency, traffic, errors, saturation, queue, cpu], axis=-1)

    # Independent per-channel missingness. The mask, not a magic numeric value,
    # indicates which telemetry values were observed.
    observed = rng.random(telemetry.shape) >= cfg.telemetry_dropout_probability
    visible_telemetry = telemetry.copy()
    visible_telemetry[~observed] = 0.0

    failure_mask = telemetry[:, :, 3] >= 0.95
    max_saturation = float(np.max(telemetry[:, :, 3]))
    margin_proxy = float(0.95 - max_saturation)
    labels = {
        "fault_type": fault_type,
        "root_node_index": root,
        "injection_step": injection,
        "service_failure_mask": failure_mask.astype(int).tolist(),
        "reference_action": _reference_action(fault_type) if has_fault else "no_action",
        "reference_action_source": "synthetic_rule_based_teacher_not_optimal",
        "stability_margin_proxy": margin_proxy,
        "stability_margin_definition": "overload_threshold_minus_peak_simulated_saturation",
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "episode_id": f"synthetic-{cfg.seed}-{episode_index:06d}",
        "evidence_class": "synthetic_simulator_only",
        "agent_view": {
            "feature_names": list(FEATURE_NAMES),
            "telemetry": visible_telemetry.tolist(),
            "observed_mask": observed.astype(int).tolist(),
            "adjacency_source_target": adjacency.astype(int).tolist(),
            "topology_family": family,
        },
        "labels": labels,
    }


def generate_fault_corpus(config: FaultCorpusConfig | None = None) -> list[dict[str, Any]]:
    """Generate deterministic trajectories with strict agent/label separation."""
    cfg = config or FaultCorpusConfig()
    cfg.validate()
    rng = np.random.default_rng(cfg.seed)
    return [_episode(rng, cfg, i) for i in range(cfg.episodes)]


def write_fault_corpus(records: list[dict[str, Any]], path: str | Path) -> Path:
    """Write canonical JSONL; each episode is one independently parseable record."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False))
            stream.write("\n")
    return destination


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="artifacts/aros-neural-phase1-corpus.jsonl")
    parser.add_argument("--episodes", type=int, default=128)
    parser.add_argument("--nodes", type=int, default=12)
    parser.add_argument("--steps", type=int, default=48)
    parser.add_argument("--seed", type=int, default=20270101)
    parser.add_argument("--dropout", type=float, default=0.03)
    args = parser.parse_args(argv)
    cfg = FaultCorpusConfig(
        episodes=args.episodes, nodes=args.nodes, steps=args.steps,
        seed=args.seed, telemetry_dropout_probability=args.dropout,
    )
    records = generate_fault_corpus(cfg)
    path = write_fault_corpus(records, args.output)
    print(json.dumps({
        "status": "GENERATED",
        "episodes": len(records),
        "healthy_controls": sum(r["labels"]["fault_type"] == "healthy_control" for r in records),
        "fault_episodes": sum(r["labels"]["fault_type"] != "healthy_control" for r in records),
        "evidence_class": "synthetic_simulator_only",
        "output": str(path),
    }, indent=2))


if __name__ == "__main__":
    main()

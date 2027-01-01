# AROS Neural-Style Structural Schema (NSS v1)

## Purpose
Unify the intelligence state developed across AROS v0.1–v0.7 in a compact, deterministic representation:
- Perception: per-node telemetry.
- Structure: typed nodes and directed dependency edges.
- Structural cognition: pressure per node.
- Prediction: forecast pressure, threshold and horizon.
- Decision: target, allowlisted action and score.
- Evidence: execution receipt, recovery confirmation and integrity flags.

## Important terminology boundary
NSS is a compact structured state encoding. It is **not** a trained neural network, learned embedding, neural weights, or evidence of emergent cognition. It uses integer quantization and indexed graph edges to reduce representation overhead while preserving an explicit decoder.

## Node feature vector
Each node is represented by six integer fields:
`[kind_code, latency_ms, error_rate_x100000, queue_depth, cpu_x1000, pressure_x1000]`.
The graph stores edge endpoints as node indices rather than repeating string identifiers.

## Optional state vectors
- Forecast: `[pressure_x1000, threshold_x1000, horizon_ticks]`.
- Decision: `[target_node_index, action_code, score_x1000]`.
- Evidence: `[action_receipt, recovery_confirmed, integrity_pass]`.

## Quantization
Latency rounds to the nearest 1 ms; error rate to 0.00001; CPU and pressure to 0.001. The decoder returns these quantized values. Original precision is intentionally not preserved beyond those tolerances.

## API
- `encode_snapshot(...)`: encode topology, observations and optional forecast/decision/evidence.
- `decode_snapshot(schema)`: decode into readable structures.
- `compression_report(...)`: compare serialized byte size with an expanded JSON representation.

## Boundaries and next research
This schema does not combine the separate v0.4 fault classifier, v0.5 topology heuristic and v0.7 forecast into one trained model. It creates a common state contract for future integration. The v0.7 forecast currently operates on a synthetic pressure series; it is not yet wired into v0.5 live per-node telemetry. A later milestone should add calibrated per-node temporal features, top-k root-cause hypotheses, coordinated action plans and provenance-aware confidence without leaking evaluator ground truth.

# AROS adversarial evaluation protocol (v0.3)

## Six evaluation extensions

1. **Held-out seeds:** calibration uses seed 2027; final evaluation uses seeds 3101, 4103 and 5107. Thresholds are tuned only on calibration data and then frozen.
2. **Cascading dependencies:** synthetic queue/latency/error amplification models a dependency propagation fault.
3. **Database saturation and partial network degradation:** separate telemetry signatures exercise distinct fault modes.
4. **Failed remediation:** 12% of fault scenarios receive a deterministic ineffective-action flag; the action is recorded but does not improve telemetry.
5. **Baseline comparison:** AROS is compared with a grid-tuned predictive threshold policy, a grid-tuned reactive threshold policy, and no action. Baseline grids are selected on calibration data using recovery minus penalties for false interventions and action frequency.
6. **Uncertainty and cost:** percentile bootstrap 95% intervals are reported for recovery, false intervention, latency and normalized action cost. Recovery stability requires three consecutive SLO-compliant ticks.

## Reproduction

```bash
python -m pip install -e ".[test]"
pytest -q
python -m aros_mvp.adversarial --episodes 100 --train-seed 2027 --heldout-seeds 3101 4103 5107 --output artifacts/adversarial-100.json
```

## Evidence boundaries

All fault signatures, telemetry trajectories and remediation effects are synthetic assumptions. A single generic scale-out effect is used; it is not a fault-specific controller. The normalized action cost is one unit per intervention, not money or operational effort. Bootstrap intervals resample episodes independently and do not model within-seed clustering. Held-out seeds test simulator-seed generalization only, not external or production generalization. Three-tick recovery is a short-horizon stability criterion. These results are descriptive and do not establish causal superiority.

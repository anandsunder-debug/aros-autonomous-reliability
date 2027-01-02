# AROS temporal intervention gate: results

**Evidence class:** synthetic simulator only.
Run: `python -m aros_mvp.temporal_benchmark`. Requires the `temporal` extra (numpy).

## Design
- Each episode has 65 steps: 30 for warm-up and 35 scored. Every fault episode has a healthy twin sharing its noise.
- Noise, missing, delay and false-symptom size follow v0.11. Added here: autocorrelated noise, false symptoms lasting several steps, load swings, and services that normally run hot.
- Policies were tuned on calibration seeds with false interventions capped at 3%, then frozen. Held-out seeds were run once, after freezing.
- False intervention means at least one action during a 35-step healthy episode. It is not comparable with v0.11, which scores a single snapshot.

## Held-out results (1,200 fault and 1,200 healthy episodes)
| Policy | False intervention | Fault detected | Correct root first | Median delay |
|---|---:|---:|---:|---:|
| v011_rule | 100.0% | 0.2% | 0.0% | 0.5 |
| raised_threshold | 2.9% | 54.7% | 19.5% | 7.0 |
| persistence_only | 3.0% | 53.7% | 18.7% | 7.0 |
| baseline_only | 1.0% | 52.8% | 20.8% | 4.0 |
| baseline_and_persistence | 3.0% | 67.0% | 31.1% | 11.0 |

## Topology family not used in tuning (backbone)
| Policy | False intervention | Fault detected | Correct root first | Median delay |
|---|---:|---:|---:|---:|
| v011_rule | 100.0% | 0.2% | 0.0% | 0.0 |
| raised_threshold | 2.2% | 56.2% | 22.2% | 6.0 |
| persistence_only | 2.5% | 55.8% | 22.7% | 7.0 |
| baseline_only | 1.3% | 51.7% | 18.7% | 4.0 |
| baseline_and_persistence | 2.0% | 65.3% | 28.8% | 10.0 |

## Stress: longer false symptoms
| Policy | False intervention | Fault detected | Correct root first | Median delay |
|---|---:|---:|---:|---:|
| v011_rule | 100.0% | 0.2% | 0.2% | 0.5 |
| raised_threshold | 2.8% | 49.7% | 16.8% | 6.0 |
| persistence_only | 3.0% | 51.5% | 18.2% | 6.0 |
| baseline_only | 1.0% | 45.5% | 18.2% | 4.0 |
| baseline_and_persistence | 18.3% | 80.8% | 28.0% | 10.0 |

## Stress: slower noise
| Policy | False intervention | Fault detected | Correct root first | Median delay |
|---|---:|---:|---:|---:|
| v011_rule | 100.0% | 0.2% | 0.1% | 0.0 |
| raised_threshold | 1.7% | 47.8% | 17.2% | 7.0 |
| persistence_only | 3.0% | 52.4% | 17.8% | 7.0 |
| baseline_only | 0.4% | 45.8% | 17.9% | 5.0 |
| baseline_and_persistence | 10.0% | 81.9% | 30.6% | 10.0 |

## Stress: slow onset faults
| Policy | False intervention | Fault detected | Correct root first | Median delay |
|---|---:|---:|---:|---:|
| v011_rule | 100.0% | 0.2% | 0.0% | 0.5 |
| raised_threshold | 2.9% | 48.2% | 16.2% | 12.0 |
| persistence_only | 3.0% | 47.1% | 16.6% | 13.0 |
| baseline_only | 1.0% | 45.1% | 16.2% | 10.0 |
| baseline_and_persistence | 3.0% | 57.6% | 25.3% | 14.0 |

## Stress: more missing data
| Policy | False intervention | Fault detected | Correct root first | Median delay |
|---|---:|---:|---:|---:|
| v011_rule | 100.0% | 0.2% | 0.1% | 1.0 |
| raised_threshold | 2.5% | 51.5% | 18.8% | 7.0 |
| persistence_only | 1.8% | 47.2% | 16.8% | 8.0 |
| baseline_only | 0.7% | 49.9% | 18.9% | 5.0 |
| baseline_and_persistence | 0.6% | 33.2% | 14.0% | 12.0 |

## Interpretation
- Baseline plus persistence detects more faults and picks the correct root more often than the tuned alternatives at a similar false-intervention rate. Persistence without a baseline did not help.
- The gain costs delay: the chosen setting needs 10 of 12 samples. That is the longest window tried, so the optimum may lie beyond it.
- **It exceeds the 5% target when false symptoms last longer or noise drifts more slowly than in tuning.**
- **With 30% missing data it detects fewer faults than a plain raised threshold.**
- Most first actions during faults still hit the wrong node, so it does not justify autonomous action.

## Limits
Faults, noise and topology are simulator assumptions. Confidence intervals in the JSON treat episodes as independent. The gate is not wired into the runtime.

# AROS on Train Ticket (RCAEval RE3-TT)

**Evidence class:** 30 recorded failures from a public benchmark, unseen before the test. The method was frozen before any case was scored.

## v0.18 result: worse than BARO
| Method | Right first | In top 3 | Avg@5 |
|---|---:|---:|---:|
| BARO, unmodified | 76.7% | 100% | 0.953 |
| BARO evidence + AROS topology | 66.7% | 100% | 0.920 |
| robust-deviation, no topology | 70.0% | 100% | 0.940 |
| robust-deviation + AROS topology | 60.0% | 100% | 0.907 |
| threshold with one latency scale, with topology | 33.3% | 50.0% | 0.467 |
| Control: shuffled links | 61.7% | - | 0.904 |
| Control: reversed links | 36.7% | 83.3% | 0.713 |

Topology lowered the ranking in 5 cases and improved none. Avg@5 changed by -0.033 (95% interval -0.054 to -0.013, resampling 9 service-fault pairs).

Causes:
- The topology bonus adds up over every affected dependent. With 68 components, typically 54 counted as affected, and well-connected services gained up to 0.74.
- One latency scale for all services (almost 900 ms) could not see the route service slow from about 3 ms to 5 ms.

## v0.19 changes
- **`explained-away` ranker:** a resource is discounted by half of its worst affected direct dependency. The discount cannot grow with system size.
- **`relative_to` scales:** each resource is compared with its own normal value.

**These were developed on the data below, so the table shows fit, not proof.**

Right first, robust-deviation scorer:
| Ranker | RE3 Online Boutique | RE3 Train Ticket |
|---|---:|---:|
| evidence-only | 26/30 | 21/30 |
| topology (v0.9) | 27/30 | 18/30 |
| explained-away | 26/30 | 24/30 |

Right first, threshold scorer:
| Latency scale | Ranker | Train Ticket | Live run 1 | Live run 2 |
|---|---|---:|---:|---:|
| 6 times the slowest service | explained-away | 10/30 | 17/18 | 24/24 |
| 10 times each resource's normal | evidence-only | 17/30 | 13/18 | 22/24 |
| 10 times each resource's normal | topology (v0.9) | 17/30 | 18/18 | 24/24 |
| 10 times each resource's normal | explained-away | 17/30 | 18/18 | 24/24 |

No healthy lab sample reached pressure 0.75 with relative scales (0 of 80).

Relative latency alone finds none of the 30 Online Boutique faults first, because those faults barely change latency.

## Evidence against the new ranker
On the v0.11 simulator with fresh seeds (1,800 faults), `explained-away` did worse than no topology: 13-28% right first, against 21-34% for evidence-only and 21-40% for v0.9. The simulator builds a faulty service's signal mostly from the average of its dependents, which did not match the recorded or live systems. A refinement that ignored weak dependencies did not resolve the conflict and was dropped.

For this reason `explained-away` is optional, and the default ranker is unchanged.

## Limits
- Only two services, auth and route, were ever at fault. Repeats are related.
- The failure time is given. False alarms are not tested.
- Train Ticket RE3 is no longer unseen. Confirming v0.19 needs other data, such as RCAEval RE2, with the settings above frozen.

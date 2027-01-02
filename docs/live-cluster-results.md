# AROS on a live Kubernetes cluster

**Evidence class:** real cluster and real HTTP traffic, with faults injected into a small lab application.

## Setup
- k3s v1.32.13 (one node, 2 CPUs) and Prometheus 3.17.0, scraped every 2 s.
- Six services with two pods each, about 12 requests per second. Calls: frontend to catalog and checkout; checkout to cart and payment; cart and catalog to db.
- AROS used a read-only service account with TLS verification on.

## Method, fixed before the first injection
- 18 faults: six services times latency (+150 ms), errors (40%) and CPU (+40 ms per request, 250m limit). One pod per fault, shuffled order, 40 s fault and 80 s recovery.
- Four pipelines read the same cluster every 3 s. The verdict is the first cycle at least 30 s after injection.
- Default policy, `minimum_pressure` 0.75. No tuning on the outcome.

## Results
| Pipeline | Exact pod first | Pod in top 3 | Action proposed | First proposal right | Healthy cycles with a proposal |
|---|---:|---:|---:|---:|---:|
| threshold, no call edges (as in v0.17) | 7/18 | 13/18 | 13/18 | 6/18 | 0/120 |
| **threshold + call edges** | **14/18** | **18/18** | 13/18 | **12/18** | **0/120** |
| robust-deviation, evidence only | 9/18 | 15/18 | 12/18 | 6/18 | 8/120 |
| robust-deviation + call edges | 13/18 | 16/18 | 12/18 | 9/18 | 8/120 |

Call edges gained 7 cases and lost none with `threshold` (exact sign test p = 0.016), and gained 5 and lost 1 with `robust-deviation` (p = 0.22).

## What it shows
- Without call edges AROS mostly blames `frontend`, which shows every downstream symptom.
- **Latency is the weak spot:** 2 of 6 right with `threshold`. Request latency includes time spent waiting for other services, so callers look as bad as the culprit. A self-time metric should help; it has not been tried.
- `robust-deviation` proposed actions in healthy periods with these short windows (15 s recent, 60 s baseline).

## Limits
One small application written for this test, one node, steady low traffic, single-pod faults, 18 cases and 6 healthy minutes. Call edges came from the application's own client metric. Nothing was acted on. This is not production evidence.

# Second run: slow services

The first run suggested that callers look guilty because their latency includes waiting for others. Hypothesis: subtracting that time ("self time") would fix it.

## Method, fixed before the first injection
Same lab, with `frontend` now calling two services in parallel. 24 new faults: one slow pod (+100 ms and +250 ms, six services each), every pod of a service slow (+150 ms, six services), three error and three CPU faults. 10 healthy minutes. Right means the faulty pod is first, or any pod of the service when all are slow.

| Pipeline | Latency faults | All faults | First proposal right | Healthy cycles with a proposal |
|---|---:|---:|---:|---:|
| p95 total, scale 500 ms, call edges (v0.18 setup) | 14/18 | 20/24 | 8 of 11 | 0/200 |
| mean total, scale 200 ms, call edges (control) | 18/18 | 24/24 | 19 of 19 | 0/200 |
| mean self time, scale 200 ms, no call edges | 18/18 | 22/24 | 15 of 17 | 0/200 |
| mean self time, scale 200 ms, call edges | 18/18 | 24/24 | 17 of 17 | 0/200 |

**The hypothesis was not supported.** The control did as well without subtracting anything. The pre-set comparison (self time against v0.18, latency faults) gained 4 and lost 0, exact sign test p = 0.125: not conclusive.

## Exploratory replay of both runs (chosen after seeing the result above)
Verdicts were recomputed from stored metrics. The replay matched all 42 live verdicts of the v0.18 setup. Correct verdicts out of 42, with healthy samples at or above pressure 0.75 out of 80:

| Latency scale | Mean, correct | Mean, healthy high | p95, correct | p95, healthy high |
|---:|---:|---:|---:|---:|
| 50 ms | 34 | 80 | 26 | 80 |
| 100 ms | 42 | 30 | 40 | 41 |
| 150 ms | 42 | 1 | 40 | 16 |
| 200 ms | 42 | 0 | 42 | 1 |
| 300 ms | 42 | 0 | 37 | 0 |
| 400 ms | 42 | 0 | 35 | 0 |
| 500 ms (default) | 39 | 0 | 34 | 0 |
| 1000 ms | 27 | 0 | 29 | 0 |

Average latency works across 200-400 ms, which is 4-8 times the slowest service's normal average of about 50 ms in the second run. A percentile works only near 200 ms. Self time is not needed here and needs an extra metric, so it is not recommended.

**Later finding:** one scale for all services failed on Train Ticket, where normal speeds differ widely. Use a scale relative to each service instead; see [train-ticket-results.md](train-ticket-results.md).

## Limits
One lab application, and the rule for choosing the scale was derived from these same runs. It needs checking on another application. Faults were large and lasted 40 seconds.

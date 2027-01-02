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

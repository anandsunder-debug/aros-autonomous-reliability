# AROS plugin system

Start with the [example config](../examples/prometheus-kubernetes.toml): one TOML file picks every plugin. `aros plugins` lists what is installed, `aros check --config FILE` validates a file, and `aros run --config FILE` runs observe-only cycles.

## Purpose
AROS accepts separately packaged connector extensions without embedding vendor-specific logic in generic adaptation or structural intelligence.

## Contract
A Python distribution advertises a connector factory under the `aros.plugins` entry-point group (`aros.connectors` still works). The factory returns an object exposing a ConnectorManifest as .manifest. It receives one dict when settings are configured, and no arguments otherwise.

| Capability | Required method |
|---|---|
| discovery | discover(context) |
| telemetry | collect(context, resources) |
| topology | dependencies(context, resources) |
| actions | execute(context, action) |
| verification | verify(context, receipts) |
| scoring | score(context, resources, telemetry) returns `Scores` |
| ranking | rank(context, nodes, edges) returns dicts with `node_id` and `score`, highest first |
| gating | update(context, pressures) returns the resources that may be proposed for action |

Plugins must not modify their inputs. Output is validated, and a bad result stops the cycle with evidence.

### Built-in plugins
| Name | Type | Purpose |
|---|---|---|
| prometheus-kubernetes | connector | Read-only discovery and instant metrics |
| threshold | scorer (default) | Each metric against a fixed full-scale value |
| robust-deviation | scorer | Each metric against its own recent history |
| topology | ranker (default) | v0.9 topology ranking, adjustable weights. Its bonus grows with system size and did harm on a 68-component system |
| explained-away | ranker | Discounts a resource whose dependency is also affected. Does not depend on system size; not yet confirmed on unseen data |
| evidence-only | ranker | Local pressure only; the baseline topology has to beat |
| temporal | gate | Baseline plus persistence; needs the `temporal` extra |

Scorer pressures are not interchangeable: `threshold` is 0 to 1, `robust-deviation` is log-scaled and can exceed 1. Review `minimum_pressure` and gate thresholds when switching. `robust-deviation` and `temporal` keep their state in memory, so use `aros run --cycles 0` with connectors that return only the latest sample.

### Your own metrics, resource types and actions
A connector can publish `profile = Profile(metrics, kinds, actions)`. Each `MetricSpec` gives the value that means pressure 1 (`full_scale`), whether it is required, and whether it is a symptom or only corroborating. With `relative_to`, the value is judged against each resource's own normal, and `full_scale` means times normal. Higher must mean worse. The config file can override metrics, `[kinds]` and `[actions]`.

### Test your plugin
    from aros_mvp.testkit import check_plugin
    check_plugin(build(), ConnectorContext("tenant", "test"))

It checks every declared capability and never calls `execute` unless `allow_actions=True`.

### Actions and verification
The runtime calls these two methods directly on a plugin, so pass `context=` to `run_cycle`.
- `action` contains `target`, `action`, `expected_relief` and `idempotency_key`. The key is unique per cycle: treat a repeated key as a retry of the same action.
- `execute` returns a dict (or `ActionReceipt`) with a non-empty `status`. Only `"executed"` counts as executed. Optional: `action_id`, `pressure_before`, `pressure_after`. If `target` or `action` is present it must match the request.
- An exception or an unusable receipt is recorded with `outcome: "unknown"`, because the action may still have run.
- `context.correlation_id` is the cycle ID. `verify` returns a dict with a `status`.

Objects without a manifest keep the older direct form: `execute(action, idempotency_key)` and `verify(cycle_id, receipts)`.

## Explicit enablement and trust
Installed does not mean enabled. Naming a plugin in the config file, or in load_connector_extensions(registry, allowed={...}), enables it. Only matching entry points are loaded. Missing allowlisted plugins, name mismatches, duplicate registrations, invalid manifests, or missing capability methods fail closed.

Python entry-point loading executes plugin code. An allowlisted plugin is trusted executable code and must come from a controlled source. The allowlist is not a sandbox. Untrusted plugins require a separate process or container with OS-level isolation.

## Compatibility
The extension loader uses the existing connector API version and manifest contract. It does not change the runtime observe-only default or introduce production actuation. Existing in-process registration remains supported.

## Example plugin packaging

    [project.entry-points."aros.plugins"]
    my-platform = "my_aros_plugin:build_connector"

The build_connector factory returns a connector object with a manifest and methods for each declared capability. This is a contract example, not a live platform integration.

# AROS connector extension system

## Purpose
AROS accepts separately packaged connector extensions without embedding vendor-specific logic in generic adaptation or structural intelligence.

## Contract
A Python distribution advertises a connector factory under the aros.connectors entry-point group. The factory takes no arguments and returns an object exposing a ConnectorManifest as .manifest.

| Capability | Required method |
|---|---|
| discovery | discover(context) |
| telemetry | collect(context, resources) |
| topology | dependencies(context, resources) |
| actions | execute(context, action) |
| verification | verify(context, receipts) |

### Actions and verification
The runtime calls these two methods directly on a plugin, so pass `context=` to `run_cycle`.
- `action` contains `target`, `action`, `expected_relief` and `idempotency_key`. The key is unique per cycle: treat a repeated key as a retry of the same action.
- `execute` returns a dict (or `ActionReceipt`) with a non-empty `status`. Only `"executed"` counts as executed. Optional: `action_id`, `pressure_before`, `pressure_after`. If `target` or `action` is present it must match the request.
- An exception or an unusable receipt is recorded with `outcome: "unknown"`, because the action may still have run.
- `context.correlation_id` is the cycle ID. `verify` returns a dict with a `status`.

Objects without a manifest keep the older direct form: `execute(action, idempotency_key)` and `verify(cycle_id, receipts)`.

## Explicit enablement and trust
Installed does not mean enabled. The host calls load_connector_extensions(registry, allowed={...}). Only matching entry points are loaded. Missing allowlisted plugins, name mismatches, duplicate registrations, invalid manifests, or missing capability methods fail closed.

Python entry-point loading executes plugin code. An allowlisted plugin is trusted executable code and must come from a controlled source. The allowlist is not a sandbox. Untrusted plugins require a separate process or container with OS-level isolation.

## Compatibility
The extension loader uses the existing connector API version and manifest contract. It does not change the runtime observe-only default or introduce production actuation. Existing in-process registration remains supported.

## Example plugin packaging

    [project.entry-points."aros.connectors"]
    my-platform = "my_aros_plugin:build_connector"

The build_connector factory returns a connector object with a manifest and methods for each declared capability. This is a contract example, not a live platform integration.

"""Build and run an observe-only pipeline from one TOML file."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
import uuid
try: import tomllib
except ModuleNotFoundError: import tomli as tomllib  # Python 3.10
from .adaptation import DEFAULT_PROFILE
from .connector_cycle import DEFAULT_MAX_AGE_SECONDS, run_connector_cycle
from .connectors import ConnectorContext
from .extension_manager import load_plugin
from .profile import Profile
from .runtime import AROSRuntime, RuntimePolicy, RuntimeStore

CONFIG_VERSION = 1
SLOTS = {"connector": ("discovery", "telemetry", "topology"), "scorer": ("scoring",), "ranker": ("ranking",),
         "gate": ("gating",), "verifier": ("verification",)}

class ConfigError(ValueError):
    """The configuration file is invalid."""

def _table(data: Mapping[str, Any], name: str, allowed: set[str] | None, where: str = "") -> dict:
    value = data.get(name, {})
    if not isinstance(value, dict): raise ConfigError(f"[{where}{name}] must be a table")
    if allowed is not None and value.keys() - allowed:
        raise ConfigError(f"[{where}{name}] has unknown keys: {sorted(value.keys() - allowed)}")
    return value

def _names(data: Mapping[str, Any], name: str) -> dict[str, str]:
    table = _table(data, name, None)
    if not all(isinstance(v, str) and v for v in table.values()): raise ConfigError(f"[{name}] values must be names")
    return table

@dataclass
class Pipeline:
    runtime: AROSRuntime
    context: ConnectorContext
    plugins: dict[str, Any]
    profile: Profile
    cycle: dict[str, Any]

    def describe(self) -> dict[str, dict[str, str]]:
        """Plugin names and versions. Settings are left out because they can hold secrets."""
        return {slot: {"name": p.manifest.name, "version": p.manifest.version} for slot, p in self.plugins.items()}

    def run_once(self, *, now: datetime | None = None, cycle_id: str | None = None) -> dict:
        cycle_id = cycle_id or str(uuid.uuid4())
        self.runtime.store.append(cycle_id, "pipeline_recorded", self.describe())  # first, so failed cycles have it too
        result = run_connector_cycle(self.runtime, self.plugins["connector"], self.context, profile=self.profile,
                                     scorer=self.plugins["scorer"], gate=self.plugins.get("gate"), now=now, cycle_id=cycle_id, **self.cycle)
        return {**result, "plugins": self.describe()}

def build_pipeline(config: Mapping[str, Any], base: str | Path = ".") -> Pipeline:
    """Validate the whole configuration, then load only the plugins it names."""
    unknown = config.keys() - {"version", "store", "context", "policy", "cycle", "kinds", "actions", "plugins"}
    if unknown: raise ConfigError(f"unknown top-level keys: {sorted(unknown)}")
    if config.get("version") != CONFIG_VERSION: raise ConfigError(f"version must be {CONFIG_VERSION}")
    if not isinstance(config.get("store"), str) or not config["store"]: raise ConfigError("store must be a file path")
    context = _table(config, "context", {"tenant_id", "environment"})
    if not all(isinstance(context.get(k), str) and context[k] for k in ("tenant_id", "environment")):
        raise ConfigError("[context] needs tenant_id and environment")
    policy = _table(config, "policy", {"mode", "minimum_pressure", "minimum_score_margin"})
    if policy.get("mode", "observe_only") != "observe_only":
        raise ConfigError("configured pipelines are observe-only")
    cycle = dict(_table(config, "cycle", {"max_age_seconds", "forward_relations"}))
    relations = cycle.get("forward_relations", [])
    if not isinstance(relations, list) or not all(isinstance(r, str) for r in relations): raise ConfigError("forward_relations must be a list of names")
    cycle["forward_relations"] = frozenset(relations); cycle.setdefault("max_age_seconds", DEFAULT_MAX_AGE_SECONDS)
    kinds, actions = _names(config, "kinds"), _names(config, "actions")
    slots = {"scorer": {"name": "threshold"}, "ranker": {"name": "topology"}, **_table(config, "plugins", set(SLOTS))}
    if "connector" not in slots: raise ConfigError("[plugins.connector] is required")
    for slot in slots:
        entry = _table(slots, slot, {"name", "settings"}, "plugins.")
        if not isinstance(entry.get("name"), str) or not entry["name"]: raise ConfigError(f"[plugins.{slot}] needs a name")
        _table(entry, "settings", None, f"plugins.{slot}.")
    try: runtime_policy = RuntimePolicy(**policy)
    except (TypeError, ValueError) as exc: raise ConfigError(f"[policy] {exc}") from exc
    plugins, shared = {}, {}
    for slot, requires in SLOTS.items():
        if slot not in slots: continue
        name, settings = slots[slot]["name"], slots[slot].get("settings")
        # One plugin named twice without separate settings is one instance, e.g. connector and verifier.
        if settings is None and name in shared and set(requires) <= shared[name].manifest.capabilities:
            plugins[slot] = shared[name]; continue
        plugins[slot] = shared[name] = load_plugin(name, settings, requires=requires)
    profile = getattr(plugins["connector"], "profile", DEFAULT_PROFILE)
    if not isinstance(profile, Profile): raise ConfigError("the connector's profile attribute must be a Profile")
    profile = profile.extended(kinds, actions)
    if callable(getattr(plugins["scorer"], "use_profile", None)): plugins["scorer"].use_profile(profile)
    runtime = AROSRuntime(RuntimeStore(Path(base) / config["store"]), runtime_policy, plugins.get("verifier"),
                          ranker=plugins["ranker"], actions=dict(profile.actions))
    return Pipeline(runtime, ConnectorContext(**context), plugins, profile, cycle)

def load_pipeline(path: str | Path) -> Pipeline:
    """Read a TOML file. A relative ``store`` is resolved from the file's folder."""
    path = Path(path)
    try: config = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc: raise ConfigError(f"{path} is not valid TOML: {exc}") from exc
    return build_pipeline(config, path.parent)

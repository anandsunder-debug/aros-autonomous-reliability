"""AROS runtime: one observe, rank, decide, dispatch, verify cycle with evidence."""
from __future__ import annotations
from dataclasses import asdict, dataclass
import uuid
from .connectors import ConnectorContext
from .contracts import DirectVerifier as IndependentVerifier, bind_action_provider, bind_verifier, check_capability, rank_with
from .core import NodeSignal, build_action_plan, execute_plan
from .evidence import RuntimeStore

__all__ = ["AROSRuntime", "IndependentVerifier", "RuntimePolicy", "RuntimeStore"]

@dataclass(frozen=True)
class RuntimePolicy:
    mode: str = "observe_only"
    allowed_actions: frozenset[str] = frozenset()
    max_actions: int = 1
    minimum_pressure: float = .75
    minimum_score_margin: float = .15
    def __post_init__(self):
        if self.mode not in {"observe_only", "simulation"}: raise ValueError("mode must be observe_only or simulation")
        if not 1 <= self.max_actions <= 3: raise ValueError("max_actions must be between 1 and 3")
        if not 0 <= self.minimum_pressure <= 1.5: raise ValueError("minimum_pressure must be in [0, 1.5]")
        if not self.minimum_score_margin >= 0: raise ValueError("minimum_score_margin cannot be negative")
        if self.mode == "observe_only" and self.allowed_actions: raise ValueError("observe_only policy cannot allow actions")

class AROSRuntime:
    """One-cycle orchestrator; adapters and scheduling remain external."""
    def __init__(self, store: RuntimeStore, policy: RuntimePolicy | None = None, verifier=None,
                 *, ranker=None, actions: dict[str, str] | None = None):
        """``ranker`` is an optional ranking plugin; ``actions`` maps kinds to action names."""
        if ranker is not None: check_capability(ranker, "ranking")
        self.ranker = ranker; self.actions = actions
        self.store = store; self.policy = policy or RuntimePolicy(); self.verifier = verifier

    def _decide(self, plan: dict, has_provider: bool) -> dict:
        policy, ranked = self.policy, plan["root_cause_hypotheses"]
        margin = (ranked[0]["score"] - ranked[1]["score"]) if len(ranked) > 1 else (ranked[0]["score"] if ranked else 0.0)
        permitted = policy.mode == "simulation" and has_provider and margin >= policy.minimum_score_margin
        selected = [a for a in plan["actions"] if a["action"] in policy.allowed_actions][:policy.max_actions] if permitted else []
        reason = ("policy_and_confidence_passed" if selected
                  else "observe_only_or_missing_provider" if policy.mode == "observe_only" or not has_provider
                  else "confidence_margin_below_policy" if margin < policy.minimum_score_margin
                  else "action_not_allowlisted")
        return {"status": "PLAN_READY" if selected else "ABSTAIN", "reason": reason, "score_margin": round(margin, 6),
                "policy": {"mode": policy.mode, "max_actions": policy.max_actions, "minimum_pressure": policy.minimum_pressure,
                           "minimum_score_margin": policy.minimum_score_margin, "allowed_actions": sorted(policy.allowed_actions)},
                "proposed_actions": plan["actions"],  # advisory; only "actions" are dispatched
                "actions": selected}

    @staticmethod
    def _verify(verifier, cycle_id: str, receipts: list[dict]) -> dict:
        if verifier is None:
            return {"status": "PENDING", "reason": "independent_verifier_not_configured"}
        try:
            verification = verifier.verify(cycle_id, [dict(r) for r in receipts])
        except Exception as exc:  # an unavailable verifier must not erase the dispatch outcome
            return {"status": "ERROR", "reason": "independent_verifier_failed", "error": type(exc).__name__}
        if not isinstance(verification, dict) or "status" not in verification:
            raise ValueError("independent verifier must return a status object")
        return verification

    def record_failure(self, cycle_id: str, stage: str, exc: BaseException) -> None:
        """Record why a cycle stopped. Only the error type is kept: messages can hold secrets."""
        self.store.append(cycle_id, "cycle_failed", {"stage": stage, "error": type(exc).__name__})

    def run_cycle(self, nodes: list[NodeSignal], edges: list[tuple[str, str]], provider=None,
                  cycle_id: str | None = None, *, context: ConnectorContext | None = None,
                  eligible: set[str] | None = None) -> dict:
        if not nodes: raise ValueError("at least one telemetry node is required")
        cycle_id = cycle_id or str(uuid.uuid4())
        stage = "contracts"
        try:
            # Bind first, so an incompatible plugin is rejected before any action runs.
            actions = bind_action_provider(provider, context, cycle_id)
            verifier = bind_verifier(self.verifier, context, cycle_id)
            stage = "assess"
            topology = {"nodes": [n.node_id for n in nodes], "edges": edges}
            self.store.append(cycle_id, "topology_observed", topology)
            self.store.append(cycle_id, "telemetry_observed", {"nodes": [asdict(n) for n in nodes]})
            ranked = None if self.ranker is None else rank_with(self.ranker, context, cycle_id, nodes, edges)
            plan = build_action_plan(nodes, edges, max_actions=self.policy.max_actions, pressure_threshold=self.policy.minimum_pressure,
                                     ranked=ranked, actions=self.actions, eligible=eligible)
            decision = self._decide(plan, actions is not None)
            self.store.append(cycle_id, "decision_recorded", decision)
            stage = "dispatch"
            if decision["actions"]:
                # Written before acting: if the process dies, this shows an action may have run.
                self.store.append(cycle_id, "dispatch_started", {"actions": decision["actions"]})
                dispatch = execute_plan({"actions": decision["actions"]}, actions, cycle_id=cycle_id)
            else:
                dispatch = {"status": "NOT_DISPATCHED", "receipts": [], "failure": None, "claimed_recovery": False, "recovery_authority": "independent verifier only"}
            self.store.append(cycle_id, "dispatch_recorded", dispatch)
            stage = "verify"
            verification = self._verify(verifier, cycle_id, dispatch["receipts"])
            self.store.append(cycle_id, "verification_recorded", verification)
        except Exception as exc:
            self.record_failure(cycle_id, stage, exc); raise
        result = {"cycle_id": cycle_id, "status": "COMPLETED", "topology": topology, "telemetry_count": len(nodes),
                  "ranking": plan["root_cause_hypotheses"], "decision": decision, "dispatch": dispatch, "verification": verification,
                  "evidence_class": "simulation_or_adapter_supplied", "production_actuation": False}
        self.store.save_cycle(cycle_id, "COMPLETED", result); return result

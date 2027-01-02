"""Sequential action dispatch that always yields a receipt or a failure record."""
from __future__ import annotations
from typing import Any
from .types import ActionReceipt

def coerce_receipt(raw: Any, action: dict, idempotency_key: str) -> ActionReceipt:
    """Accept an ActionReceipt or a plugin's dict; reject anything ambiguous."""
    if isinstance(raw, ActionReceipt):
        raw = dict(raw.__dict__)
    if not isinstance(raw, dict) or not isinstance(raw.get("status"), str) or not raw["status"]:
        raise ValueError("provider must return an ActionReceipt or a dict with a status")
    for field in ("target", "action"):
        if raw.get(field, action[field]) != action[field]:
            raise ValueError(f"receipt {field} does not match the requested action")
    return ActionReceipt(str(raw.get("action_id") or idempotency_key), action["target"], action["action"],
                         raw["status"], raw.get("pressure_before"), raw.get("pressure_after"))

def execute_plan(plan: dict, provider, *, cycle_id: str | None = None) -> dict:
    """Dispatch actions in order and stop at the first failure.

    Keys are unique per cycle, so a platform can drop a retry of this cycle without
    dropping the same action requested by a later one. After an exception or an
    unusable receipt the action may still have run: ``outcome`` is then "unknown".
    """
    receipts, failed = [], None
    prefix = f"aros:{cycle_id}" if cycle_id else "aros-v09"
    for index, action in enumerate(plan.get("actions", [])):
        key = f"{prefix}:{action['target']}:{action['action']}:{index}"
        request = {"target": action["target"], "action": action["action"], "idempotency_key": key}
        try:
            raw = provider.execute(action, key)
        except Exception as exc:  # provider errors become explicit failed outcomes
            failed = {**request, "error": type(exc).__name__, "message": str(exc), "outcome": "unknown"}
            break
        try:
            receipt = coerce_receipt(raw, action, key)
        except ValueError as exc:
            failed = {**request, "error": "invalid_receipt", "message": str(exc), "outcome": "unknown"}
            break
        receipts.append(dict(receipt.__dict__))
        if receipt.status != "executed":
            failed = {**request, "error": "provider_non_execution", "status": receipt.status,
                      "outcome": "reported_not_executed"}
            break
    executed = sum(r["status"] == "executed" for r in receipts)
    return {"status": "PARTIAL" if failed and executed else ("FAILED" if failed else "DISPATCHED"),
            "receipts": receipts, "failure": failed,
            "claimed_recovery": False,
            "recovery_authority": "AREIL independent evaluator only"}

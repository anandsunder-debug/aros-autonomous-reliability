"""Vendor-neutral AROS core: shared types, ranking, planning and dispatch.

Live modules import from here. Nothing in this package may import a benchmark,
simulator or platform adapter.
"""
from .dispatch import coerce_receipt, execute_plan
from .ranking import ACTION_BY_KIND, build_action_plan, rank_explained_away, rank_root_causes
from .types import Action, ActionReceipt, NodeSignal

__all__ = ["ACTION_BY_KIND", "Action", "ActionReceipt", "NodeSignal", "build_action_plan",
           "coerce_receipt", "execute_plan", "rank_explained_away", "rank_root_causes"]

"""AROS v0.9 structural control plane example.

The implementation lives in :mod:`aros_mvp.core`. These names stay importable here
for compatibility. Hidden simulator labels are never inputs to the controller.
"""
from __future__ import annotations
from .contracts import DirectActionProvider as ActionProvider
from .core import (ACTION_BY_KIND, Action, ActionReceipt, NodeSignal,
                   build_action_plan, execute_plan, rank_root_causes)

__all__ = ["ACTION_BY_KIND", "Action", "ActionProvider", "ActionReceipt", "NodeSignal",
           "build_action_plan", "execute_plan", "rank_root_causes"]

def main() -> None:
    import argparse, json
    from pathlib import Path
    parser = argparse.ArgumentParser(description="Run an AROS v0.9 structural control-plane example")
    parser.add_argument("--output", default="artifacts/aros-v09-plan.json")
    args = parser.parse_args()
    nodes = [
        NodeSignal("db-a", "database", .95, 180, .03, 55),
        NodeSignal("worker-a", "worker", .72, 140, .02, 42),
        NodeSignal("api-a", "api", .30, 90, .004, 12),
    ]
    plan = build_action_plan(nodes, [("db-a", "worker-a"), ("worker-a", "api-a")])
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps({"status": plan["status"], "actions": len(plan["actions"]), "output": str(path)}))

if __name__ == "__main__":
    main()

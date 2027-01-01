"""Closed-loop synthetic episode orchestration."""
from .simulation import ServiceSimulator
from .agent import ReliabilityAgent
from .audit import IndependentEvaluator

def run_episode():
    sim = ServiceSimulator()
    agent = ReliabilityAgent()
    evaluator = IndependentEvaluator(sim.fault_onset_tick)
    claimed_actions = []
    timeline = []
    evaluator.record_truth(sim.tick, sim.services["worker"])
    for _ in range(10):
        observation = sim.step()
        evaluator.record_fault_state(sim.tick, sim.services["worker"])
        action = agent.observe(observation)
        if action:
            receipt = sim.execute(action)
            claimed_actions.append(receipt["action_id"])
            evaluator.record_execution(receipt)
            observation = sim.observe("worker")
        evaluator.record_truth(sim.tick, sim.services["worker"])
        timeline.append({
            "tick": sim.tick, "latency_ms": observation.latency_ms,
            "error_rate": observation.error_rate, "queue_depth": observation.queue_depth,
            "replicas": sim.services["worker"].replicas,
            "action": action or "none",
        })
    result = evaluator.evaluate(agent.prediction, claimed_actions)
    return {
        "product": "AROS", "component": "simulation-first autonomous reliability MVP",
        "scenario": "worker saturation and queue-driven service degradation",
        "fault_onset_tick": sim.fault_onset_tick,
        "prediction": agent.prediction,
        "timeline": timeline,
        "audit": result,
        "limitations": [
            "Synthetic deterministic scenario; not a production incident.",
            "Single scenario and one run; no statistical generalization.",
            "Agent and evaluator are logically separated in code but not OS/container isolated.",
            "No production integrations or production actuation.",
            "Policy uses a transparent heuristic, not a learned model.",
        ],
    }

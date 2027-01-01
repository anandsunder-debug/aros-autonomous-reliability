"""AROS v0.12 persistent runtime orchestration foundation."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib, json, sqlite3, uuid
from pathlib import Path
from typing import Protocol, Any
from .v09 import NodeSignal, build_action_plan, execute_plan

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
        if self.minimum_score_margin < 0: raise ValueError("minimum_score_margin cannot be negative")
        if self.mode == "observe_only" and self.allowed_actions: raise ValueError("observe_only policy cannot allow actions")

class IndependentVerifier(Protocol):
    def verify(self, cycle_id: str, receipts: list[dict[str, Any]]) -> dict[str, Any]: ...

class RuntimeStore:
    """SQLite persistence with a SHA-256 hash-linked event sequence."""
    def __init__(self, path: str | Path):
        self.path = str(path); Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,cycle_id TEXT NOT NULL,created_at TEXT NOT NULL,event_type TEXT NOT NULL,payload TEXT NOT NULL,previous_hash TEXT NOT NULL,event_hash TEXT NOT NULL UNIQUE)")
            db.execute("CREATE TABLE IF NOT EXISTS cycles(cycle_id TEXT PRIMARY KEY,status TEXT NOT NULL,result TEXT NOT NULL)")
    def _connect(self): return sqlite3.connect(self.path)
    def append(self, cycle_id: str, event_type: str, payload: dict) -> str:
        encoded=json.dumps(payload,sort_keys=True,separators=(",",":"),default=str)
        with self._connect() as db:
            row=db.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            previous=row[0] if row else "GENESIS"; created=datetime.now(timezone.utc).isoformat()
            body={"cycle_id":cycle_id,"created_at":created,"event_type":event_type,"payload":json.loads(encoded),"previous_hash":previous}
            digest=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            db.execute("INSERT INTO events(cycle_id,created_at,event_type,payload,previous_hash,event_hash) VALUES(?,?,?,?,?,?)",(cycle_id,created,event_type,encoded,previous,digest))
        return digest
    def save_cycle(self, cycle_id: str, status: str, result: dict) -> None:
        with self._connect() as db: db.execute("INSERT OR REPLACE INTO cycles(cycle_id,status,result) VALUES(?,?,?)",(cycle_id,status,json.dumps(result,sort_keys=True,default=str)))
    def get_cycle(self, cycle_id: str) -> dict | None:
        with self._connect() as db: row=db.execute("SELECT status,result FROM cycles WHERE cycle_id=?",(cycle_id,)).fetchone()
        return None if row is None else {"status":row[0],"result":json.loads(row[1])}
    def verify_chain(self) -> bool:
        previous="GENESIS"
        with self._connect() as db: rows=db.execute("SELECT cycle_id,created_at,event_type,payload,previous_hash,event_hash FROM events ORDER BY seq").fetchall()
        for cycle_id,created,event_type,payload,prior,digest in rows:
            if prior != previous: return False
            body={"cycle_id":cycle_id,"created_at":created,"event_type":event_type,"payload":json.loads(payload),"previous_hash":prior}
            actual=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            if actual != digest: return False
            previous=digest
        return True

class AROSRuntime:
    """One-cycle orchestrator; adapters and scheduling remain external."""
    def __init__(self, store: RuntimeStore, policy: RuntimePolicy | None = None, verifier: IndependentVerifier | None = None):
        self.store=store; self.policy=policy or RuntimePolicy(); self.verifier=verifier
    def run_cycle(self, nodes: list[NodeSignal], edges: list[tuple[str,str]], provider=None, cycle_id: str | None = None) -> dict:
        if not nodes: raise ValueError("at least one telemetry node is required")
        cycle_id=cycle_id or str(uuid.uuid4())
        topology={"nodes":[n.node_id for n in nodes],"edges":edges}; telemetry=[asdict(n) for n in nodes]
        self.store.append(cycle_id,"topology_observed",topology)
        self.store.append(cycle_id,"telemetry_observed",{"nodes":telemetry})
        plan=build_action_plan(nodes,edges,max_actions=self.policy.max_actions,pressure_threshold=self.policy.minimum_pressure)
        ranked=plan["root_cause_hypotheses"]
        margin=(ranked[0]["score"]-ranked[1]["score"]) if len(ranked)>1 else (ranked[0]["score"] if ranked else 0.0)
        permitted=self.policy.mode=="simulation" and provider is not None and margin>=self.policy.minimum_score_margin
        selected=[a for a in plan["actions"] if a["action"] in self.policy.allowed_actions][:self.policy.max_actions] if permitted else []
        reason=("policy_and_confidence_passed" if selected else "observe_only_or_missing_provider" if self.policy.mode=="observe_only" or provider is None else "confidence_margin_below_policy" if margin<self.policy.minimum_score_margin else "action_not_allowlisted")
        decision={"status":"PLAN_READY" if selected else "ABSTAIN","reason":reason,"score_margin":round(margin,6),"policy":{"mode":self.policy.mode,"max_actions":self.policy.max_actions,"minimum_pressure":self.policy.minimum_pressure,"minimum_score_margin":self.policy.minimum_score_margin,"allowed_actions":sorted(self.policy.allowed_actions)},"actions":selected}
        self.store.append(cycle_id,"decision_recorded",decision)
        dispatch=execute_plan({"actions":selected},provider) if selected else {"status":"NOT_DISPATCHED","receipts":[],"failure":None,"claimed_recovery":False,"recovery_authority":"independent verifier only"}
        self.store.append(cycle_id,"dispatch_recorded",dispatch)
        verification=self.verifier.verify(cycle_id,dispatch["receipts"]) if self.verifier else {"status":"PENDING","reason":"independent_verifier_not_configured"}
        if not isinstance(verification,dict) or "status" not in verification: raise ValueError("independent verifier must return a status object")
        self.store.append(cycle_id,"verification_recorded",verification)
        result={"cycle_id":cycle_id,"status":"COMPLETED","topology":topology,"telemetry_count":len(nodes),"ranking":ranked,"decision":decision,"dispatch":dispatch,"verification":verification,"evidence_class":"simulation_or_adapter_supplied","production_actuation":False}
        self.store.save_cycle(cycle_id,"COMPLETED",result); return result

"""SQLite evidence store with a hash-linked event sequence and a recorded head."""
from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib, json, sqlite3
from pathlib import Path

GENESIS = "GENESIS"

def _digest(cycle_id, created, event_type, payload, previous) -> str:
    body = {"cycle_id": cycle_id, "created_at": created, "event_type": event_type, "payload": payload, "previous_hash": previous}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

class RuntimeStore:
    """Safe for several processes on one host.

    The head (event count and last hash) reveals deleted trailing events. Someone who
    can rewrite the whole file can also rewrite the head, so for tamper evidence copy
    ``head()`` somewhere else and pass it back to ``verify_chain``.
    """
    SCHEMA_VERSION = 1

    def __init__(self, path: str | Path):
        self.path = str(path); Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._write() as db:
            db.execute("CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,cycle_id TEXT NOT NULL,created_at TEXT NOT NULL,event_type TEXT NOT NULL,payload TEXT NOT NULL,previous_hash TEXT NOT NULL,event_hash TEXT NOT NULL UNIQUE)")
            db.execute("CREATE TABLE IF NOT EXISTS cycles(cycle_id TEXT PRIMARY KEY,status TEXT NOT NULL,result TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS chain_head(id INTEGER PRIMARY KEY CHECK(id=1),event_count INTEGER NOT NULL,event_hash TEXT NOT NULL)")
            # Adopt a pre-0.16 database once. Later, a missing head means tampering.
            if db.execute("PRAGMA user_version").fetchone()[0] < self.SCHEMA_VERSION:
                count = db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
                db.execute("INSERT OR REPLACE INTO chain_head VALUES(1,?,?)", (count, self._last(db)))
                db.execute(f"PRAGMA user_version={self.SCHEMA_VERSION}")

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        try: yield db
        finally: db.close()

    @contextmanager
    def _write(self):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")  # take the write lock before reading the last hash
            try: yield db
            except BaseException:
                db.execute("ROLLBACK"); raise
            db.execute("COMMIT")

    @staticmethod
    def _last(db) -> str:
        row = db.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        return row[0] if row else GENESIS

    def append(self, cycle_id: str, event_type: str, payload: dict) -> str:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        with self._write() as db:
            previous, created = self._last(db), datetime.now(timezone.utc).isoformat()
            digest = _digest(cycle_id, created, event_type, json.loads(encoded), previous)
            db.execute("INSERT INTO events(cycle_id,created_at,event_type,payload,previous_hash,event_hash) VALUES(?,?,?,?,?,?)", (cycle_id, created, event_type, encoded, previous, digest))
            db.execute("UPDATE chain_head SET event_count=event_count+1,event_hash=? WHERE id=1", (digest,))
        return digest

    def events(self, cycle_id: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute("SELECT event_type,payload,created_at FROM events WHERE cycle_id=? ORDER BY seq", (cycle_id,)).fetchall()
        return [{"event_type": t, "payload": json.loads(p), "created_at": c} for t, p, c in rows]

    def save_cycle(self, cycle_id: str, status: str, result: dict) -> None:
        with self._write() as db:
            db.execute("INSERT OR REPLACE INTO cycles(cycle_id,status,result) VALUES(?,?,?)", (cycle_id, status, json.dumps(result, sort_keys=True, default=str)))

    def get_cycle(self, cycle_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT status,result FROM cycles WHERE cycle_id=?", (cycle_id,)).fetchone()
        return None if row is None else {"status": row[0], "result": json.loads(row[1])}

    def head(self) -> dict | None:
        """Event count and last hash, for anchoring outside this database."""
        with self._connect() as db:
            row = db.execute("SELECT event_count,event_hash FROM chain_head WHERE id=1").fetchone()
        return None if row is None else {"event_count": row[0], "event_hash": row[1]}

    def verify_chain(self, anchor: dict | None = None) -> bool:
        """Check every link and the head, and that an earlier ``anchor`` is still in the chain."""
        with self._connect() as db:
            db.execute("BEGIN")  # one consistent snapshot of the head and the events
            head = db.execute("SELECT event_count,event_hash FROM chain_head WHERE id=1").fetchone()
            rows = db.execute("SELECT cycle_id,created_at,event_type,payload,previous_hash,event_hash FROM events ORDER BY seq").fetchall()
        previous, hashes = GENESIS, [GENESIS]
        for cycle_id, created, event_type, payload, prior, digest in rows:
            try: decoded = json.loads(payload)
            except ValueError: return False
            if prior != previous or _digest(cycle_id, created, event_type, decoded, prior) != digest: return False
            previous = digest; hashes.append(digest)
        if head != (len(rows), previous): return False
        return anchor is None or (0 <= anchor["event_count"] < len(hashes) and hashes[anchor["event_count"]] == anchor["event_hash"])

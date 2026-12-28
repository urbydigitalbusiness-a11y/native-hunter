from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import json
import sqlite3

from .contracts import AgentResult, AgentState, AgentTask, Role, TaskStatus, utcnow


class CentralQueue:
    """Durable Muse-side coordination queue.

    Native Hunter/PostgreSQL remains the system of record for publishers,
    captures, evidence and observations. This SQLite queue only coordinates
    the seven persistent Muse chats; it is not a second product database.
    """

    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_tasks (
                    task_id TEXT PRIMARY KEY,
                    role TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    priority INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL,
                    lease_seconds INTEGER NOT NULL,
                    leased_by TEXT,
                    lease_expires_at TEXT,
                    heartbeat_at TEXT,
                    available_at TEXT NOT NULL,
                    result_json TEXT,
                    last_error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_agent_tasks_claim
                    ON agent_tasks(role, status, available_at, priority DESC, created_at);
                CREATE TABLE IF NOT EXISTS agent_status (
                    role TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    chat_id TEXT,
                    current_task_id TEXT,
                    last_seen_at TEXT NOT NULL,
                    detail_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS domain_access (
                    domain TEXT PRIMARY KEY,
                    last_access_at TEXT NOT NULL,
                    access_count INTEGER NOT NULL DEFAULT 0
                );
                """
            )

    @staticmethod
    def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        data = dict(row)
        data["payload"] = json.loads(data.pop("payload_json"))
        result = data.pop("result_json")
        data["result"] = json.loads(result) if result else None
        return data

    def enqueue(self, task: AgentTask) -> dict[str, Any]:
        now = utcnow().isoformat()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM agent_tasks WHERE idempotency_key=?", (task.idempotency_key,)
            ).fetchone()
            if existing:
                conn.execute("COMMIT")
                data = self._row(existing) or {}
                data["duplicate"] = True
                return data
            conn.execute(
                """INSERT INTO agent_tasks
                (task_id,role,task_type,payload_json,idempotency_key,priority,status,max_attempts,
                 lease_seconds,available_at,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (task.task_id, task.role.value, task.task_type, json.dumps(task.payload),
                 task.idempotency_key, task.priority, TaskStatus.QUEUED.value, task.max_attempts,
                 task.lease_seconds, now, task.created_at, now),
            )
            row = conn.execute("SELECT * FROM agent_tasks WHERE task_id=?", (task.task_id,)).fetchone()
            conn.execute("COMMIT")
            data = self._row(row) or {}
            data["duplicate"] = False
            return data

    def claim(self, role: Role, agent_id: str, *, max_running: int = 1) -> dict[str, Any] | None:
        now = utcnow()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            running = conn.execute(
                "SELECT COUNT(*) FROM agent_tasks WHERE role=? AND status='running' AND lease_expires_at>?",
                (role.value, now.isoformat()),
            ).fetchone()[0]
            if running >= max_running:
                conn.execute("COMMIT")
                return None
            row = conn.execute(
                """SELECT * FROM agent_tasks
                   WHERE role=? AND status='queued' AND available_at<=? AND attempts<max_attempts
                   ORDER BY priority DESC, created_at ASC LIMIT 1""",
                (role.value, now.isoformat()),
            ).fetchone()
            if not row:
                conn.execute("COMMIT")
                return None
            expires = now + timedelta(seconds=int(row["lease_seconds"]))
            conn.execute(
                """UPDATE agent_tasks SET status='running', attempts=attempts+1, leased_by=?,
                   lease_expires_at=?, heartbeat_at=?, updated_at=? WHERE task_id=? AND status='queued'""",
                (agent_id, expires.isoformat(), now.isoformat(), now.isoformat(), row["task_id"]),
            )
            claimed = conn.execute("SELECT * FROM agent_tasks WHERE task_id=?", (row["task_id"],)).fetchone()
            conn.execute("COMMIT")
            return self._row(claimed)

    def heartbeat(self, task_id: str, agent_id: str) -> dict[str, Any]:
        now = utcnow()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM agent_tasks WHERE task_id=?", (task_id,)).fetchone()
            if not row or row["status"] != "running" or row["leased_by"] != agent_id:
                raise ValueError("task is not leased by this agent")
            expires = now + timedelta(seconds=int(row["lease_seconds"]))
            conn.execute(
                "UPDATE agent_tasks SET heartbeat_at=?, lease_expires_at=?, updated_at=? WHERE task_id=?",
                (now.isoformat(), expires.isoformat(), now.isoformat(), task_id),
            )
            return self._row(conn.execute("SELECT * FROM agent_tasks WHERE task_id=?", (task_id,)).fetchone()) or {}

    def complete(self, result: AgentResult, agent_id: str) -> dict[str, Any]:
        now = utcnow().isoformat()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM agent_tasks WHERE task_id=?", (result.task_id,)).fetchone()
            if not row:
                raise ValueError("task not found")
            if row["status"] == "succeeded":
                return self._row(row) or {}
            if row["status"] != "running" or row["leased_by"] != agent_id:
                raise ValueError("task is not leased by this agent")
            conn.execute(
                """UPDATE agent_tasks SET status='succeeded', result_json=?, leased_by=NULL,
                   lease_expires_at=NULL, updated_at=? WHERE task_id=?""",
                (json.dumps(result.to_dict()), now, result.task_id),
            )
            return self._row(conn.execute("SELECT * FROM agent_tasks WHERE task_id=?", (result.task_id,)).fetchone()) or {}

    def fail(self, task_id: str, agent_id: str, error: str, *, retryable: bool = True) -> dict[str, Any]:
        now = utcnow()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM agent_tasks WHERE task_id=?", (task_id,)).fetchone()
            if not row or row["status"] != "running" or row["leased_by"] != agent_id:
                raise ValueError("task is not leased by this agent")
            can_retry = retryable and int(row["attempts"]) < int(row["max_attempts"])
            delay = min(60 * (2 ** max(0, int(row["attempts"]) - 1)), 3600)
            status = "queued" if can_retry else "failed"
            available = now + timedelta(seconds=delay if can_retry else 0)
            conn.execute(
                """UPDATE agent_tasks SET status=?, available_at=?, last_error=?, leased_by=NULL,
                   lease_expires_at=NULL, updated_at=? WHERE task_id=?""",
                (status, available.isoformat(), error[:4000], now.isoformat(), task_id),
            )
            return self._row(conn.execute("SELECT * FROM agent_tasks WHERE task_id=?", (task_id,)).fetchone()) or {}

    def recover_expired(self) -> int:
        now = utcnow()
        recovered = 0
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT * FROM agent_tasks WHERE status='running' AND lease_expires_at<=?", (now.isoformat(),)
            ).fetchall()
            for row in rows:
                can_retry = int(row["attempts"]) < int(row["max_attempts"])
                conn.execute(
                    """UPDATE agent_tasks SET status=?, available_at=?, last_error='LEASE_EXPIRED',
                       leased_by=NULL, lease_expires_at=NULL, updated_at=? WHERE task_id=?""",
                    ("queued" if can_retry else "failed", now.isoformat(), now.isoformat(), row["task_id"]),
                )
                recovered += 1
            conn.execute("COMMIT")
        return recovered

    def set_agent_status(self, role: Role, state: AgentState, *, chat_id: str | None = None,
                         current_task_id: str | None = None, detail: dict[str, Any] | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO agent_status(role,state,chat_id,current_task_id,last_seen_at,detail_json)
                   VALUES (?,?,?,?,?,?)
                   ON CONFLICT(role) DO UPDATE SET state=excluded.state,
                     chat_id=COALESCE(excluded.chat_id, agent_status.chat_id),
                     current_task_id=excluded.current_task_id,
                     last_seen_at=excluded.last_seen_at, detail_json=excluded.detail_json""",
                (role.value, state.value, chat_id, current_task_id, utcnow().isoformat(), json.dumps(detail or {})),
            )

    def reserve_domain_access(self, domain: str, min_interval_seconds: float) -> bool:
        now = utcnow()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM domain_access WHERE domain=?", (domain.lower(),)).fetchone()
            if row:
                last = datetime.fromisoformat(row["last_access_at"])
                if (now - last).total_seconds() < min_interval_seconds:
                    conn.execute("COMMIT")
                    return False
            conn.execute(
                """INSERT INTO domain_access(domain,last_access_at,access_count) VALUES (?,?,1)
                   ON CONFLICT(domain) DO UPDATE SET last_access_at=excluded.last_access_at,
                   access_count=domain_access.access_count+1""",
                (domain.lower(), now.isoformat()),
            )
            conn.execute("COMMIT")
            return True

    def status(self) -> dict[str, Any]:
        with self._connect() as conn:
            tasks = conn.execute(
                "SELECT role,status,COUNT(*) AS count FROM agent_tasks GROUP BY role,status ORDER BY role,status"
            ).fetchall()
            agents = conn.execute("SELECT * FROM agent_status ORDER BY role").fetchall()
            return {
                "tasks": [dict(row) for row in tasks],
                "agents": [{**dict(row), "detail": json.loads(row["detail_json"])} for row in agents],
            }

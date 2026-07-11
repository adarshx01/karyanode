"""
KARYA Node — Audit Logger
Comprehensive, immutable audit trail for all agent observations,
decisions, actions, verifications, retries, and escalations.
"""
import json
from datetime import datetime
from typing import Any, Optional
from db.database import db_execute, db_fetchall

# Global WebSocket broadcaster (set by main.py)
_broadcaster = None

def set_broadcaster(fn):
    global _broadcaster
    _broadcaster = fn


class AuditLogger:
    """Structured audit log for all KARYA agent activity."""

    async def log(
        self,
        module: str,
        action: str,
        status: str,
        case_id: Optional[str] = None,
        details: Any = None,
        evidence_refs: list = None,
        duration_ms: int = None
    ) -> int:
        """
        Record an audit event and broadcast via WebSocket.
        Returns the audit log entry ID.
        """
        details_json = json.dumps(details) if details is not None else None
        evidence_json = json.dumps(evidence_refs) if evidence_refs else None

        entry_id = await db_execute(
            """INSERT INTO audit_log
               (case_id, module, action, status, details, evidence_refs, duration_ms)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (case_id, module, action, status, details_json, evidence_json, duration_ms)
        )

        # Broadcast to connected WebSocket clients
        if _broadcaster:
            event = {
                "type": "audit_event",
                "id": entry_id,
                "timestamp": datetime.utcnow().isoformat(),
                "case_id": case_id,
                "module": module,
                "action": action,
                "status": status,
                "details": details,
                "evidence_refs": evidence_refs or [],
            }
            await _broadcaster(json.dumps(event))

        return entry_id

    async def observe(self, module: str, observation: str, case_id: str = None, data: Any = None):
        return await self.log(module, "observe", "info", case_id, {"observation": observation, "data": data})

    async def decide(self, module: str, decision: str, reasoning: str, case_id: str = None):
        return await self.log(module, "decide", "info", case_id, {"decision": decision, "reasoning": reasoning})

    async def act(self, module: str, action: str, target: str, case_id: str = None, result: Any = None, duration_ms: int = None):
        return await self.log(module, f"act:{action}", "executed", case_id, {"target": target, "result": result}, duration_ms=duration_ms)

    async def verify(self, module: str, check: str, passed: bool, case_id: str = None, details: Any = None):
        return await self.log(module, f"verify:{check}", "passed" if passed else "failed", case_id, details)

    async def retry(self, module: str, action: str, attempt: int, reason: str, case_id: str = None):
        return await self.log(module, f"retry:{action}", "retrying", case_id, {"attempt": attempt, "reason": reason})

    async def escalate(self, module: str, reason: str, evidence: Any, case_id: str = None):
        return await self.log(module, "escalate", "human_review", case_id, {"reason": reason, "evidence": evidence})

    async def error(self, module: str, action: str, error: str, case_id: str = None):
        return await self.log(module, f"error:{action}", "failed", case_id, {"error": error})

    async def recover(self, module: str, from_action: str, strategy: str, case_id: str = None):
        return await self.log(module, f"recover:{from_action}", "recovering", case_id, {"strategy": strategy})

    async def complete(self, module: str, summary: str, case_id: str = None, evidence_refs: list = None):
        return await self.log(module, "complete", "success", case_id, {"summary": summary}, evidence_refs=evidence_refs)

    async def get_timeline(self, case_id: str = None, limit: int = 200, module: str = None) -> list[dict]:
        """Get audit timeline, optionally filtered by case or module."""
        conditions = []
        params = []
        if case_id:
            conditions.append("case_id = ?")
            params.append(case_id)
        if module:
            conditions.append("module = ?")
            params.append(module)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        params.append(limit)
        rows = await db_fetchall(
            f"SELECT * FROM audit_log {where} ORDER BY timestamp DESC LIMIT ?",
            tuple(params)
        )
        # Parse JSON fields
        for row in rows:
            for field in ("details", "evidence_refs"):
                if row.get(field):
                    try:
                        row[field] = json.loads(row[field])
                    except Exception:
                        pass
        return rows

    async def get_stats(self) -> dict:
        """Summary statistics for the audit dashboard."""
        from db.database import db_fetchone
        total = await db_fetchone("SELECT COUNT(*) as count FROM audit_log")
        by_status = await db_fetchall(
            "SELECT status, COUNT(*) as count FROM audit_log GROUP BY status"
        )
        by_module = await db_fetchall(
            "SELECT module, COUNT(*) as count FROM audit_log GROUP BY module ORDER BY count DESC LIMIT 10"
        )
        return {
            "total_events": total["count"] if total else 0,
            "by_status": {r["status"]: r["count"] for r in by_status},
            "by_module": {r["module"]: r["count"] for r in by_module}
        }


audit = AuditLogger()

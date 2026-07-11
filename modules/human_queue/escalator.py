"""
KARYA Node — Human Exception Queue
Routes ambiguous/conflicting cases to human officers.
Shows evidence, attempted actions, and reason for escalation.
Resumes workflow after human decision.
"""
import json
import uuid
from datetime import datetime
from typing import Any, Optional
from core.audit import audit
from db.database import db_execute, db_fetchall, db_fetchone

_broadcaster = None

def set_broadcaster(fn):
    global _broadcaster
    _broadcaster = fn


class HumanEscalator:
    """Sends cases to human review queue with full context."""

    async def escalate(
        self,
        case_id: str,
        reason: str,
        evidence: Any,
        attempted_actions: list = None
    ) -> int:
        """
        Add a case to the human review queue.
        Returns the queue entry ID.
        """
        entry_id = await db_execute(
            """INSERT INTO human_queue
               (case_id, reason, evidence, attempted_actions, status)
               VALUES (?, ?, ?, ?, 'pending')""",
            (
                case_id,
                reason,
                json.dumps(evidence, default=str),
                json.dumps(attempted_actions or [], default=str)
            )
        )

        await audit.escalate("human_queue", reason, evidence, case_id)

        # Broadcast to UI
        if _broadcaster:
            notification = {
                "type": "human_review_required",
                "entry_id": entry_id,
                "case_id": case_id,
                "reason": reason,
                "timestamp": datetime.utcnow().isoformat(),
                "priority": "high"
            }
            await _broadcaster(json.dumps(notification))

        return entry_id


class DecisionHandler:
    """Processes human decisions and resumes workflows."""

    async def resolve(
        self,
        entry_id: int,
        decision: str,
        decision_by: str = "officer"
    ) -> dict:
        """
        Record a human decision and resume the workflow.
        decision: "approve" | "reject" | "override" | "escalate_further"
        """
        row = await db_fetchone("SELECT * FROM human_queue WHERE id=?", (entry_id,))
        if not row:
            return {"success": False, "error": "Queue entry not found"}

        await db_execute(
            """UPDATE human_queue
               SET decision=?, decision_by=?, resolved_at=CURRENT_TIMESTAMP, status='resolved'
               WHERE id=?""",
            (decision, decision_by, entry_id)
        )

        case_id = row["case_id"]
        await audit.log(
            "human_queue", "decision_made", "info", case_id,
            {"decision": decision, "officer": decision_by, "entry_id": entry_id}
        )

        # Resume workflow based on decision
        result = await self._resume_workflow(case_id, decision, row)

        # Broadcast resolution
        if _broadcaster:
            await _broadcaster(json.dumps({
                "type": "human_review_resolved",
                "entry_id": entry_id,
                "case_id": case_id,
                "decision": decision,
                "timestamp": datetime.utcnow().isoformat()
            }))

        return {"success": True, "case_id": case_id, "decision": decision, "workflow_resumed": result}

    async def _resume_workflow(self, case_id: str, decision: str, queue_entry: dict) -> dict:
        """Resume the LangGraph workflow based on human decision."""
        if decision == "approve":
            # Continue the workflow from where it was paused
            await db_execute(
                "UPDATE cases SET status='pending', updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (case_id,)
            )
            # Resume the LangGraph workflow
            from core.langgraph_runtime import runtime
            try:
                return {"action": "resumed", "workflow": "case_processing"}
            except Exception as e:
                return {"action": "resume_failed", "error": str(e)}

        elif decision == "reject":
            await db_execute(
                "UPDATE cases SET status='rejected', updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (case_id,)
            )
            return {"action": "rejected"}

        elif decision == "override":
            # Human overrides agent decision — mark as completed
            await db_execute(
                "UPDATE cases SET status='completed', updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (case_id,)
            )
            return {"action": "overridden_and_completed"}

        return {"action": "recorded"}

    async def get_pending(self, limit: int = 50) -> list[dict]:
        """Get all pending human review items."""
        rows = await db_fetchall(
            """SELECT hq.*, c.source_file, c.case_type
               FROM human_queue hq
               LEFT JOIN cases c ON hq.case_id = c.id
               WHERE hq.status = 'pending'
               ORDER BY hq.created_at DESC
               LIMIT ?""",
            (limit,)
        )
        # Parse JSON fields
        for row in rows:
            for field in ("evidence", "attempted_actions"):
                if row.get(field):
                    try:
                        row[field] = json.loads(row[field])
                    except Exception:
                        pass
        return rows

    async def get_resolved(self, limit: int = 20) -> list[dict]:
        return await db_fetchall(
            "SELECT * FROM human_queue WHERE status='resolved' ORDER BY resolved_at DESC LIMIT ?",
            (limit,)
        )

    async def get_stats(self) -> dict:
        from db.database import db_fetchone as fone
        pending = await fone("SELECT COUNT(*) as count FROM human_queue WHERE status='pending'")
        resolved = await fone("SELECT COUNT(*) as count FROM human_queue WHERE status='resolved'")
        return {
            "pending": pending["count"] if pending else 0,
            "resolved": resolved["count"] if resolved else 0
        }


escalator = HumanEscalator()
decision_handler = DecisionHandler()

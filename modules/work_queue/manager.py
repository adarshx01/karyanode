"""
KARYA Node — Work Queue Manager
Manages the full case lifecycle:
Pending → Processing → Waiting → Completed → Failed → Human Review
Persists across restarts via SQLite.
"""
import uuid
import json
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Optional
from core.config import settings
from core.audit import audit
from core.langgraph_runtime import runtime
from db.database import db_execute, db_fetchall, db_fetchone

_broadcaster = None

def set_broadcaster(fn):
    global _broadcaster
    _broadcaster = fn


class WorkQueueManager:
    """
    Central work queue. Processes cases sequentially or as controlled batches.
    Survives application restarts.
    """

    VALID_STATUSES = ("pending", "processing", "waiting", "completed", "failed", "human_review")

    async def enqueue_file(self, file_path: str, case_type: str = "disaster_relief") -> str:
        """Add a single file to the work queue. Returns case_id."""
        case_id = str(uuid.uuid4())
        path = Path(file_path)

        await db_execute(
            """INSERT INTO cases (id, source_file, case_type, status, created_at)
               VALUES (?, ?, ?, 'pending', CURRENT_TIMESTAMP)""",
            (case_id, str(path), case_type)
        )
        await audit.log("work_queue", "enqueue", "info", case_id, {"file": str(path)})
        await self._broadcast_queue_update()
        return case_id

    async def enqueue_directory(self, dir_path: str) -> list[str]:
        """Scan a directory and enqueue all processable files."""
        path = Path(dir_path)
        case_ids = []
        supported_extensions = {".pdf", ".png", ".jpg", ".jpeg", ".csv", ".xlsx", ".xls", ".txt"}

        for file in path.rglob("*"):
            if file.is_file() and file.suffix.lower() in supported_extensions:
                cid = await self.enqueue_file(str(file))
                case_ids.append(cid)

        await audit.log("work_queue", "batch_enqueue", "info", None,
                       {"directory": dir_path, "count": len(case_ids)})
        return case_ids

    async def process_next(self) -> Optional[dict]:
        """Process the next pending case from the queue."""
        case = await db_fetchone(
            "SELECT * FROM cases WHERE status='pending' ORDER BY priority DESC, created_at ASC LIMIT 1"
        )
        if not case:
            return None

        case_id = case["id"]
        await self.update_status(case_id, "processing")
        await audit.observe("work_queue", f"Processing case {case_id}", case_id)

        try:
            result = await runtime.run_case(
                case_id=case_id,
                source_file=case["source_file"],
                raw_data=json.loads(case.get("data") or "{}")
            )
            return result
        except Exception as e:
            await self.update_status(case_id, "failed")
            await audit.error("work_queue", "process_case", str(e), case_id)
            return {"case_id": case_id, "status": "failed", "error": str(e)}

    async def process_batch(self, max_concurrent: int = 3) -> dict:
        """Process all pending cases, up to max_concurrent at once."""
        pending = await db_fetchall(
            "SELECT id FROM cases WHERE status='pending' ORDER BY priority DESC, created_at ASC"
        )
        results = {"total": len(pending), "processed": 0, "failed": 0}

        semaphore = asyncio.Semaphore(max_concurrent)

        async def process_one(case_id: str):
            async with semaphore:
                case = await db_fetchone("SELECT * FROM cases WHERE id=?", (case_id,))
                if case:
                    try:
                        await runtime.run_case(case_id, case["source_file"])
                        results["processed"] += 1
                    except Exception as e:
                        results["failed"] += 1
                        await audit.error("work_queue", "batch_process", str(e), case_id)

        tasks = [process_one(c["id"]) for c in pending]
        await asyncio.gather(*tasks)
        return results

    async def update_status(self, case_id: str, status: str, details: dict = None):
        """Update case status and broadcast to UI."""
        if status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid status: {status}")
        await db_execute(
            "UPDATE cases SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (status, case_id)
        )
        await audit.log("work_queue", f"status_change:{status}", "info", case_id, details)
        await self._broadcast_queue_update()

    async def get_queue(self, status: str = None, limit: int = 50) -> list[dict]:
        """Get cases from the queue, optionally filtered by status."""
        if status:
            return await db_fetchall(
                "SELECT * FROM cases WHERE status=? ORDER BY created_at DESC LIMIT ?",
                (status, limit)
            )
        return await db_fetchall(
            "SELECT * FROM cases ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )

    async def get_stats(self) -> dict:
        """Queue statistics for the dashboard."""
        rows = await db_fetchall(
            "SELECT status, COUNT(*) as count FROM cases GROUP BY status"
        )
        stats = {r["status"]: r["count"] for r in rows}
        stats["total"] = sum(stats.values())
        return stats

    async def retry_failed(self) -> int:
        """Reset failed cases back to pending for retry."""
        await db_execute(
            "UPDATE cases SET status='pending', retry_count=retry_count+1 WHERE status='failed'"
        )
        await self._broadcast_queue_update()
        rows = await db_fetchall("SELECT COUNT(*) as count FROM cases WHERE status='pending'")
        return rows[0]["count"] if rows else 0

    async def _broadcast_queue_update(self):
        """Send queue stats to all connected WebSocket clients."""
        if _broadcaster:
            stats = await self.get_stats()
            await _broadcaster(json.dumps({"type": "queue_update", "stats": stats}))


queue_manager = WorkQueueManager()

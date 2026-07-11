"""
KARYA Node — Database Layer
SQLite via aiosqlite with async SQLAlchemy for all workflow state.
"""
import asyncio
from datetime import datetime
from typing import Optional, Any
import aiosqlite
import json

DB_PATH = "karya_node.db"

CREATE_TABLES_SQL = """
-- Work Queue Cases
CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    source_file TEXT,
    case_type TEXT DEFAULT 'disaster_relief',
    status TEXT DEFAULT 'pending',
    priority INTEGER DEFAULT 5,
    applicant_name TEXT,
    applicant_id TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    processed_at TIMESTAMP,
    data JSON,
    errors JSON,
    retry_count INTEGER DEFAULT 0,
    assigned_workflow TEXT
);

-- Audit Log
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    case_id TEXT,
    module TEXT,
    action TEXT,
    status TEXT,
    details JSON,
    evidence_refs JSON,
    duration_ms INTEGER
);

-- Human Review Queue
CREATE TABLE IF NOT EXISTS human_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT,
    reason TEXT,
    evidence JSON,
    attempted_actions JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP,
    decision TEXT,
    decision_by TEXT,
    status TEXT DEFAULT 'pending'
);

-- Offline Sync Queue
CREATE TABLE IF NOT EXISTS sync_queue (
    id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE,
    action_type TEXT,
    payload JSON,
    target_url TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    scheduled_at TIMESTAMP,
    attempted_at TIMESTAMP,
    status TEXT DEFAULT 'queued',
    retry_count INTEGER DEFAULT 0,
    result JSON
);

-- Module Registry (enable/disable features)
CREATE TABLE IF NOT EXISTS module_registry (
    module_name TEXT PRIMARY KEY,
    enabled BOOLEAN DEFAULT TRUE,
    config JSON,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Memory / Learned Corrections
CREATE TABLE IF NOT EXISTS memory_store (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_type TEXT,
    key TEXT,
    value TEXT,
    context JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    use_count INTEGER DEFAULT 0
);

-- Server Connections
CREATE TABLE IF NOT EXISTS server_connections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    host TEXT,
    port INTEGER DEFAULT 22,
    username TEXT,
    auth_type TEXT DEFAULT 'key',
    key_path TEXT,
    password_encrypted TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_connected TIMESTAMP,
    status TEXT DEFAULT 'disconnected'
);

-- Browser Sessions
CREATE TABLE IF NOT EXISTS browser_sessions (
    id TEXT PRIMARY KEY,
    session_type TEXT,
    url TEXT,
    status TEXT DEFAULT 'pending',
    task_description TEXT,
    result JSON,
    recording_path TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP
);

-- Code Projects
CREATE TABLE IF NOT EXISTS code_projects (
    id TEXT PRIMARY KEY,
    name TEXT,
    repo_url TEXT,
    local_path TEXT,
    language TEXT,
    status TEXT DEFAULT 'idle',
    last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    config JSON
);

-- Video Generation Jobs
CREATE TABLE IF NOT EXISTS video_jobs (
    id TEXT PRIMARY KEY,
    title TEXT,
    topic TEXT,
    script TEXT,
    status TEXT DEFAULT 'pending',
    output_path TEXT,
    duration_seconds INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    metadata JSON
);

-- Model Training Jobs (StratifyLabs)
CREATE TABLE IF NOT EXISTS training_jobs (
    id TEXT PRIMARY KEY,
    task TEXT,
    model_name TEXT,
    dataset_path TEXT,
    epochs INTEGER DEFAULT 50,
    image_size INTEGER DEFAULT 640,
    batch_size INTEGER DEFAULT 16,
    learning_rate REAL DEFAULT 0.001,
    optimizer TEXT DEFAULT 'adam',
    status TEXT DEFAULT 'pending',
    result JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP
);
""";

_db: Optional[aiosqlite.Connection] = None

async def get_db() -> aiosqlite.Connection:
    global _db
    if _db is None:
        _db = await aiosqlite.connect(DB_PATH)
        _db.row_factory = aiosqlite.Row
        await _db.execute("PRAGMA journal_mode=WAL")
        await _db.execute("PRAGMA foreign_keys=ON")
        await _db.executescript(CREATE_TABLES_SQL)
        await _db.commit()
    return _db

async def close_db():
    global _db
    if _db:
        await _db.close()
        _db = None

async def db_execute(sql: str, params: tuple = ()) -> Any:
    db = await get_db()
    async with db.execute(sql, params) as cursor:
        await db.commit()
        return cursor.lastrowid

async def db_fetchall(sql: str, params: tuple = ()) -> list[dict]:
    db = await get_db()
    async with db.execute(sql, params) as cursor:
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

async def db_fetchone(sql: str, params: tuple = ()) -> Optional[dict]:
    db = await get_db()
    async with db.execute(sql, params) as cursor:
        row = await cursor.fetchone()
        return dict(row) if row else None

async def init_module_registry():
    """Seed default module states."""
    from core.config import settings
    db = await get_db()
    for module in settings.DEFAULT_ENABLED_MODULES:
        await db.execute(
            "INSERT OR IGNORE INTO module_registry (module_name, enabled) VALUES (?, ?)",
            (module, True)
        )
    await db.commit()

async def is_module_enabled(module_name: str) -> bool:
    row = await db_fetchone(
        "SELECT enabled FROM module_registry WHERE module_name = ?",
        (module_name,)
    )
    return row["enabled"] if row else True

async def set_module_enabled(module_name: str, enabled: bool):
    db = await get_db()
    await db.execute(
        """INSERT INTO module_registry (module_name, enabled, updated_at)
           VALUES (?, ?, CURRENT_TIMESTAMP)
           ON CONFLICT(module_name) DO UPDATE SET enabled=excluded.enabled, updated_at=excluded.updated_at""",
        (module_name, enabled)
    )
    await db.commit()

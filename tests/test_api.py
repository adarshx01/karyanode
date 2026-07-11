"""
KARYA Node — API Integration Tests
Tests the FastAPI endpoints via httpx's async test client.
"""
import asyncio
import os
import sys
import pytest
import pytest_asyncio

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


@pytest_asyncio.fixture
async def client():
    """Create async test client for the FastAPI app."""
    from httpx import AsyncClient, ASGITransport
    from main import app
    from db.database import get_db, init_module_registry

    await get_db()
    await init_module_registry()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    from db.database import close_db
    await close_db()


# ── Health & Root ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_root(client):
    r = await client.get("/")
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == "KARYA Node"
    assert data["status"] == "running"


@pytest.mark.asyncio
async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "healthy"
    assert "agent" in data
    assert "queue" in data


# ── Agent API ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_agent_status_endpoint(client):
    r = await client.get("/api/agent/status")
    assert r.status_code == 200
    data = r.json()
    assert "active_model" in data


@pytest.mark.asyncio
async def test_connectivity_endpoint(client):
    r = await client.get("/api/agent/connectivity")
    assert r.status_code == 200
    data = r.json()
    assert "online" in data


# ── Queue API ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_queue_stats(client):
    r = await client.get("/api/queue/stats")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_queue_list(client):
    r = await client.get("/api/queue/")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@pytest.mark.asyncio
async def test_process_next_empty(client):
    r = await client.post("/api/queue/process-next")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_retry_failed(client):
    r = await client.post("/api/queue/retry-failed")
    assert r.status_code == 200


# ── Human Queue API ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_human_queue(client):
    r = await client.get("/api/human/queue")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@pytest.mark.asyncio
async def test_human_stats(client):
    r = await client.get("/api/human/stats")
    assert r.status_code == 200
    data = r.json()
    assert "pending" in data


# ── Audit API ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_audit_timeline(client):
    r = await client.get("/api/audit/timeline")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@pytest.mark.asyncio
async def test_audit_timeline_filtered(client):
    r = await client.get("/api/audit/timeline?module=system&limit=10")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_audit_stats(client):
    r = await client.get("/api/audit/stats")
    assert r.status_code == 200


# ── Server Manager API ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_local_stats(client):
    r = await client.get("/api/server/local/stats")
    assert r.status_code == 200


# ── Modules API ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_modules_list(client):
    r = await client.get("/api/modules/")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@pytest.mark.asyncio
async def test_module_toggle(client):
    r = await client.post("/api/modules/browser/enable")
    assert r.status_code == 200
    data = r.json()
    assert data["enabled"] is True


# ── Demo API ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_generate_demo_cases(client):
    r = await client.post("/api/demo/generate-cases", json={"count": 5})
    assert r.status_code == 200
    data = r.json()
    assert data["generated"] == 5


# ── Windows App API ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_windows_records(client):
    r = await client.get("/api/windows/records")
    assert r.status_code == 200


# ── Creators Hub / Video API ──────────────────────────────────────────────

@pytest.mark.asyncio
async def test_video_jobs_list(client):
    r = await client.get("/api/creators/jobs")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


# ── Coding Agent API ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_terminal_history(client):
    r = await client.get("/api/coding/terminal-history")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@pytest.mark.asyncio
async def test_coding_projects(client):
    r = await client.get("/api/coding/projects")
    assert r.status_code == 200

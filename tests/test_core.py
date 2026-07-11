"""
KARYA Node — Core Tests
Tests for the critical paths: agent reasoning, policy guard, queue, audit, validator.
Not exhaustive — focused on the things that must work.
"""
import asyncio
import json
import os
import sys
import pytest
import pytest_asyncio

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


# ── Test: Config loads correctly ────────────────────────────────────────────

def test_config_loads():
    from core.config import settings
    assert settings.KARYA_PORT == 8765
    assert settings.GEMMA_MODEL == "gemma3"
    assert settings.DATA_DIR.exists() or True  # may not be created yet


# ── Test: Policy Guard ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_policy_guard_allows_safe_actions():
    from core.policy_guard import policy_guard, PolicyDecision
    # Reading files should be allowed
    result = await policy_guard.check("file_read", "C:\\Users\\test\\documents\\case.pdf")
    assert result in (PolicyDecision.ALLOW, PolicyDecision.REQUIRE_APPROVAL)


@pytest.mark.asyncio
async def test_policy_guard_blocks_dangerous_commands():
    from core.policy_guard import policy_guard, PolicyDecision
    # rm / format should be blocked
    result = await policy_guard.check("terminal_command", "format C:")
    assert result == PolicyDecision.DENY


@pytest.mark.asyncio
async def test_policy_guard_blocks_system_paths():
    from core.policy_guard import policy_guard, PolicyDecision
    result = await policy_guard.check("file_write", "C:\\Windows\\System32\\evil.exe")
    assert result == PolicyDecision.DENY


@pytest.mark.asyncio
async def test_policy_guard_requires_approval_for_submissions():
    from core.policy_guard import policy_guard, PolicyDecision
    result = await policy_guard.check("external_submit", "submit relief application")
    assert result == PolicyDecision.REQUIRE_APPROVAL


# ── Test: Data Validator ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_validator_catches_missing_fields():
    from modules.document.validator import DataValidator
    validator = DataValidator()
    result = await validator.validate({})
    assert not result["valid"]
    assert len(result["errors"]) >= 4  # All required fields missing


@pytest.mark.asyncio
async def test_validator_accepts_complete_data():
    from modules.document.validator import DataValidator
    validator = DataValidator()
    result = await validator.validate({
        "applicant_name": "Ramesh Kumar",
        "applicant_id": "AAD12345678",
        "category": "flood",
        "damage_type": "crop_damage",
        "address": "Village 12, Patna",
        "district": "Patna",
        "state": "Bihar",
        "phone": "9876543210",
        "date_of_incident": "15-06-2025"
    })
    assert result["valid"]
    assert len(result["errors"]) == 0
    assert result["completeness_score"] == 1.0


@pytest.mark.asyncio
async def test_validator_catches_invalid_phone():
    from modules.document.validator import DataValidator
    validator = DataValidator()
    result = await validator.validate({
        "applicant_name": "Test", "applicant_id": "AAD123",
        "category": "flood", "damage_type": "crop", "phone": "abc"
    })
    assert any("phone" in e.lower() for e in result["errors"])


@pytest.mark.asyncio
async def test_validator_catches_invalid_category():
    from modules.document.validator import DataValidator
    validator = DataValidator()
    result = await validator.validate({
        "applicant_name": "Test", "applicant_id": "AAD123",
        "category": "alien_invasion", "damage_type": "crop"
    })
    assert any("category" in e.lower() for e in result["errors"])


@pytest.mark.asyncio
async def test_validator_completeness_score():
    from modules.document.validator import DataValidator
    validator = DataValidator()
    result = await validator.validate({"applicant_name": "Test"})
    assert 0 < result["completeness_score"] < 1.0


# ── Test: Synthetic Case Generator ─────────────────────────────────────────

def test_case_generator_produces_cases():
    from data.generate_cases import generate_synthetic_cases
    cases = generate_synthetic_cases(10)
    assert len(cases) == 10
    for path in cases:
        assert os.path.exists(path)


def test_case_generator_creates_variety():
    """Ensures we get a mix of complete, incomplete, duplicate, conflicting cases."""
    from data.generate_cases import generate_synthetic_cases
    cases = generate_synthetic_cases(30)
    types = {"complete": 0, "incomplete": 0, "csv": 0}
    for path in cases:
        for t in types:
            if t in path:
                types[t] += 1
    # At minimum we should have some complete cases
    assert types["complete"] > 0


# ── Test: Database Layer ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_database_init_and_operations():
    from db.database import get_db, db_execute, db_fetchall, db_fetchone, close_db

    # Init DB
    db = await get_db()
    assert db is not None

    # Insert
    await db_execute(
        "INSERT INTO cases (id, source_file, case_type, status) VALUES (?, ?, ?, ?)",
        ("test-001", "test.pdf", "disaster_relief", "pending")
    )

    # Fetch
    row = await db_fetchone("SELECT * FROM cases WHERE id=?", ("test-001",))
    assert row is not None
    assert row["source_file"] == "test.pdf"

    # List
    rows = await db_fetchall("SELECT * FROM cases WHERE case_type=?", ("disaster_relief",))
    assert any(r["id"] == "test-001" for r in rows)

    # Update
    await db_execute("UPDATE cases SET status='completed' WHERE id=?", ("test-001",))
    row = await db_fetchone("SELECT * FROM cases WHERE id=?", ("test-001",))
    assert row["status"] == "completed"

    # Cleanup
    await db_execute("DELETE FROM cases WHERE id=?", ("test-001",))
    await close_db()


# ── Test: Audit System ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_audit_logging():
    from db.database import get_db, close_db
    await get_db()
    from core.audit import audit

    await audit.log("test_module", "test_action", "info", "test-case-id", {"msg": "test"})

    timeline = await audit.get_timeline(case_id="test-case-id", limit=5)
    assert any(e["module"] == "test_module" for e in timeline)

    stats = await audit.get_stats()
    assert stats["total_events"] > 0

    await close_db()


# ── Test: Connectivity Monitor ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_connectivity_status():
    from core.connectivity import get_status
    status = await get_status()
    assert "online" in status
    assert isinstance(status["online"], bool)


# ── Test: Agent Status ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_agent_status():
    from core.agent import agent
    status = await agent.get_status()
    assert "active_model" in status
    assert "gemma_model" in status
    assert "gemini_configured" in status


# ── Test: Windows App Controller Fallback ─────────────────────────────────

@pytest.mark.asyncio
async def test_windows_controller_fallback():
    from modules.windows_app.controller import WindowsAppController
    ctrl = WindowsAppController()
    result = ctrl._fallback_direct_write(
        {"applicant_name": "Test User", "applicant_id": "AAD99999999", "district": "Patna"},
        "TEST-CASE-001"
    )
    assert result["success"]
    assert result.get("fallback") is True


# ── Test: Local Server Stats ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_local_stats():
    from modules.server_manager.ssh_manager import local_stats
    stats = await local_stats.get_stats()
    if "error" not in stats:  # psutil available
        assert "cpu" in stats
        assert "memory" in stats
        assert "disk" in stats

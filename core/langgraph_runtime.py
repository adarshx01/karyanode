"""
KARYA Node — LangGraph Workflow Runtime
Durable multi-step workflow execution with SQLite checkpointing.
Implements the full case processing pipeline with crash recovery.
"""
import json
import uuid
from typing import Any, TypedDict, Annotated
from datetime import datetime

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver

from core.config import settings
from core.audit import audit
from core.agent import agent
from core.policy_guard import policy_guard, PolicyDecision
from db.database import db_execute, db_fetchone, db_fetchall


# ─── Workflow State ────────────────────────────────────────────────────────────

class CaseState(TypedDict):
    case_id: str
    source_file: str
    raw_data: dict
    extracted_data: dict
    validation_errors: list
    windows_app_entered: bool
    verification_passed: bool
    escalated: bool
    escalation_reason: str
    retry_count: int
    status: str
    evidence_refs: list
    agent_reasoning: list


# ─── Workflow Nodes ────────────────────────────────────────────────────────────

async def node_extract(state: CaseState) -> CaseState:
    """Extract structured data from source documents."""
    case_id = state["case_id"]
    await audit.observe("workflow", f"Extracting data from {state['source_file']}", case_id)

    from modules.document.extractor import DocumentExtractor
    extractor = DocumentExtractor()

    try:
        extracted = await extractor.extract(state["source_file"])
        state["extracted_data"] = extracted
        state["evidence_refs"] = [state["source_file"]]
        await audit.act("workflow", "extract", state["source_file"], case_id, result=f"Extracted {len(extracted)} fields")
    except Exception as e:
        state["validation_errors"] = [f"Extraction failed: {str(e)}"]
        state["status"] = "failed"
        await audit.error("workflow", "extract", str(e), case_id)

    return state


async def node_validate(state: CaseState) -> CaseState:
    """Validate extracted data for completeness and conflicts."""
    case_id = state["case_id"]
    await audit.observe("workflow", "Validating extracted data", case_id)

    from modules.document.validator import DataValidator
    validator = DataValidator()

    validation = await validator.validate(state["extracted_data"])
    state["validation_errors"] = validation.get("errors", [])

    if validation.get("is_duplicate"):
        state["escalated"] = True
        state["escalation_reason"] = f"Duplicate case detected: {validation.get('duplicate_of')}"
        state["status"] = "human_review"
        await audit.escalate("workflow", state["escalation_reason"], state["extracted_data"], case_id)
        return state

    if validation.get("has_conflicts"):
        state["escalated"] = True
        state["escalation_reason"] = f"Conflicting information: {validation.get('conflict_details')}"
        state["status"] = "human_review"
        await audit.escalate("workflow", state["escalation_reason"], state["extracted_data"], case_id)
        return state

    # Ask Gemma to reason about the case
    reasoning = await agent.reason(
        "Assess this disaster relief application for completeness and validity. Should it proceed or be escalated?",
        context={"extracted_data": state["extracted_data"], "validation": validation},
        case_id=case_id
    )
    state["agent_reasoning"].append(reasoning)

    if reasoning.get("escalate") or reasoning.get("confidence", 1.0) < 0.7:
        state["escalated"] = True
        state["escalation_reason"] = reasoning.get("escalation_reason", "Low confidence in data quality")
        state["status"] = "human_review"
        await audit.escalate("workflow", state["escalation_reason"], reasoning, case_id)
        return state

    state["status"] = "validated"
    await audit.verify("workflow", "validation", True, case_id, {"fields_ok": len(state["extracted_data"])})
    return state


async def node_enter_windows_app(state: CaseState) -> CaseState:
    """Enter validated data into the Windows legacy application."""
    case_id = state["case_id"]
    await audit.observe("workflow", "Entering data into Windows application", case_id)

    # Policy check
    decision = await policy_guard.check("app_launch", "karya_legacy_app.py", case_id=case_id)
    if decision == PolicyDecision.DENY:
        state["status"] = "failed"
        await audit.error("workflow", "windows_app", "Policy denied app access", case_id)
        return state

    from modules.windows_app.controller import WindowsAppController
    controller = WindowsAppController()

    try:
        result = await controller.enter_case(state["extracted_data"], case_id)
        state["windows_app_entered"] = result.get("success", False)
        if state["windows_app_entered"]:
            await audit.act("workflow", "windows_enter", "legacy_app", case_id, result=result)
            state["status"] = "entered"
        else:
            state["retry_count"] += 1
            await audit.error("workflow", "windows_enter", str(result.get("error")), case_id)
            if state["retry_count"] >= 3:
                state["escalated"] = True
                state["escalation_reason"] = f"Windows app entry failed after 3 retries: {result.get('error')}"
                state["status"] = "human_review"
    except Exception as e:
        state["retry_count"] += 1
        await audit.retry("workflow", "windows_enter", state["retry_count"], str(e), case_id)
        if state["retry_count"] >= 3:
            state["escalated"] = True
            state["escalation_reason"] = f"Windows app crashed repeatedly: {str(e)}"
            state["status"] = "human_review"

    return state


async def node_verify(state: CaseState) -> CaseState:
    """Independent verification of entered data."""
    case_id = state["case_id"]
    await audit.observe("workflow", "Running independent verification", case_id)

    from core.verifier import IndependentVerifier
    verifier = IndependentVerifier()

    result = await verifier.verify(
        source_data=state["extracted_data"],
        case_id=case_id
    )

    state["verification_passed"] = result.get("passed", False)
    if state["verification_passed"]:
        state["status"] = "completed"
        await audit.verify("workflow", "independent_verify", True, case_id, result)
        await audit.complete("workflow", "Case fully processed and verified", case_id, state["evidence_refs"])
    else:
        state["escalated"] = True
        state["escalation_reason"] = f"Verification failed: {result.get('discrepancies')}"
        state["status"] = "human_review"
        await audit.verify("workflow", "independent_verify", False, case_id, result)
        await audit.escalate("workflow", state["escalation_reason"], result, case_id)

    return state


async def node_escalate(state: CaseState) -> CaseState:
    """Route to human review queue."""
    from modules.human_queue.escalator import HumanEscalator
    escalator = HumanEscalator()
    await escalator.escalate(
        case_id=state["case_id"],
        reason=state["escalation_reason"],
        evidence=state["extracted_data"],
        attempted_actions=state["agent_reasoning"]
    )
    return state


# ─── Routing ──────────────────────────────────────────────────────────────────

def route_after_validate(state: CaseState) -> str:
    if state.get("escalated"):
        return "escalate"
    if state.get("validation_errors") and len(state["validation_errors"]) > 0:
        return "escalate"
    return "enter_windows_app"


def route_after_windows(state: CaseState) -> str:
    if state.get("escalated"):
        return "escalate"
    if not state.get("windows_app_entered"):
        return "escalate"
    return "verify"


def route_after_verify(state: CaseState) -> str:
    if state.get("escalated"):
        return "escalate"
    return END


# ─── Build Graph ──────────────────────────────────────────────────────────────

def build_case_workflow() -> StateGraph:
    workflow = StateGraph(CaseState)

    workflow.add_node("extract", node_extract)
    workflow.add_node("validate", node_validate)
    workflow.add_node("enter_windows_app", node_enter_windows_app)
    workflow.add_node("verify", node_verify)
    workflow.add_node("escalate", node_escalate)

    workflow.set_entry_point("extract")
    workflow.add_edge("extract", "validate")
    workflow.add_conditional_edges("validate", route_after_validate)
    workflow.add_conditional_edges("enter_windows_app", route_after_windows)
    workflow.add_conditional_edges("verify", route_after_verify)
    workflow.add_edge("escalate", END)

    return workflow


class WorkflowRuntime:
    """Manages LangGraph workflow execution with SQLite checkpointing."""

    def __init__(self):
        self._checkpointer = None
        self._app = None

    def _get_checkpointer(self):
        if self._checkpointer is None:
            import sqlite3
            conn = sqlite3.connect(settings.LANGGRAPH_DB, check_same_thread=False)
            self._checkpointer = SqliteSaver(conn)
        return self._checkpointer

    def _get_app(self):
        if self._app is None:
            workflow = build_case_workflow()
            self._app = workflow.compile(checkpointer=self._get_checkpointer())
        return self._app

    async def run_case(self, case_id: str, source_file: str, raw_data: dict = None) -> dict:
        """Run the full case workflow with checkpointing."""
        app = self._get_app()

        initial_state: CaseState = {
            "case_id": case_id,
            "source_file": source_file,
            "raw_data": raw_data or {},
            "extracted_data": {},
            "validation_errors": [],
            "windows_app_entered": False,
            "verification_passed": False,
            "escalated": False,
            "escalation_reason": "",
            "retry_count": 0,
            "status": "processing",
            "evidence_refs": [],
            "agent_reasoning": []
        }

        config = {"configurable": {"thread_id": case_id}}

        # Update DB status
        await db_execute(
            "UPDATE cases SET status='processing', updated_at=CURRENT_TIMESTAMP, assigned_workflow=? WHERE id=?",
            (case_id, case_id)
        )

        try:
            final_state = await app.ainvoke(initial_state, config)

            # Update final status in DB
            await db_execute(
                """UPDATE cases
                   SET status=?, updated_at=CURRENT_TIMESTAMP, processed_at=CURRENT_TIMESTAMP,
                       data=?, errors=?
                   WHERE id=?""",
                (
                    final_state.get("status", "completed"),
                    json.dumps(final_state.get("extracted_data", {})),
                    json.dumps(final_state.get("validation_errors", [])),
                    case_id
                )
            )
            return final_state
        except Exception as e:
            await db_execute(
                "UPDATE cases SET status='failed', errors=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (json.dumps([str(e)]), case_id)
            )
            await audit.error("workflow", "run_case", str(e), case_id)
            raise

    async def resume_case(self, case_id: str) -> dict:
        """Resume a workflow from its last checkpoint after a crash."""
        app = self._get_app()
        config = {"configurable": {"thread_id": case_id}}
        await audit.recover("workflow", "crash", "resume_from_checkpoint", case_id)
        # LangGraph will automatically resume from the last checkpoint
        final_state = await app.ainvoke(None, config)
        return final_state

    async def get_workflow_state(self, case_id: str) -> dict:
        """Get the current workflow state for a case."""
        app = self._get_app()
        config = {"configurable": {"thread_id": case_id}}
        try:
            state = app.get_state(config)
            return {"state": state.values if state else {}, "next": list(state.next) if state else []}
        except Exception:
            return {}


runtime = WorkflowRuntime()

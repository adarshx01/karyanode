"""
KARYA Node — FastAPI Main Application
Entry point for the backend. Mounts all routes, WebSockets, and CORS.
"""
import asyncio
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from db.database import get_db, init_module_registry, close_db
from core.audit import audit, set_broadcaster as set_audit_broadcaster
from api.websockets import manager
from core.connectivity import connectivity_monitor


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    # Initialize DB
    await get_db()
    await init_module_registry()

    # Wire up WebSocket broadcaster to audit and queue
    async def broadcast(msg: str):
        await manager.broadcast(msg)

    set_audit_broadcaster(broadcast)

    from modules.work_queue.manager import set_broadcaster as set_queue_broadcaster
    set_queue_broadcaster(broadcast)

    from modules.human_queue.escalator import set_broadcaster as set_human_broadcaster
    set_human_broadcaster(broadcast)

    await audit.log("system", "startup", "info", details={
        "message": "KARYA Node started",
        "version": "1.0.0"
    })

    # Start connectivity monitor in background
    asyncio.create_task(connectivity_monitor())

    yield

    # Shutdown
    await audit.log("system", "shutdown", "info", details={"message": "KARYA Node shutting down"})
    await close_db()


app = FastAPI(
    title="KARYA Node API",
    description="Windows-native autonomous operations agent",
    version="1.0.0",
    lifespan=lifespan
)

# CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── WebSocket endpoint ────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    await audit.log("system", "ws_connect", "info", details={"clients": manager.connection_count()})
    try:
        while True:
            data = await websocket.receive_text()
            # Handle client messages
            try:
                msg = json.loads(data)
                await handle_ws_message(msg, websocket)
            except Exception:
                pass
    except WebSocketDisconnect:
        manager.disconnect(websocket)


async def handle_ws_message(msg: dict, ws: WebSocket):
    """Handle incoming WebSocket messages from React frontend."""
    msg_type = msg.get("type")

    if msg_type == "ping":
        await manager.send_personal(ws, json.dumps({"type": "pong"}))

    elif msg_type == "agent_stream":
        # Stream agent reasoning
        from core.agent import agent
        async for token in agent.stream_reason(
            msg.get("prompt", ""),
            context=msg.get("context", {}),
            case_id=msg.get("case_id")
        ):
            await manager.send_personal(ws, json.dumps({"type": "token", "data": token}))
        await manager.send_personal(ws, json.dumps({"type": "stream_end"}))


# ─── API Routes ───────────────────────────────────────────────────────────────

# Agent routes
from fastapi import APIRouter
from core.agent import agent as core_agent
from core.connectivity import get_status as get_connectivity

agent_router = APIRouter(prefix="/api/agent", tags=["agent"])

@agent_router.get("/status")
async def agent_status():
    return await core_agent.get_status()

@agent_router.get("/connectivity")
async def connectivity_status():
    return await get_connectivity()

@agent_router.post("/reason")
async def agent_reason(body: dict):
    return await core_agent.reason(
        body.get("prompt", ""),
        context=body.get("context", {}),
        case_id=body.get("case_id")
    )

app.include_router(agent_router)

# Work Queue routes
from modules.work_queue.manager import queue_manager

queue_router = APIRouter(prefix="/api/queue", tags=["work_queue"])

@queue_router.get("/")
async def get_queue(status: str = None, limit: int = 50):
    return await queue_manager.get_queue(status, limit)

@queue_router.get("/stats")
async def queue_stats():
    return await queue_manager.get_stats()

@queue_router.post("/enqueue")
async def enqueue_file(body: dict):
    case_id = await queue_manager.enqueue_file(body.get("file_path", ""), body.get("case_type", "disaster_relief"))
    return {"case_id": case_id}

@queue_router.post("/enqueue-directory")
async def enqueue_directory(body: dict):
    case_ids = await queue_manager.enqueue_directory(body.get("dir_path", ""))
    return {"case_ids": case_ids, "count": len(case_ids)}

@queue_router.post("/process-next")
async def process_next():
    result = await queue_manager.process_next()
    return result or {"message": "No pending cases"}

@queue_router.post("/process-batch")
async def process_batch(body: dict):
    return await queue_manager.process_batch(body.get("max_concurrent", 3))

@queue_router.post("/retry-failed")
async def retry_failed():
    count = await queue_manager.retry_failed()
    return {"retried": count}

app.include_router(queue_router)

# Browser routes
from modules.browser.automation import browser

browser_router = APIRouter(prefix="/api/browser", tags=["browser"])

@browser_router.post("/navigate")
async def browser_navigate(body: dict):
    return await browser.navigate(body.get("url", ""), case_id=body.get("case_id"))

@browser_router.post("/task")
async def browser_task(body: dict):
    return await browser.execute_task(body.get("task", ""), case_id=body.get("case_id"))

@browser_router.post("/new-tab")
async def browser_new_tab(body: dict):
    return await browser.new_tab(body.get("url", "about:blank"))

@browser_router.get("/sessions")
async def browser_sessions():
    return await browser.get_sessions()

@browser_router.delete("/session/{session_id}")
async def close_session(session_id: str):
    await browser.close_session(session_id)
    return {"closed": session_id}

app.include_router(browser_router)

# Coding Agent routes
from modules.coding_agent.agent import coding_agent

coding_router = APIRouter(prefix="/api/coding", tags=["coding_agent"])

@coding_router.post("/analyze")
async def analyze_repo(body: dict):
    return await coding_agent.analyze_repo(
        body.get("repo_path", "."),
        body.get("task", "")
    )

@coding_router.post("/execute")
async def execute_task(body: dict):
    return await coding_agent.execute_code_task(
        body.get("project_id", ""),
        body.get("task", ""),
        body.get("repo_path", ".")
    )

@coding_router.post("/terminal")
async def run_terminal(body: dict):
    return await coding_agent.run_terminal(
        body.get("command", ""),
        cwd=body.get("cwd", "."),
        timeout=body.get("timeout", 30)
    )

@coding_router.post("/test")
async def run_tests(body: dict):
    return await coding_agent.run_tests(body.get("repo_path", "."))

@coding_router.post("/commit")
async def git_commit(body: dict):
    return await coding_agent.git_commit(body.get("repo_path", "."), body.get("message", "feat: update"))

@coding_router.get("/terminal-history")
async def terminal_history():
    return await coding_agent.get_terminal_history()

@coding_router.get("/projects")
async def get_projects():
    return await coding_agent.get_projects()

app.include_router(coding_router)

# Creators Hub / Video Editor routes (Gemini Omni Flash)
from modules.creators_hub.video_generator import video_editor

creators_router = APIRouter(prefix="/api/creators", tags=["creators_hub"])

@creators_router.post("/generate")
async def generate_video(body: dict):
    mode = body.get("mode", "text_to_video")
    if mode == "image_to_video":
        return await video_editor.image_to_video(
            image_path=body.get("image_path", ""),
            prompt=body.get("topic", "")
        )
    return await video_editor.text_to_video(
        prompt=body.get("topic", ""),
        aspect_ratio=body.get("aspect_ratio", "16:9")
    )

@creators_router.post("/edit")
async def edit_video(body: dict):
    return await video_editor.edit_video(
        job_id=body.get("job_id", ""),
        edit_prompt=body.get("edit_prompt", "")
    )

@creators_router.post("/edit-uploaded")
async def edit_uploaded_video(body: dict):
    return await video_editor.edit_uploaded_video(
        video_path=body.get("video_path", ""),
        edit_prompt=body.get("edit_prompt", "")
    )

@creators_router.post("/pipeline")
async def pipeline_generate(body: dict):
    return await video_editor.image_gen_to_video(
        image_prompt=body.get("image_prompt", ""),
        video_prompt=body.get("video_prompt", "")
    )

@creators_router.post("/reference")
async def reference_video(body: dict):
    return await video_editor.reference_to_video(
        reference_images=body.get("images", []),
        prompt=body.get("prompt", "")
    )

@creators_router.get("/jobs")
async def get_jobs():
    return await video_editor.get_jobs()

@creators_router.get("/jobs/{job_id}")
async def get_job(job_id: str):
    return await video_editor.get_job(job_id)

@creators_router.post("/trending")
async def trending_topics(body: dict):
    return await video_editor.analyze_trending(body.get("category", "technology"))

app.include_router(creators_router)

# Server Manager routes
from modules.server_manager.ssh_manager import local_stats, ssh_manager, ai_advisor

server_router = APIRouter(prefix="/api/server", tags=["server_manager"])

@server_router.get("/local/stats")
async def local_server_stats():
    return await local_stats.get_stats()

@server_router.post("/ssh/connect")
async def ssh_connect(body: dict):
    return await ssh_manager.connect(
        host=body.get("host", "localhost"),
        port=body.get("port", 22),
        username=body.get("username", "root"),
        key_path=body.get("key_path"),
        password=body.get("password")
    )

@server_router.post("/ssh/execute")
async def ssh_execute(body: dict):
    return await ssh_manager.execute(body.get("connection_id", ""), body.get("command", ""))

@server_router.post("/ssh/service")
async def manage_service(body: dict):
    return await ssh_manager.manage_service(
        body.get("connection_id", ""),
        body.get("service", ""),
        body.get("action", "status")
    )

@server_router.post("/ai/analyze")
async def ai_analyze(body: dict):
    stats = await local_stats.get_stats()
    return await ai_advisor.analyze(stats, body.get("context", ""))

@server_router.post("/ai/diagnose")
async def ai_diagnose(body: dict):
    stats = await local_stats.get_stats()
    return await ai_advisor.diagnose_issue(body.get("issue", ""), stats)

app.include_router(server_router)

# Human Queue routes
from modules.human_queue.escalator import decision_handler

human_router = APIRouter(prefix="/api/human", tags=["human_queue"])

@human_router.get("/queue")
async def human_queue():
    return await decision_handler.get_pending()

@human_router.get("/resolved")
async def resolved_queue():
    return await decision_handler.get_resolved()

@human_router.get("/stats")
async def human_stats():
    return await decision_handler.get_stats()

@human_router.post("/decide/{entry_id}")
async def make_decision(entry_id: int, body: dict):
    return await decision_handler.resolve(
        entry_id,
        body.get("decision", "reject"),
        body.get("officer", "officer")
    )

app.include_router(human_router)

# Audit routes
from core.audit import audit as audit_log

audit_router = APIRouter(prefix="/api/audit", tags=["audit"])

@audit_router.get("/timeline")
async def audit_timeline(case_id: str = None, limit: int = 200, module: str = None):
    return await audit_log.get_timeline(case_id, limit, module)

@audit_router.get("/stats")
async def audit_stats():
    return await audit_log.get_stats()

app.include_router(audit_router)

# Windows App routes
from modules.windows_app.controller import WindowsAppController

windows_router = APIRouter(prefix="/api/windows", tags=["windows_app"])
_windows_controller = WindowsAppController()

@windows_router.post("/launch")
async def launch_app():
    success = await _windows_controller._launch_app()
    return {"launched": success}

@windows_router.get("/records")
async def get_records():
    return await _windows_controller.get_all_records()

@windows_router.post("/simulate-crash")
async def simulate_crash():
    await _windows_controller.simulate_crash()
    return {"crashed": True, "message": "Windows app crash simulated"}

app.include_router(windows_router)

# Screen Perception / Desktop Vision routes
from modules.desktop.screen_perception import screen

desktop_router = APIRouter(prefix="/api/desktop", tags=["desktop_agent"])

@desktop_router.post("/capture")
async def capture_screen(body: dict = {}):
    return await screen.capture_screen(body.get("region"))

@desktop_router.post("/analyze")
async def analyze_screen(body: dict):
    return await screen.analyze_screen(body.get("task"), body.get("screenshot_b64"))

@desktop_router.post("/find-element")
async def find_element(body: dict):
    return await screen.find_element(body.get("description", ""))

@desktop_router.post("/monitor")
async def monitor_change(body: dict):
    return await screen.monitor_for_change(
        region=body.get("region"),
        interval_seconds=body.get("interval", 2),
        max_wait=body.get("max_wait", 30),
        description=body.get("description", "any change")
    )

@desktop_router.post("/click")
async def desktop_click(body: dict):
    return await screen.click(
        x_percent=body.get("x_percent"), y_percent=body.get("y_percent"),
        x=body.get("x"), y=body.get("y"),
        button=body.get("button", "left"), double=body.get("double", False)
    )

@desktop_router.post("/type")
async def desktop_type(body: dict):
    return await screen.type_text(body.get("text", ""))

@desktop_router.post("/press")
async def desktop_press(body: dict):
    return await screen.press_keys(body.get("keys", ""))

@desktop_router.post("/scroll")
async def desktop_scroll(body: dict):
    return await screen.scroll(body.get("amount", -500))

@desktop_router.post("/run-task")
async def desktop_run_task(body: dict):
    return await screen.run_task(body.get("task", ""), max_steps=body.get("max_steps", 8))

app.include_router(desktop_router)

# Module Registry routes
from db.database import db_fetchall as db_all, set_module_enabled, is_module_enabled

modules_router = APIRouter(prefix="/api/modules", tags=["modules"])

@modules_router.get("/")
async def get_modules():
    return await db_all("SELECT * FROM module_registry ORDER BY module_name")

@modules_router.post("/{module_name}/enable")
async def enable_module(module_name: str):
    await set_module_enabled(module_name, True)
    return {"module": module_name, "enabled": True}

@modules_router.post("/{module_name}/disable")
async def disable_module(module_name: str):
    await set_module_enabled(module_name, False)
    return {"module": module_name, "enabled": False}

app.include_router(modules_router)

# Model Training routes (StratifyLabs)
from modules.model_training.stratify_bridge import model_trainer

training_router = APIRouter(prefix="/api/training", tags=["model_training"])

@training_router.get("/status")
async def training_status():
    running = await model_trainer.is_stratify_running()
    return {"running": running, "supported_models": await model_trainer.get_supported_models()}

@training_router.post("/start")
async def start_stratify():
    return await model_trainer.start_stratify()

@training_router.post("/plan")
async def plan_training(body: dict):
    return await model_trainer.plan_training(body.get("request", ""))

@training_router.post("/train")
async def start_training(body: dict):
    return await model_trainer.start_training(
        task=body.get("task", "classification"),
        model_name=body.get("model", "resnet"),
        dataset_path=body.get("dataset_path", ""),
        epochs=body.get("epochs", 50),
        image_size=body.get("image_size", 640),
        batch_size=body.get("batch_size", 16),
        learning_rate=body.get("learning_rate", 0.001),
        optimizer=body.get("optimizer", "adam")
    )

@training_router.post("/infer")
async def run_inference(body: dict):
    return await model_trainer.run_inference(body.get("image_path", ""))

@training_router.get("/jobs")
async def training_jobs():
    return await model_trainer.get_training_jobs()

app.include_router(training_router)

# ValETL routes (DB Validation)
from modules.valetl.bridge import valetl_bridge

valetl_router = APIRouter(prefix="/api/valetl", tags=["valetl"])

@valetl_router.get("/status")
async def valetl_status():
    return {"running": await valetl_bridge.is_running()}

@valetl_router.post("/start")
async def start_valetl():
    return await valetl_bridge.start_server()

@valetl_router.post("/validate")
async def validate_etl(body: dict):
    return await valetl_bridge.validate_etl(
        business_rules=body.get("rules", ""),
        source_db_url=body.get("source_url", ""),
        target_db_url=body.get("target_url", ""),
        validation_name=body.get("name", "KARYA Validation")
    )

@valetl_router.post("/schema")
async def discover_schema(body: dict):
    return await valetl_bridge.discover_schema(body.get("db_url", ""))

@valetl_router.post("/query")
async def run_query(body: dict):
    return await valetl_bridge.run_query(body.get("db_url", ""), body.get("sql", ""))

@valetl_router.post("/ai-query")
async def ai_query(body: dict):
    return await valetl_bridge.ai_query(body.get("query", ""), body.get("db_url", ""))

@valetl_router.post("/validate-migration")
async def validate_migration(body: dict):
    return await valetl_bridge.validate_migration(
        source_url=body.get("source_url", ""),
        target_url=body.get("target_url", ""),
        description=body.get("description", "Validate data migration")
    )

app.include_router(valetl_router)

# Demo / Hackathon routes
demo_router = APIRouter(prefix="/api/demo", tags=["demo"])

@demo_router.post("/generate-cases")
async def generate_demo_cases(body: dict):
    """Generate synthetic disaster relief cases for the hackathon demo."""
    count = body.get("count", 50)
    from data.generate_cases import generate_synthetic_cases
    cases = await asyncio.to_thread(generate_synthetic_cases, count)
    return {"generated": len(cases), "cases": cases[:5]}

@demo_router.post("/run-full-demo")
async def run_full_demo():
    """Orchestrate the full hackathon demo flow."""
    await audit.log("demo", "full_demo_start", "info", details={"scenario": "disaster_relief_batch"})
    # Enqueue all synthetic cases
    from core.config import settings
    case_ids = await queue_manager.enqueue_directory(str(settings.SYNTHETIC_CASES_DIR))
    # Start batch processing
    asyncio.create_task(queue_manager.process_batch(max_concurrent=2))
    return {"message": "Demo started", "cases_queued": len(case_ids)}

app.include_router(demo_router)


# ─── Root ─────────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "name": "KARYA Node",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "websocket": "ws://localhost:8765/ws"
    }


@app.get("/health")
async def health():
    agent_status = await core_agent.get_status()
    connectivity = await get_connectivity()
    queue_stats = await queue_manager.get_stats()
    return {
        "status": "healthy",
        "agent": agent_status,
        "connectivity": connectivity,
        "queue": queue_stats,
        "ws_clients": manager.connection_count()
    }


if __name__ == "__main__":
    import uvicorn
    from core.config import settings
    uvicorn.run(
        "main:app",
        host=settings.KARYA_HOST,
        port=settings.KARYA_PORT,
        reload=settings.KARYA_DEBUG,
        log_level="info"
    )

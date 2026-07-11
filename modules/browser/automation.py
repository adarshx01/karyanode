"""
KARYA Node — Browser Automation Module
Playwright-based browser control with voice/prompt input,
offline task queuing, session recording, and approval gates.
"""
import asyncio
import json
import uuid
from pathlib import Path
from typing import Optional, Any
from datetime import datetime
from core.audit import audit
from core.policy_guard import policy_guard, PolicyDecision
from core.config import settings
from db.database import db_execute, db_fetchall, db_fetchone


class BrowserAutomation:
    """
    Playwright-powered browser automation.
    All navigation goes through the policy guard.
    Sessions are recorded as videos.
    """

    def __init__(self):
        self._browser = None
        self._playwright = None
        self._context = None
        self._pages: dict[str, Any] = {}
        self._recordings_dir = settings.OUTPUT_DIR / "browser_recordings"
        self._recordings_dir.mkdir(parents=True, exist_ok=True)

    async def _ensure_browser(self):
        """Lazy init Playwright browser."""
        if self._browser is None:
            from playwright.async_api import async_playwright
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=False,  # Show browser for demo
                args=["--no-sandbox", "--disable-dev-shm-usage"]
            )
            self._context = await self._browser.new_context(
                record_video_dir=str(self._recordings_dir),
                record_video_size={"width": 1280, "height": 720}
            )
            await audit.log("browser", "browser_start", "info", details={"engine": "chromium"})

    async def navigate(self, url: str, session_id: str = None, case_id: str = None) -> dict:
        """Navigate to a URL after policy check."""
        session_id = session_id or str(uuid.uuid4())

        # Policy check
        decision = await policy_guard.check("browser_navigate", url, case_id=case_id)
        if decision == PolicyDecision.DENY:
            return {"success": False, "error": f"URL blocked by policy: {url}"}
        if decision == PolicyDecision.REQUIRE_APPROVAL:
            await self._queue_for_approval(session_id, "navigate", {"url": url})
            return {"success": False, "queued": True, "reason": "Requires approval"}

        await self._ensure_browser()
        try:
            page = await self._context.new_page()
            self._pages[session_id] = page
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            title = await page.title()
            await audit.act("browser", "navigate", url, case_id, result={"title": title, "session_id": session_id})

            # Save session
            await db_execute(
                """INSERT OR REPLACE INTO browser_sessions
                   (id, session_type, url, status, task_description, created_at)
                   VALUES (?, 'navigate', ?, 'active', ?, CURRENT_TIMESTAMP)""",
                (session_id, url, f"Navigate to {url}")
            )
            return {"success": True, "session_id": session_id, "title": title, "url": url}
        except Exception as e:
            await audit.error("browser", "navigate", str(e), case_id)
            return {"success": False, "error": str(e)}

    async def execute_task(self, task: str, session_id: str = None, case_id: str = None) -> dict:
        """Execute a natural language browser task using AI reasoning."""
        from core.agent import agent

        session_id = session_id or str(uuid.uuid4())
        await audit.observe("browser", f"Browser task: {task[:100]}", case_id)

        # Ask agent to plan the browser actions
        plan = await agent.reason(
            f"Plan the browser automation steps for this task: {task}. "
            "Return a list of actions: navigate, click, type, search, extract.",
            context={"task": task},
            case_id=case_id
        )

        if plan.get("escalate"):
            return {"success": False, "escalated": True, "reason": plan.get("escalation_reason")}

        actions = plan.get("action", [])
        if not isinstance(actions, list):
            actions = [{"type": "search", "query": task}]

        results = []
        for action in actions:
            result = await self._execute_action(action, session_id, case_id)
            results.append(result)
            if not result.get("success"):
                break

        return {"success": True, "session_id": session_id, "results": results}

    async def _execute_action(self, action: dict, session_id: str, case_id: str) -> dict:
        """Execute a single browser action."""
        action_type = action.get("type", "navigate")

        if action_type == "navigate":
            url = action.get("url", "https://google.com")
            return await self.navigate(url, session_id, case_id)

        elif action_type in ("search", "google_search"):
            query = action.get("query", "")
            result = await self.navigate(f"https://www.google.com/search?q={query}", session_id, case_id)
            return result

        elif action_type == "click":
            page = self._pages.get(session_id)
            if page:
                try:
                    selector = action.get("selector") or action.get("text", "")
                    await page.click(selector, timeout=5000)
                    return {"success": True, "action": "click", "selector": selector}
                except Exception as e:
                    return {"success": False, "error": str(e)}

        elif action_type == "type":
            page = self._pages.get(session_id)
            if page:
                try:
                    await page.fill(action.get("selector", "input"), action.get("text", ""))
                    return {"success": True, "action": "type"}
                except Exception as e:
                    return {"success": False, "error": str(e)}

        elif action_type == "extract":
            page = self._pages.get(session_id)
            if page:
                try:
                    content = await page.inner_text("body")
                    return {"success": True, "content": content[:2000]}
                except Exception as e:
                    return {"success": False, "error": str(e)}

        elif action_type == "screenshot":
            page = self._pages.get(session_id)
            if page:
                try:
                    path = str(self._recordings_dir / f"screenshot_{session_id}_{datetime.now().strftime('%H%M%S')}.png")
                    await page.screenshot(path=path)
                    return {"success": True, "screenshot_path": path}
                except Exception as e:
                    return {"success": False, "error": str(e)}

        return {"success": False, "error": f"Unknown action type: {action_type}"}

    async def new_tab(self, url: str = "about:blank", session_id: str = None) -> dict:
        """Open a new tab."""
        await self._ensure_browser()
        session_id = session_id or str(uuid.uuid4())
        page = await self._context.new_page()
        self._pages[session_id] = page
        if url != "about:blank":
            return await self.navigate(url, session_id)
        return {"success": True, "session_id": session_id}

    async def close_session(self, session_id: str):
        """Close a browser session and save recording."""
        page = self._pages.pop(session_id, None)
        if page:
            try:
                video = page.video
                if video:
                    video_path = await video.path()
                    await db_execute(
                        "UPDATE browser_sessions SET status='completed', recording_path=?, completed_at=CURRENT_TIMESTAMP WHERE id=?",
                        (str(video_path), session_id)
                    )
                await page.close()
            except Exception:
                pass

    async def _queue_for_approval(self, session_id: str, action_type: str, payload: dict):
        """Queue a browser action that requires human approval."""
        from modules.human_queue.escalator import HumanEscalator
        escalator = HumanEscalator()
        await escalator.escalate(
            case_id=session_id,
            reason=f"Browser action '{action_type}' requires approval",
            evidence=payload,
            attempted_actions=[{"type": action_type, "payload": payload}]
        )

    async def get_sessions(self) -> list[dict]:
        return await db_fetchall("SELECT * FROM browser_sessions ORDER BY created_at DESC LIMIT 50")

    async def get_page_content(self, session_id: str) -> str:
        """Get current page content for a session."""
        page = self._pages.get(session_id)
        if page:
            try:
                return await page.inner_text("body")
            except Exception:
                pass
        return ""

    async def close_all(self):
        """Cleanup all browser resources."""
        for sid in list(self._pages.keys()):
            await self.close_session(sid)
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()


browser = BrowserAutomation()

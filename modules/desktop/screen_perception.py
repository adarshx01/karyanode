"""
KARYA Node — Screen Perception Module
Captures and analyzes the screen to enable the agent to SEE
what is happening and act accordingly, like a human operator.
Uses Gemini Vision for visual understanding.
"""
import asyncio
import base64
import json
import io
from datetime import datetime
from pathlib import Path
from typing import Optional
from core.audit import audit
from core.config import settings


class ScreenPerception:
    """
    Captures screenshots and uses Gemini to understand UI state,
    enabling the desktop agent to perceive and reason about
    what's on screen before acting.
    """

    def __init__(self):
        self._screenshot_dir = settings.OUTPUT_DIR / "screenshots"
        self._screenshot_dir.mkdir(parents=True, exist_ok=True)

    async def capture_screen(self, region: dict = None) -> dict:
        """
        Capture a screenshot. Optionally specify region {x, y, width, height}.
        Returns screenshot path and base64 data.
        """
        try:
            import mss
            with mss.mss() as sct:
                if region:
                    monitor = region
                else:
                    monitor = sct.monitors[1]  # Primary monitor
                img = sct.grab(monitor)

                # Save to file
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                path = self._screenshot_dir / f"screen_{timestamp}.png"

                from PIL import Image
                pil_img = Image.frombytes("RGB", img.size, img.bgra, "raw", "BGRX")
                pil_img.save(str(path))

                # Convert to base64 for API
                buffer = io.BytesIO()
                pil_img.save(buffer, format="PNG")
                b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")

                return {
                    "success": True,
                    "path": str(path),
                    "base64": b64,
                    "size": {"width": img.size[0], "height": img.size[1]},
                    "timestamp": timestamp
                }
        except ImportError:
            # Fallback: use Pillow directly
            try:
                from PIL import ImageGrab
                screenshot = await asyncio.to_thread(ImageGrab.grab)
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                path = self._screenshot_dir / f"screen_{timestamp}.png"
                screenshot.save(str(path))

                buffer = io.BytesIO()
                screenshot.save(buffer, format="PNG")
                b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")

                return {
                    "success": True,
                    "path": str(path),
                    "base64": b64,
                    "size": {"width": screenshot.width, "height": screenshot.height},
                    "timestamp": timestamp
                }
            except Exception as e:
                return {"success": False, "error": str(e)}

    async def analyze_screen(self, task: str = None, screenshot_b64: str = None) -> dict:
        """
        Analyze the current screen state using Gemini Vision.
        Returns structured understanding of what's on screen.
        """
        if not screenshot_b64:
            capture = await self.capture_screen()
            if not capture["success"]:
                return {"success": False, "error": "Could not capture screen"}
            screenshot_b64 = capture["base64"]

        try:
            import google.generativeai as genai
            genai.configure(api_key=settings.GOOGLE_API_KEY)
            model = genai.GenerativeModel(settings.GEMINI_MODEL)

            prompt = f"""Analyze this screenshot and provide:
1. What application/window is currently active
2. What UI elements are visible (buttons, inputs, menus, text fields)
3. What state the application is in (loading, form filling, error, etc.)
4. What actions could be taken next
{f'5. How to accomplish this task: {task}' if task else ''}

Return as JSON with keys: active_app, ui_elements, app_state, possible_actions, task_guidance"""

            import PIL.Image
            image_bytes = base64.b64decode(screenshot_b64)
            image = PIL.Image.open(io.BytesIO(image_bytes))

            response = await asyncio.to_thread(
                model.generate_content, [prompt, image]
            )

            # Parse the response
            text = response.text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
                text = text.strip().rstrip("```")

            try:
                result = json.loads(text)
            except json.JSONDecodeError:
                result = {"raw_analysis": text}

            result["success"] = True
            await audit.observe("screen_perception", f"Screen analyzed: {result.get('active_app', 'unknown')}")
            return result

        except Exception as e:
            await audit.error("screen_perception", "analyze_screen", str(e))
            return {"success": False, "error": str(e)}

    async def find_element(self, element_description: str) -> dict:
        """Find a UI element by description (e.g., 'the Save button')."""
        capture = await self.capture_screen()
        if not capture["success"]:
            return {"success": False, "error": "Could not capture screen"}

        try:
            import google.generativeai as genai
            genai.configure(api_key=settings.GOOGLE_API_KEY)
            model = genai.GenerativeModel(settings.GEMINI_MODEL)

            prompt = f"""Look at this screenshot and find the UI element described as: "{element_description}"
Return JSON with:
- found: true/false
- element_type: button/input/link/menu/etc
- approximate_position: {{x_percent, y_percent}} (percentage of screen width/height)
- text_on_element: visible text
- state: enabled/disabled/selected/etc
- confidence: 0.0-1.0"""

            import PIL.Image
            image_bytes = base64.b64decode(capture["base64"])
            image = PIL.Image.open(io.BytesIO(image_bytes))

            response = await asyncio.to_thread(
                model.generate_content, [prompt, image]
            )

            text = response.text.strip()
            if text.startswith("```"):
                text = text.split("```")[1].lstrip("json").strip().rstrip("```")
            try:
                return json.loads(text)
            except:
                return {"found": False, "raw": text}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def monitor_for_change(
        self,
        region: dict = None,
        interval_seconds: float = 2.0,
        max_wait: int = 30,
        description: str = "any change"
    ) -> dict:
        """
        Watch a screen region and wait for a visual change.
        Useful for waiting for loading, dialogs, etc.
        """
        baseline = await self.capture_screen(region)
        if not baseline["success"]:
            return {"changed": False, "error": "Could not capture baseline"}

        elapsed = 0
        while elapsed < max_wait:
            await asyncio.sleep(interval_seconds)
            elapsed += interval_seconds

            current = await self.capture_screen(region)
            if current["success"] and current["base64"] != baseline["base64"]:
                analysis = await self.analyze_screen(
                    f"What changed? Looking for: {description}",
                    current["base64"]
                )
                return {"changed": True, "analysis": analysis, "elapsed": elapsed}

        return {"changed": False, "elapsed": elapsed}

    # ── Actuation (mouse / keyboard) ────────────────────────────────────────
    # These let the desktop agent ACT on what it sees, not just perceive it.
    # All actions are best-effort and degrade gracefully if pyautogui is absent.

    def _pyautogui(self):
        import pyautogui
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.2
        return pyautogui

    async def _screen_size(self) -> tuple[int, int]:
        try:
            pg = self._pyautogui()
            size = pg.size()
            return int(size.width), int(size.height)
        except Exception:
            return (1920, 1080)

    async def click(self, x_percent: float = None, y_percent: float = None,
                    x: int = None, y: int = None, button: str = "left",
                    double: bool = False) -> dict:
        """Click at an absolute pixel or a screen-relative percentage position."""
        try:
            pg = self._pyautogui()
            if x is None or y is None:
                w, h = await self._screen_size()
                x = int((x_percent or 0) / 100 * w)
                y = int((y_percent or 0) / 100 * h)
            await asyncio.to_thread(pg.moveTo, x, y, 0.3)
            if double:
                await asyncio.to_thread(pg.doubleClick, x, y, button=button)
            else:
                await asyncio.to_thread(pg.click, x, y, button=button)
            await audit.act("desktop_agent", "click", f"({x},{y})", result={"button": button, "double": double})
            return {"success": True, "x": x, "y": y}
        except Exception as e:
            await audit.error("desktop_agent", "click", str(e))
            return {"success": False, "error": str(e)}

    async def type_text(self, text: str, interval: float = 0.02) -> dict:
        """Type a string of text at the current cursor focus."""
        try:
            pg = self._pyautogui()
            await asyncio.to_thread(pg.write, text, interval)
            await audit.act("desktop_agent", "type_text", text[:60])
            return {"success": True, "typed": len(text)}
        except Exception as e:
            await audit.error("desktop_agent", "type_text", str(e))
            return {"success": False, "error": str(e)}

    async def press_keys(self, keys) -> dict:
        """Press a key or hotkey combo. Accepts a string or list of keys."""
        try:
            pg = self._pyautogui()
            if isinstance(keys, str):
                keys = [k.strip() for k in keys.split("+")] if "+" in keys else [keys]
            if len(keys) == 1:
                await asyncio.to_thread(pg.press, keys[0])
            else:
                await asyncio.to_thread(pg.hotkey, *keys)
            await audit.act("desktop_agent", "press_keys", "+".join(keys))
            return {"success": True, "keys": keys}
        except Exception as e:
            await audit.error("desktop_agent", "press_keys", str(e))
            return {"success": False, "error": str(e)}

    async def scroll(self, amount: int = -500) -> dict:
        """Scroll vertically. Negative scrolls down, positive scrolls up."""
        try:
            pg = self._pyautogui()
            await asyncio.to_thread(pg.scroll, amount)
            return {"success": True, "amount": amount}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def launch_app(self, app_name: str) -> dict:
        """
        Reliably open an application by name using the Windows search.
        Much more robust than clicking icons: press Win, type the name, Enter.
        """
        try:
            pg = self._pyautogui()
            await asyncio.to_thread(pg.press, "win")
            await asyncio.sleep(0.8)
            await asyncio.to_thread(pg.write, app_name, 0.03)
            await asyncio.sleep(1.0)
            await asyncio.to_thread(pg.press, "enter")
            await asyncio.sleep(1.5)
            await audit.act("desktop_agent", "launch_app", app_name)
            return {"success": True, "app": app_name}
        except Exception as e:
            await audit.error("desktop_agent", "launch_app", str(e))
            return {"success": False, "error": str(e)}

    async def _plan_next_action(self, task: str, history: list) -> dict:
        """Ask Gemini Vision to decide the next single UI action for a task."""
        capture = await self.capture_screen()
        if not capture["success"]:
            return {"action": "done", "reason": "Could not capture screen"}

        try:
            import google.generativeai as genai
            genai.configure(api_key=settings.GOOGLE_API_KEY)
            model = genai.GenerativeModel(settings.GEMINI_MODEL)

            history_txt = "\n".join(
                f"- {h.get('action')}: {h.get('detail', '')}" for h in history[-8:]
            ) or "(no actions yet)"

            prompt = f"""You are KARYA's desktop agent. You control the mouse and keyboard to complete a task by looking at the screen, like a human operator.

TASK: {task}

ACTIONS ALREADY TAKEN:
{history_txt}

Decide the SINGLE next action. Prefer the most reliable option:
- To OPEN/START an application, ALWAYS use "launch_app" with its name (e.g. "notepad", "chrome"). Do NOT try to click desktop icons.
- Use keyboard shortcuts and "type"/"press" whenever possible — they are far more reliable than clicking.
- Only use "click" when you must, and give the CENTER of the target as a percentage of the screen.
- Use "wait" if the screen is still loading.
- Use "done" when the task is fully complete.

Respond as STRICT JSON only:
{{
  "reasoning": "why this action",
  "action": "launch_app | click | double_click | type | press | scroll | wait | done",
  "app_name": "<app to launch>",
  "x_percent": <0-100 or null>,
  "y_percent": <0-100 or null>,
  "text": "<text to type>",
  "keys": "<key or combo like ctrl+s or enter>",
  "scroll_amount": <int or null>,
  "done": <true if task complete>,
  "status_note": "short human-readable progress note"
}}
Output ONLY the JSON, no markdown."""

            import PIL.Image
            image_bytes = base64.b64decode(capture["base64"])
            image = PIL.Image.open(io.BytesIO(image_bytes))
            response = await asyncio.to_thread(model.generate_content, [prompt, image])
            text = response.text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
                text = text.strip().rstrip("`").strip()
            try:
                plan = json.loads(text)
            except json.JSONDecodeError:
                return {"action": "done", "reason": "Could not parse plan", "raw": text}
            plan["screenshot"] = capture["path"]
            plan["screenshot_b64"] = capture["base64"]
            return plan
        except Exception as e:
            return {"action": "done", "reason": f"planning error: {e}"}

    async def _emit(self, event: dict):
        """Best-effort live broadcast of a desktop-agent event to the UI."""
        try:
            from api.websockets import manager
            await manager.broadcast(json.dumps(event))
        except Exception:
            pass

    async def run_task(self, task: str, max_steps: int = 10) -> dict:
        """
        Autonomously complete a desktop task by repeatedly perceiving the screen,
        deciding the next action with Gemini Vision, and executing it.
        Streams each step to the UI over the WebSocket as it happens.
        This is the core "do most jobs" loop for the desktop agent.
        """
        await audit.observe("desktop_agent", f"Starting task: {task}")
        await self._emit({"type": "desktop_task_start", "task": task})
        history = []
        steps = []
        for step_num in range(1, max_steps + 1):
            plan = await self._plan_next_action(task, history)
            action = (plan.get("action") or "done").lower()
            note = plan.get("status_note") or plan.get("reasoning") or ""

            step_record = {"step": step_num, "action": action, "note": note,
                           "reasoning": plan.get("reasoning"),
                           "screenshot_b64": plan.get("screenshot_b64")}

            # Tell the UI what we're about to do (with the screenshot we're acting on)
            await self._emit({
                "type": "desktop_step",
                "step": step_num, "action": action, "note": note,
                "reasoning": plan.get("reasoning"),
                "screenshot_b64": plan.get("screenshot_b64"),
            })

            if action == "done" or plan.get("done"):
                step_record["result"] = {"success": True, "message": "task complete"}
                steps.append(step_record)
                await self._emit({"type": "desktop_done", "step": step_num, "note": note})
                break

            if action == "launch_app":
                res = await self.launch_app(plan.get("app_name") or plan.get("text") or "")
            elif action in ("click", "double_click"):
                res = await self.click(
                    x_percent=plan.get("x_percent"), y_percent=plan.get("y_percent"),
                    double=(action == "double_click")
                )
            elif action == "type":
                res = await self.type_text(plan.get("text", ""))
            elif action == "press":
                res = await self.press_keys(plan.get("keys", ""))
            elif action == "scroll":
                res = await self.scroll(plan.get("scroll_amount", -500))
            elif action == "wait":
                await asyncio.sleep(1.5)
                res = {"success": True, "waited": True}
            else:
                res = {"success": False, "error": f"unknown action {action}"}

            step_record["result"] = res
            history.append({"action": action, "detail": note})
            steps.append(step_record)

            await self._emit({
                "type": "desktop_step_result",
                "step": step_num, "success": res.get("success", False),
                "result": res,
            })

            if not res.get("success"):
                await self._emit({"type": "desktop_error", "step": step_num, "error": res.get("error")})
                break
            await asyncio.sleep(0.6)

        # Strip heavy screenshots from the returned payload (already streamed live)
        clean_steps = [{k: v for k, v in s.items() if k != "screenshot_b64"} for s in steps]
        await audit.observe("desktop_agent", f"Task finished after {len(steps)} steps")
        await self._emit({"type": "desktop_task_end", "task": task, "total_steps": len(steps)})
        return {"success": True, "task": task, "steps": clean_steps, "total_steps": len(steps)}


screen = ScreenPerception()

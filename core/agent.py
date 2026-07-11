"""
KARYA Node — Gemma Local Agent
Core Sense → Decide → Act → Check → Recover loop.
Uses Gemma 3 via Ollama for on-device reasoning.
Falls back to Gemini API when cloud is available.
"""
import json
import asyncio
from typing import Any, Optional, AsyncGenerator
from datetime import datetime
from core.config import settings
from core.audit import audit
from core.policy_guard import policy_guard, PolicyDecision


class GemmaAgent:
    """
    On-device Gemma agent implementing the KARYA sense-decide-act loop.
    Runs entirely locally via Ollama. Falls back to Gemini for cloud tasks.
    """

    def __init__(self):
        self._ollama_available = False
        self._gemini_client = None
        self._system_prompt = self._build_system_prompt()

    def _build_system_prompt(self) -> str:
        return """You are KARYA, an autonomous operations agent for Indian government offices.

Your core responsibilities:
1. Process document-heavy workflows (disaster relief applications, forms, records)
2. Enter data into legacy Windows applications
3. Verify completed work independently
4. Escalate ambiguous or conflicting cases to human officers
5. NEVER guess when information is missing, conflicting, or sensitive
6. ALWAYS explain your reasoning
7. ALWAYS check your work before marking a case complete

Output your responses as structured JSON with these keys:
- "observation": what you perceived
- "decision": what you decided to do and why
- "action": the specific action to take (or null if escalating)
- "confidence": 0.0-1.0 confidence score
- "escalate": true/false — escalate to human if confidence < 0.7 or data is missing/conflicting
- "escalation_reason": required if escalate=true
- "next_step": what to do after this action

Always be conservative. It is better to escalate than to make a wrong entry.
"""

    async def _check_ollama(self) -> bool:
        """Check if Ollama is available with the Gemma model."""
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
                if resp.status_code == 200:
                    models = resp.json().get("models", [])
                    model_names = [m.get("name", "") for m in models]
                    self._ollama_available = any(
                        settings.GEMMA_MODEL in name for name in model_names
                    )
                    return self._ollama_available
        except Exception:
            pass
        return False

    async def _get_gemini(self):
        """Lazy-init Gemini client."""
        if self._gemini_client is None and settings.GOOGLE_API_KEY:
            try:
                import google.generativeai as genai
                genai.configure(api_key=settings.GOOGLE_API_KEY)
                self._gemini_client = genai.GenerativeModel(settings.GEMINI_MODEL)
            except Exception as e:
                await audit.error("agent", "gemini_init", str(e))
        return self._gemini_client

    async def reason(
        self,
        task: str,
        context: dict = None,
        case_id: str = None
    ) -> dict:
        """
        Core reasoning step. Returns structured decision object.
        Tries Gemma local first, falls back to Gemini.
        """
        context = context or {}
        prompt = self._format_prompt(task, context)

        await audit.observe("agent", f"Reasoning about: {task[:100]}", case_id)

        # Try Ollama (Gemma local) first
        if await self._check_ollama():
            try:
                result = await self._call_ollama(prompt)
                parsed = self._parse_response(result)
                await audit.decide("agent", parsed.get("decision", ""), parsed.get("observation", ""), case_id)
                return parsed
            except Exception as e:
                await audit.error("agent", "ollama_reason", str(e), case_id)

        # Fallback to Gemini
        gemini = await self._get_gemini()
        if gemini:
            try:
                response = await asyncio.to_thread(
                    gemini.generate_content,
                    f"{self._system_prompt}\n\n{prompt}"
                )
                parsed = self._parse_response(response.text)
                await audit.decide("agent", parsed.get("decision", ""), parsed.get("observation", ""), case_id)
                return parsed
            except Exception as e:
                await audit.error("agent", "gemini_reason", str(e), case_id)

        # Fallback: safe escalation
        return {
            "observation": "Could not reach any AI model",
            "decision": "Escalating due to model unavailability",
            "action": None,
            "confidence": 0.0,
            "escalate": True,
            "escalation_reason": "AI model unavailable — cannot process without reasoning capability",
            "next_step": "wait_for_model"
        }

    async def _call_ollama(self, prompt: str) -> str:
        """Call Ollama Gemma model."""
        import httpx
        async with httpx.AsyncClient(timeout=120.0) as client:
            payload = {
                "model": settings.GEMMA_MODEL,
                "prompt": f"{self._system_prompt}\n\n{prompt}",
                "stream": False,
                "format": "json"
            }
            resp = await client.post(
                f"{settings.OLLAMA_BASE_URL}/api/generate",
                json=payload
            )
            resp.raise_for_status()
            return resp.json().get("response", "")

    async def stream_reason(
        self,
        task: str,
        context: dict = None,
        case_id: str = None
    ) -> AsyncGenerator[str, None]:
        """Stream reasoning tokens for live UI display."""
        context = context or {}
        prompt = self._format_prompt(task, context)

        if await self._check_ollama():
            try:
                import httpx
                async with httpx.AsyncClient(timeout=120.0) as client:
                    async with client.stream(
                        "POST",
                        f"{settings.OLLAMA_BASE_URL}/api/generate",
                        json={
                            "model": settings.GEMMA_MODEL,
                            "prompt": f"{self._system_prompt}\n\n{prompt}",
                            "stream": True
                        }
                    ) as response:
                        async for line in response.aiter_lines():
                            if line:
                                try:
                                    data = json.loads(line)
                                    token = data.get("response", "")
                                    if token:
                                        yield token
                                    if data.get("done"):
                                        break
                                except Exception:
                                    pass
                return
            except Exception as e:
                yield f"[Ollama error: {e}] "

        # Fallback stream via Gemini
        gemini = await self._get_gemini()
        if gemini:
            try:
                response = await asyncio.to_thread(
                    gemini.generate_content,
                    f"{self._system_prompt}\n\n{prompt}",
                    stream=True
                )
                for chunk in response:
                    if hasattr(chunk, 'text'):
                        yield chunk.text
            except Exception as e:
                yield f"[Gemini error: {e}]"

    def _format_prompt(self, task: str, context: dict) -> str:
        ctx_str = json.dumps(context, indent=2, default=str) if context else "{}"
        return f"""TASK: {task}

CONTEXT:
{ctx_str}

Respond with valid JSON only. No markdown, no explanation outside the JSON structure."""

    def _parse_response(self, text: str) -> dict:
        """Parse JSON response, handling common LLM formatting issues."""
        text = text.strip()
        # Remove markdown code blocks if present
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        text = text.strip().rstrip("```")
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Extract first JSON object
            import re
            match = re.search(r'\{.*\}', text, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group())
                except Exception:
                    pass
            return {
                "observation": text[:200],
                "decision": "parse_failed",
                "action": None,
                "confidence": 0.5,
                "escalate": True,
                "escalation_reason": "Could not parse structured response",
                "next_step": "retry"
            }

    async def get_status(self) -> dict:
        """Return agent status for the UI."""
        ollama_ok = await self._check_ollama()
        return {
            "ollama_available": ollama_ok,
            "gemma_model": settings.GEMMA_MODEL,
            "gemini_configured": bool(settings.GOOGLE_API_KEY),
            "gemini_model": settings.GEMINI_MODEL,
            "active_model": "gemma_local" if ollama_ok else ("gemini_cloud" if settings.GOOGLE_API_KEY else "none")
        }


# Singleton
agent = GemmaAgent()

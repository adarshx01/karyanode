"""
KARYA Node — Policy Guard
All agent actions must pass through this guard before execution.
Enforces allowlists, blocklists, and approval requirements.
"""
import json
import re
from datetime import datetime
from typing import Any, Optional
from enum import Enum
from core.config import settings
from db.database import db_execute, db_fetchall


class PolicyDecision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"


class PolicyViolation(Exception):
    def __init__(self, action: str, reason: str):
        self.action = action
        self.reason = reason
        super().__init__(f"Policy violation for '{action}': {reason}")


DESTRUCTIVE_PATTERNS = [
    r"rm\s+-rf", r"del\s+/[fsq]", r"format\s+[a-z]:", r"DROP\s+TABLE",
    r"DELETE\s+FROM.*WHERE\s+1", r"shutdown", r"reboot", r"taskkill\s+/f",
    r"reg\s+delete", r"netsh\s+firewall", r"icacls.*\/grant.*Everyone"
]

SENSITIVE_ACTIONS = [
    "external_submit", "file_delete", "registry_write", "network_post",
    "credential_access", "elevation", "process_kill"
]


class PolicyGuard:
    """Central policy enforcement for all KARYA agent actions."""

    def __init__(self):
        self.override_cache: dict[str, bool] = {}

    async def check(
        self,
        action_type: str,
        target: str,
        context: dict = None,
        case_id: str = None
    ) -> PolicyDecision:
        """
        Check if an action is permitted.
        Returns: ALLOW, DENY, or REQUIRE_APPROVAL
        """
        context = context or {}
        reason = None

        # 1. Check for destructive patterns
        combined = f"{action_type} {target}"
        for pattern in DESTRUCTIVE_PATTERNS:
            if re.search(pattern, combined, re.IGNORECASE):
                reason = f"Matches destructive pattern: {pattern}"
                await self._log_decision(action_type, target, PolicyDecision.DENY, reason, case_id)
                return PolicyDecision.DENY

        # 2. Check filesystem access.
        # Reads are generally low-risk (e.g. processing an uploaded document or
        # analyzing a repo the user pointed the coding agent at), so only system-
        # sensitive locations are blocked. Writes/deletes are restricted to the
        # configured allowlist since they can modify or destroy data.
        if action_type == "file_read":
            if self._is_system_sensitive_path(target):
                reason = f"Path '{target}' is a system-sensitive location"
                await self._log_decision(action_type, target, PolicyDecision.DENY, reason, case_id)
                return PolicyDecision.DENY
        elif action_type in ("file_write", "file_delete"):
            if not self._is_path_allowed(target):
                reason = f"Path '{target}' outside allowed directories"
                await self._log_decision(action_type, target, PolicyDecision.DENY, reason, case_id)
                return PolicyDecision.DENY
            if action_type == "file_delete" and settings.REQUIRE_APPROVAL_FOR_DELETE:
                await self._log_decision(action_type, target, PolicyDecision.REQUIRE_APPROVAL, "Delete requires approval", case_id)
                return PolicyDecision.REQUIRE_APPROVAL

        # 3. Check application access
        if action_type == "app_launch":
            app_name = target.lower()
            if not any(app_name in a.lower() for a in settings.ALLOWED_APPS):
                reason = f"Application '{target}' not in allowlist"
                await self._log_decision(action_type, target, PolicyDecision.DENY, reason, case_id)
                return PolicyDecision.DENY

        # 4. Check URL/domain access
        if action_type in ("browser_navigate", "http_request"):
            if not self._is_domain_allowed(target):
                reason = f"Domain for '{target}' not in allowlist"
                await self._log_decision(action_type, target, PolicyDecision.DENY, reason, case_id)
                return PolicyDecision.DENY

        # 5. Check external submissions
        if action_type == "external_submit" and settings.REQUIRE_APPROVAL_FOR_EXTERNAL_SUBMIT:
            await self._log_decision(action_type, target, PolicyDecision.REQUIRE_APPROVAL, "External submit requires approval", case_id)
            return PolicyDecision.REQUIRE_APPROVAL

        # 6. Sensitive actions always require approval
        if action_type in SENSITIVE_ACTIONS:
            await self._log_decision(action_type, target, PolicyDecision.REQUIRE_APPROVAL, "Sensitive action", case_id)
            return PolicyDecision.REQUIRE_APPROVAL

        await self._log_decision(action_type, target, PolicyDecision.ALLOW, "Permitted", case_id)
        return PolicyDecision.ALLOW

    def _is_system_sensitive_path(self, path: str) -> bool:
        normalized = path.replace("\\", "/").lower()
        sensitive_markers = (
            "windows/system32", "/system32", ".ssh/", "appdata/roaming/microsoft/credentials",
            "sam", "ntds.dit", "windows/system"
        )
        return any(marker in normalized for marker in sensitive_markers)

    def _is_path_allowed(self, path: str) -> bool:
        from pathlib import Path
        try:
            target = Path(path).resolve()
            for allowed in settings.ALLOWED_PATHS:
                if str(target).startswith(str(Path(allowed).resolve())):
                    return True
        except Exception:
            pass
        # Also allow data dir
        return "data" in path.replace("\\", "/").lower()

    def _is_domain_allowed(self, url: str) -> bool:
        for domain in settings.ALLOWED_DOMAINS:
            if domain.lower() in url.lower():
                return True
        # Allow localhost
        return "localhost" in url or "127.0.0.1" in url

    async def _log_decision(
        self,
        action_type: str,
        target: str,
        decision: PolicyDecision,
        reason: str,
        case_id: Optional[str]
    ):
        await db_execute(
            """INSERT INTO audit_log (case_id, module, action, status, details)
               VALUES (?, 'policy_guard', ?, ?, ?)""",
            (
                case_id,
                action_type,
                decision.value,
                json.dumps({"target": target, "reason": reason, "timestamp": datetime.utcnow().isoformat()})
            )
        )

    async def get_audit_log(self, limit: int = 100, case_id: str = None) -> list[dict]:
        if case_id:
            return await db_fetchall(
                "SELECT * FROM audit_log WHERE case_id = ? ORDER BY timestamp DESC LIMIT ?",
                (case_id, limit)
            )
        return await db_fetchall(
            "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT ?",
            (limit,)
        )


# Singleton
policy_guard = PolicyGuard()

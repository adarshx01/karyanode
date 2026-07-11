"""
KARYA Node — DeepCode Coding Agent
Autonomous coding agent with Git integration, CI/CD, terminal control.
Uses LangChain + Gemma/Gemini to read, write, test, and deploy code.
"""
import asyncio
import subprocess
import json
import uuid
from pathlib import Path
from typing import Optional
from core.audit import audit
from core.agent import agent
from core.policy_guard import policy_guard, PolicyDecision
from db.database import db_execute, db_fetchall, db_fetchone


class CodingAgent:
    """
    Autonomous coding agent: reads code, reasons about changes,
    writes code, runs tests, commits, and creates PRs.
    All terminal commands go through the policy guard.
    """

    def __init__(self):
        self._terminal_history: list[dict] = []
        self._active_project: Optional[str] = None

    async def analyze_repo(self, repo_path: str, task: str, project_id: str = None) -> dict:
        """Analyze a repository and plan code changes."""
        project_id = project_id or str(uuid.uuid4())

        # Policy check
        decision = await policy_guard.check("file_read", repo_path)
        if decision == PolicyDecision.DENY:
            return {"success": False, "error": "Policy denied read access to repository"}

        await audit.observe("coding_agent", f"Analyzing repo: {repo_path}", project_id)

        # Read key files
        path = Path(repo_path)
        file_context = {}

        important_files = [
            "README.md", "requirements.txt", "package.json", "setup.py",
            "pyproject.toml", "main.py", "index.js", "index.ts", "app.py"
        ]
        for fname in important_files:
            fpath = path / fname
            if fpath.exists():
                try:
                    file_context[fname] = fpath.read_text(encoding="utf-8", errors="replace")[:2000]
                except Exception:
                    pass

        # Get directory structure
        try:
            tree = self._get_tree(repo_path, max_depth=3)
            file_context["_directory_tree"] = tree
        except Exception:
            pass

        # Ask agent to plan
        plan = await agent.reason(
            f"Analyze this repository and plan how to accomplish the task: {task}",
            context={"repo_path": repo_path, "files": file_context, "task": task},
            case_id=project_id
        )

        await audit.decide("coding_agent", plan.get("decision", ""), plan.get("observation", ""), project_id)

        return {
            "project_id": project_id,
            "plan": plan,
            "repo_path": repo_path,
            "task": task
        }

    async def execute_code_task(self, project_id: str, task: str, repo_path: str) -> dict:
        """Execute a coding task: generate/modify code, run tests."""
        await audit.observe("coding_agent", f"Executing task: {task}", project_id)

        steps_results = []

        # Step 1: Generate/modify code
        code_plan = await agent.reason(
            f"Write the code changes needed for: {task}. "
            "Return the file path and new content for each file that needs to change.",
            context={"task": task, "repo_path": repo_path},
            case_id=project_id
        )

        # Step 2: Apply changes (if agent is confident)
        if not code_plan.get("escalate") and code_plan.get("confidence", 0) >= 0.7:
            changes = code_plan.get("action", {})
            if isinstance(changes, dict):
                for file_path, content in changes.items():
                    if isinstance(content, str):
                        full_path = Path(repo_path) / file_path
                        check = await policy_guard.check("file_write", str(full_path), case_id=project_id)
                        if check != PolicyDecision.DENY:
                            full_path.parent.mkdir(parents=True, exist_ok=True)
                            full_path.write_text(content, encoding="utf-8")
                            steps_results.append({"action": "write", "file": str(full_path), "success": True})
                            await audit.act("coding_agent", "write_file", str(full_path), project_id)

        # Step 3: Run tests
        test_result = await self.run_tests(repo_path, project_id)
        steps_results.append(test_result)

        # Step 4: If tests pass, offer to commit
        if test_result.get("passed"):
            await audit.complete("coding_agent", f"Code task completed: {task}", project_id)
        else:
            await audit.log("coding_agent", "test_failed", "warning", project_id,
                           {"failures": test_result.get("failures", [])})

        return {"project_id": project_id, "steps": steps_results, "task_completed": test_result.get("passed", False)}

    async def run_terminal(self, command: str, cwd: str = ".", case_id: str = None, timeout: int = 30) -> dict:
        """Run a terminal command with policy guard."""
        # Policy check
        decision = await policy_guard.check("terminal_command", command, case_id=case_id)
        if decision == PolicyDecision.DENY:
            return {"success": False, "error": "Command blocked by policy", "command": command}

        await audit.act("coding_agent", "terminal", command, case_id)

        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(
                    subprocess.run,
                    command, shell=True, capture_output=True, text=True, cwd=cwd
                ),
                timeout=timeout
            )
            output = {
                "success": result.returncode == 0,
                "command": command,
                "stdout": result.stdout[:3000],
                "stderr": result.stderr[:1000],
                "return_code": result.returncode
            }
            self._terminal_history.append({"command": command, "result": output, "timestamp": asyncio.get_event_loop().time()})
            return output
        except asyncio.TimeoutError:
            return {"success": False, "error": f"Command timed out after {timeout}s", "command": command}
        except Exception as e:
            return {"success": False, "error": str(e), "command": command}

    async def git_commit(self, repo_path: str, message: str, case_id: str = None) -> dict:
        """Stage all changes and commit."""
        await self.run_terminal("git add -A", cwd=repo_path, case_id=case_id)
        result = await self.run_terminal(f'git commit -m "{message}"', cwd=repo_path, case_id=case_id)
        await audit.act("coding_agent", "git_commit", repo_path, case_id, result=result)
        return result

    async def git_push(self, repo_path: str, branch: str = "main", case_id: str = None) -> dict:
        """Push to remote (requires approval)."""
        decision = await policy_guard.check("external_submit", f"git_push:{branch}", case_id=case_id)
        if decision == PolicyDecision.REQUIRE_APPROVAL:
            return {"success": False, "queued": True, "reason": "Push requires human approval"}
        result = await self.run_terminal(f"git push origin {branch}", cwd=repo_path, case_id=case_id)
        return result

    async def run_tests(self, repo_path: str, project_id: str = None) -> dict:
        """Run the project test suite."""
        path = Path(repo_path)

        # Detect test runner
        if (path / "pytest.ini").exists() or (path / "setup.cfg").exists() or (path / "pyproject.toml").exists():
            result = await self.run_terminal("python -m pytest --tb=short -q", cwd=repo_path, case_id=project_id, timeout=60)
        elif (path / "package.json").exists():
            result = await self.run_terminal("npm test --if-present", cwd=repo_path, case_id=project_id, timeout=60)
        else:
            result = {"success": True, "stdout": "No test suite detected", "stderr": "", "return_code": 0}

        result["passed"] = result.get("return_code", 1) == 0
        return result

    async def run_linter(self, repo_path: str, project_id: str = None) -> dict:
        """Run linter on the project."""
        result = await self.run_terminal("python -m flake8 --max-line-length=120 .", cwd=repo_path, case_id=project_id)
        return result

    def _get_tree(self, path: str, max_depth: int = 3, current_depth: int = 0) -> str:
        """Get directory tree as string."""
        if current_depth > max_depth:
            return ""
        p = Path(path)
        lines = []
        try:
            for item in sorted(p.iterdir()):
                if item.name.startswith(".") or item.name in ("node_modules", "__pycache__", ".git"):
                    continue
                prefix = "  " * current_depth
                if item.is_dir():
                    lines.append(f"{prefix}📁 {item.name}/")
                    lines.append(self._get_tree(str(item), max_depth, current_depth + 1))
                else:
                    lines.append(f"{prefix}📄 {item.name}")
        except PermissionError:
            pass
        return "\n".join(lines)

    async def get_projects(self) -> list[dict]:
        return await db_fetchall("SELECT * FROM code_projects ORDER BY last_activity DESC")

    async def get_terminal_history(self) -> list[dict]:
        return self._terminal_history[-50:]


coding_agent = CodingAgent()

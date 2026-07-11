"""
KARYA Node — ValETL Integration Module
Bridges the KARYA agent to ValETL (ETL Validation Agent) for:
- Database schema discovery
- Business rule parsing via AI
- Automated test case generation
- SQL query execution and validation
- DB migration validation
- Data quality analysis

ValETL has its own FastAPI server and CLI. This module can:
1. Launch the ValETL server
2. Call its API for validation tasks
3. Let the KARYA agent use it for data operations via natural language
"""
import asyncio
import json
import subprocess
import sys
import aiohttp
from pathlib import Path
from typing import Optional
from core.audit import audit
from core.agent import agent
from db.database import db_execute, db_fetchall, db_fetchone


VALETL_DIR = Path(__file__).parent.parent.parent.parent / "valAgent"
VALETL_PORT = 8000  # Default port


class ValETLBridge:
    """
    Integration bridge to ValETL for database validation,
    data migration checks, and AI-powered query generation.
    """

    def __init__(self):
        self._valetl_process: Optional[subprocess.Popen] = None
        self._base_url = f"http://localhost:{VALETL_PORT}"

    async def is_running(self) -> bool:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{self._base_url}/docs", timeout=aiohttp.ClientTimeout(total=3)) as r:
                    return r.status == 200
        except Exception:
            return False

    async def start_server(self) -> dict:
        """Start the ValETL FastAPI server."""
        if await self.is_running():
            return {"success": True, "message": "ValETL already running"}

        try:
            cmd = [sys.executable, str(VALETL_DIR / "main.py"), "serve"]
            self._valetl_process = subprocess.Popen(
                cmd,
                cwd=str(VALETL_DIR),
                creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
            )
            await asyncio.sleep(4)
            running = await self.is_running()
            return {"success": running, "pid": self._valetl_process.pid}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def validate_etl(
        self,
        business_rules: str,
        source_db_url: str,
        target_db_url: str,
        validation_name: str = "KARYA Validation"
    ) -> dict:
        """
        Run a full ETL validation using ValETL.
        Takes business rules in natural language and validates
        data between source and target databases.
        """
        if not await self.is_running():
            start = await self.start_server()
            if not start["success"]:
                return {"success": False, "error": "Could not start ValETL"}

        try:
            payload = {
                "business_rules": business_rules,
                "source_db_url": source_db_url,
                "target_db_url": target_db_url,
                "validation_name": validation_name
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self._base_url}/api/v1/validate",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=300)
                ) as response:
                    result = await response.json()

            await audit.complete("valetl", f"ETL validation: {validation_name}",
                                details={"rules_count": len(business_rules.split("\n"))})
            return {"success": True, "result": result}
        except Exception as e:
            await audit.error("valetl", "validate_etl", str(e))
            return {"success": False, "error": str(e)}

    async def discover_schema(self, db_url: str) -> dict:
        """Discover database schema via ValETL."""
        if not await self.is_running():
            await self.start_server()

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self._base_url}/api/v1/schema/discover",
                    json={"database_url": db_url},
                    timeout=aiohttp.ClientTimeout(total=60)
                ) as response:
                    return await response.json()
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def run_query(self, db_url: str, sql: str) -> dict:
        """Execute a SQL query via ValETL and return results."""
        if not await self.is_running():
            await self.start_server()

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self._base_url}/api/v1/query",
                    json={"database_url": db_url, "sql": sql},
                    timeout=aiohttp.ClientTimeout(total=60)
                ) as response:
                    return await response.json()
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def ai_query(self, natural_language: str, db_url: str) -> dict:
        """
        Use the KARYA agent to convert natural language to SQL,
        then execute via ValETL.
        """
        # Step 1: Use agent to generate SQL
        plan = await agent.reason(
            f"""Convert this natural language query to PostgreSQL SQL:
            "{natural_language}"
            Return JSON with: sql, explanation, tables_involved""",
            context={"query": natural_language}
        )

        sql = plan.get("action", {}).get("sql") if isinstance(plan.get("action"), dict) else None
        if not sql:
            sql = plan.get("decision", "")

        if not sql or not sql.strip().upper().startswith("SELECT"):
            return {"success": False, "error": "Could not generate valid SQL", "plan": plan}

        # Step 2: Execute via ValETL
        result = await self.run_query(db_url, sql)
        result["generated_sql"] = sql
        result["natural_language"] = natural_language

        await audit.act("valetl", "ai_query", natural_language[:60],
                       result={"sql": sql[:100]})
        return result

    async def validate_migration(
        self,
        source_url: str,
        target_url: str,
        description: str = "Validate data migration"
    ) -> dict:
        """
        AI-powered migration validation: auto-discovers schemas,
        generates rules, and validates.
        """
        # Step 1: Discover both schemas
        source_schema = await self.discover_schema(source_url)
        target_schema = await self.discover_schema(target_url)

        # Step 2: Use AI to generate validation rules
        rules_plan = await agent.reason(
            f"""Given these two database schemas, generate comprehensive ETL validation rules:

Source schema: {json.dumps(source_schema)[:2000]}
Target schema: {json.dumps(target_schema)[:2000]}

Context: {description}

Generate rules for: row counts, data completeness, null handling,
referential integrity, data transformations, and data quality.
Return as a bulleted list of business rules.""",
            context={"description": description}
        )

        rules_text = rules_plan.get("decision", "") or rules_plan.get("observation", "")
        if not rules_text:
            rules_text = "1. All source records should exist in target.\n2. Row counts should match."

        # Step 3: Run validation
        return await self.validate_etl(rules_text, source_url, target_url, description)


valetl_bridge = ValETLBridge()

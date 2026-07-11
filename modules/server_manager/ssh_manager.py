"""
KARYA Node — Server Manager
Expert server management for local and SSH-connected servers.
Monitors stats, manages services, tails logs, and provides AI recommendations.
"""
import asyncio
import json
from datetime import datetime
from typing import Optional
from core.audit import audit
from core.agent import agent
from db.database import db_fetchall, db_fetchone, db_execute


class LocalServerStats:
    """Local machine stats using psutil."""

    async def get_stats(self) -> dict:
        return await asyncio.to_thread(self._get_stats_sync)

    def _get_stats_sync(self) -> dict:
        try:
            import psutil
            cpu = psutil.cpu_percent(interval=1, percpu=True)
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage("/")
            net = psutil.net_io_counters()
            processes = []
            for proc in sorted(psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent']),
                               key=lambda p: p.info.get('cpu_percent', 0) or 0, reverse=True)[:10]:
                try:
                    processes.append(proc.info)
                except Exception:
                    pass
            return {
                "cpu": {"per_core": cpu, "total": sum(cpu) / len(cpu) if cpu else 0},
                "memory": {
                    "total_gb": round(mem.total / 1e9, 2),
                    "used_gb": round(mem.used / 1e9, 2),
                    "percent": mem.percent,
                    "available_gb": round(mem.available / 1e9, 2)
                },
                "disk": {
                    "total_gb": round(disk.total / 1e9, 2),
                    "used_gb": round(disk.used / 1e9, 2),
                    "percent": disk.percent,
                    "free_gb": round(disk.free / 1e9, 2)
                },
                "network": {
                    "bytes_sent_mb": round(net.bytes_sent / 1e6, 2),
                    "bytes_recv_mb": round(net.bytes_recv / 1e6, 2)
                },
                "top_processes": processes,
                "timestamp": datetime.utcnow().isoformat()
            }
        except ImportError:
            return {"error": "psutil not installed", "timestamp": datetime.utcnow().isoformat()}
        except Exception as e:
            return {"error": str(e), "timestamp": datetime.utcnow().isoformat()}


class SSHServerManager:
    """SSH-based remote server management via paramiko."""

    def __init__(self):
        self._connections: dict[str, any] = {}

    async def connect(self, host: str, port: int = 22, username: str = "root",
                     key_path: str = None, password: str = None) -> dict:
        """Establish SSH connection."""
        conn_id = f"{username}@{host}:{port}"
        try:
            import paramiko
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

            connect_kwargs = {"hostname": host, "port": port, "username": username, "timeout": 10}
            if key_path:
                connect_kwargs["key_filename"] = key_path
            elif password:
                connect_kwargs["password"] = password

            await asyncio.to_thread(client.connect, **connect_kwargs)
            self._connections[conn_id] = client

            await audit.log("server_manager", "ssh_connect", "success", details={"host": host, "port": port})
            await db_execute(
                "UPDATE server_connections SET status='connected', last_connected=CURRENT_TIMESTAMP WHERE host=? AND port=? AND username=?",
                (host, port, username)
            )
            return {"success": True, "connection_id": conn_id}
        except ImportError:
            return {"success": False, "error": "paramiko not installed"}
        except Exception as e:
            await audit.error("server_manager", "ssh_connect", str(e))
            return {"success": False, "error": str(e)}

    async def execute(self, conn_id: str, command: str) -> dict:
        """Execute command on remote server."""
        client = self._connections.get(conn_id)
        if not client:
            return {"success": False, "error": "Not connected"}

        try:
            stdin, stdout, stderr = await asyncio.to_thread(
                client.exec_command, command, timeout=30
            )
            out = stdout.read().decode("utf-8", errors="replace")
            err = stderr.read().decode("utf-8", errors="replace")
            exit_code = stdout.channel.recv_exit_status()

            await audit.act("server_manager", "ssh_execute", command, result={"exit_code": exit_code})
            return {"success": exit_code == 0, "stdout": out[:3000], "stderr": err[:500], "exit_code": exit_code}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_server_stats(self, conn_id: str) -> dict:
        """Get server resource usage via SSH."""
        commands = {
            "cpu": "top -bn1 | grep 'Cpu(s)' | awk '{print $2}'",
            "memory": "free -m | grep Mem",
            "disk": "df -h / | tail -1",
            "uptime": "uptime -p",
            "processes": "ps aux --sort=-%cpu | head -11"
        }
        stats = {}
        for key, cmd in commands.items():
            result = await self.execute(conn_id, cmd)
            stats[key] = result.get("stdout", "").strip()
        return stats

    async def manage_service(self, conn_id: str, service: str, action: str) -> dict:
        """Start/stop/restart/status a system service."""
        allowed_actions = {"start", "stop", "restart", "status", "enable", "disable"}
        if action not in allowed_actions:
            return {"success": False, "error": f"Invalid action: {action}"}

        cmd = f"sudo systemctl {action} {service}"
        result = await self.execute(conn_id, cmd)
        await audit.act("server_manager", f"service_{action}", f"{service}@{conn_id}", result=result)
        return result

    async def tail_log(self, conn_id: str, log_path: str, lines: int = 50) -> dict:
        """Tail a log file on the remote server."""
        result = await self.execute(conn_id, f"tail -n {lines} {log_path}")
        return result

    async def disconnect(self, conn_id: str):
        client = self._connections.pop(conn_id, None)
        if client:
            client.close()


class AIServerAdvisor:
    """AI-powered server analysis and recommendations."""

    async def analyze(self, stats: dict, context: str = "") -> dict:
        """Analyze server stats and provide actionable recommendations."""
        analysis = await agent.reason(
            """Analyze these server statistics and provide expert recommendations.
            Identify: critical issues, performance bottlenecks, security concerns, optimization opportunities.
            Return specific, actionable recommendations.""",
            context={"server_stats": stats, "additional_context": context}
        )
        return {
            "analysis": analysis.get("decision", ""),
            "observations": analysis.get("observation", ""),
            "recommendations": analysis.get("action", []),
            "confidence": analysis.get("confidence", 0),
            "timestamp": datetime.utcnow().isoformat()
        }

    async def diagnose_issue(self, issue: str, stats: dict) -> dict:
        """Diagnose a specific server issue with AI assistance."""
        diagnosis = await agent.reason(
            f"Diagnose this server issue: {issue}. Suggest step-by-step resolution commands.",
            context={"issue": issue, "server_stats": stats}
        )
        return {
            "diagnosis": diagnosis.get("decision", ""),
            "steps": diagnosis.get("action", []),
            "escalate": diagnosis.get("escalate", False)
        }


# Singletons
local_stats = LocalServerStats()
ssh_manager = SSHServerManager()
ai_advisor = AIServerAdvisor()

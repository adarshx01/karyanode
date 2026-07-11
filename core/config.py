"""
KARYA Node — Global Configuration
Loads from .env and provides typed settings across all modules.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent.parent

class Settings:
    # AI Models
    GOOGLE_API_KEY: str = os.getenv("GOOGLE_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash-exp")
    GEMMA_MODEL: str = os.getenv("GEMMA_MODEL", "gemma3")
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    # Server
    KARYA_HOST: str = os.getenv("KARYA_HOST", "0.0.0.0")
    KARYA_PORT: int = int(os.getenv("KARYA_PORT", "8765"))
    KARYA_DEBUG: bool = os.getenv("KARYA_DEBUG", "true").lower() == "true"

    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite+aiosqlite:///{BASE_DIR}/karya_node.db")
    LANGGRAPH_DB: str = os.getenv("LANGGRAPH_DB", str(BASE_DIR / "karya_checkpoints.db"))

    # Paths
    DATA_DIR: Path = BASE_DIR / "data"
    WORK_QUEUE_DIR: Path = Path(os.getenv("WORK_QUEUE_DIR", str(BASE_DIR / "data" / "queue")))
    OUTPUT_DIR: Path = Path(os.getenv("OUTPUT_DIR", str(BASE_DIR / "data" / "outputs")))
    SYNTHETIC_CASES_DIR: Path = Path(os.getenv("SYNTHETIC_CASES_DIR", str(BASE_DIR / "data" / "synthetic_cases")))
    ALLOWED_PATHS: list[str] = os.getenv("ALLOWED_PATHS", "./data,./outputs").split(",")

    # Policy Guard
    ALLOWED_APPS: list[str] = os.getenv("ALLOWED_APPS", "notepad.exe,calc.exe").split(",")
    ALLOWED_DOMAINS: list[str] = os.getenv(
        "ALLOWED_DOMAINS",
        "google.com,wikipedia.org,github.com,news.google.com"
    ).split(",")
    REQUIRE_APPROVAL_FOR_DELETE: bool = os.getenv("REQUIRE_APPROVAL_FOR_DELETE", "true").lower() == "true"
    REQUIRE_APPROVAL_FOR_EXTERNAL_SUBMIT: bool = os.getenv("REQUIRE_APPROVAL_FOR_EXTERNAL_SUBMIT", "true").lower() == "true"

    # Mem0
    MEM0_USER_ID: str = os.getenv("MEM0_USER_ID", "karya_agent_v1")

    # SSH / Server Manager
    SSH_HOST: str = os.getenv("SSH_HOST", "localhost")
    SSH_PORT: int = int(os.getenv("SSH_PORT", "22"))
    SSH_USERNAME: str = os.getenv("SSH_USERNAME", "karya")
    SSH_KEY_PATH: str = os.getenv("SSH_KEY_PATH", "~/.ssh/id_rsa")

    # Feature Toggles (can be overridden at runtime via DB)
    DEFAULT_ENABLED_MODULES: list[str] = [
        "work_queue", "document", "windows_app", "browser",
        "coding_agent", "creators_hub", "server_manager",
        "human_queue", "audit", "policy_guard", "verifier",
        "offline_sync", "memory"
    ]

    def ensure_dirs(self):
        for d in [self.DATA_DIR, self.WORK_QUEUE_DIR, self.OUTPUT_DIR, self.SYNTHETIC_CASES_DIR]:
            d.mkdir(parents=True, exist_ok=True)

settings = Settings()
settings.ensure_dirs()

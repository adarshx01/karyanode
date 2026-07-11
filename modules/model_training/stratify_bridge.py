"""
KARYA Node — StratifyLabs Integration Module
Bridges the KARYA agent to the StratifyLabs CV model training platform.
Supports: classification, detection, segmentation with 20+ architectures.

StratifyLabs exposes:
- Training API (port 8000): POST /train, POST /infer
- VisionTrain (port 8000): Full training pipeline via FastAPI
  Supports: resnet, efficientnet, vgg, mobilenet, vit, convnext, yolov3-v8,
            fasterrcnn, ssd, detr, unet, deeplabv3, segformer, mask2former, etc.
"""
import asyncio
import json
import subprocess
import sys
import aiohttp
from pathlib import Path
from typing import Optional
from datetime import datetime
from core.audit import audit
from core.agent import agent
from core.config import settings
from db.database import db_execute, db_fetchall, db_fetchone


STRATIFY_DIR = Path(__file__).parent.parent.parent.parent / "StratifyLabs"
# NOTE: ValETL also defaults to port 8000, so StratifyLabs training is launched
# on 8003 (via --training-port) to avoid a port collision when both are running.
TRAINING_PORT = 8003
INFERENCE_PORT = 8001

SUPPORTED_TASKS = {
    "classification": [
        "resnet", "efficientnet", "vgg", "inception", "mobilenet",
        "densenet", "vit", "convnext"
    ],
    "detection": [
        "yolov3", "yolov4", "yolov5", "yolov8", "fasterrcnn", "ssd",
        "retinanet", "efficientdet", "detr", "maskrcnn"
    ],
    "segmentation": [
        "unet", "deeplabv3", "pspnet", "segnet", "fcn", "maskrcnn",
        "yolact", "segformer", "mask2former"
    ]
}


class ModelTrainingAgent:
    """
    AI-powered interface to StratifyLabs for automated model training.
    The KARYA agent understands training tasks in natural language,
    selects architecture, configures hyperparams, launches training,
    monitors progress, and runs inference.
    """

    def __init__(self):
        self._training_process: Optional[subprocess.Popen] = None
        self._base_url = f"http://localhost:{TRAINING_PORT}"

    async def is_stratify_running(self) -> bool:
        """Check if StratifyLabs training server is running."""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{self._base_url}/docs", timeout=aiohttp.ClientTimeout(total=3)) as r:
                    return r.status == 200
        except Exception:
            return False

    async def start_stratify(self, task: str = None, model_name: str = None) -> dict:
        """Launch the StratifyLabs training service."""
        if await self.is_stratify_running():
            return {"success": True, "message": "StratifyLabs already running"}

        cmd = [sys.executable, str(STRATIFY_DIR / "main.py"), "--training-port", str(TRAINING_PORT), "--disable-inference"]
        if task:
            cmd.extend(["--task", task])

        try:
            self._training_process = subprocess.Popen(
                cmd,
                cwd=str(STRATIFY_DIR),
                creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
            )
            await asyncio.sleep(5)  # Wait for server startup

            running = await self.is_stratify_running()
            await audit.act("model_training", "start_stratify", str(STRATIFY_DIR),
                           result={"running": running})
            return {"success": running, "pid": self._training_process.pid}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def plan_training(self, user_request: str) -> dict:
        """
        Use the KARYA agent to plan a training job from natural language.
        e.g. "Train a YOLOv8 model on my pothole detection dataset at C:\\data\\potholes"
        """
        plan = await agent.reason(
            f"""The user wants to train a computer vision model. Plan the training job.

User request: {user_request}

Available tasks and models:
{json.dumps(SUPPORTED_TASKS, indent=2)}

Return JSON with:
- task: classification | detection | segmentation
- model: one of the supported model names
- dataset_path: path to dataset (ask user if not provided)
- epochs: suggested number of epochs (default 50)
- image_size: training image size (default 640)
- optimizer: sgd | adam | adamw (default adam)
- learning_rate: suggested learning rate
- batch_size: suggested batch size
- reasoning: why you chose this configuration
- needs_user_input: true if you need more info from the user
- questions: list of questions for the user if needed""",
            context={"request": user_request, "supported": SUPPORTED_TASKS}
        )
        return plan

    async def start_training(
        self,
        task: str,
        model_name: str,
        dataset_path: str,
        epochs: int = 50,
        image_size: int = 640,
        batch_size: int = 16,
        learning_rate: float = 0.001,
        optimizer: str = "adam",
        job_id: str = None
    ) -> dict:
        """Start a training job on StratifyLabs."""
        import uuid
        job_id = job_id or str(uuid.uuid4())

        # Validate inputs
        if task not in SUPPORTED_TASKS:
            return {"success": False, "error": f"Invalid task: {task}. Valid: {list(SUPPORTED_TASKS.keys())}"}
        if model_name not in SUPPORTED_TASKS[task]:
            return {"success": False, "error": f"Invalid model for {task}: {model_name}. Valid: {SUPPORTED_TASKS[task]}"}
        if not Path(dataset_path).exists():
            return {"success": False, "error": f"Dataset path not found: {dataset_path}"}

        # Ensure StratifyLabs is running
        if not await self.is_stratify_running():
            start_result = await self.start_stratify(task, model_name)
            if not start_result.get("success"):
                return {"success": False, "error": "Could not start StratifyLabs"}

        # Save job to DB
        await db_execute(
            """INSERT INTO training_jobs
               (id, task, model_name, dataset_path, epochs, image_size,
                batch_size, learning_rate, optimizer, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'running', CURRENT_TIMESTAMP)""",
            (job_id, task, model_name, dataset_path, epochs, image_size,
             batch_size, learning_rate, optimizer)
        )

        # Call training API
        try:
            payload = {
                "task": task,
                "model": model_name,
                "dataset_path": dataset_path,
                "epochs": epochs,
                "image_size": image_size,
                "batch_size": batch_size,
                "learning_rate": learning_rate,
                "optimizer": optimizer
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self._base_url}/train",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=3600)  # 1hr timeout for training
                ) as response:
                    result = await response.json()

            await db_execute(
                "UPDATE training_jobs SET status='completed', completed_at=CURRENT_TIMESTAMP WHERE id=?",
                (job_id,)
            )
            await audit.complete("model_training", f"Training completed: {model_name}", job_id,
                                details={"task": task, "epochs": epochs})

            return {"success": True, "job_id": job_id, "result": result}
        except asyncio.TimeoutError:
            await db_execute("UPDATE training_jobs SET status='timeout' WHERE id=?", (job_id,))
            return {"success": False, "job_id": job_id, "error": "Training timed out (>1hr)"}
        except Exception as e:
            await db_execute("UPDATE training_jobs SET status='failed' WHERE id=?", (job_id,))
            await audit.error("model_training", "training", str(e), job_id)
            return {"success": False, "job_id": job_id, "error": str(e)}

    async def run_inference(self, image_path: str, model_path: str = None) -> dict:
        """Run inference on an image using the trained model."""
        if not await self.is_stratify_running():
            return {"success": False, "error": "StratifyLabs not running"}

        try:
            async with aiohttp.ClientSession() as session:
                with open(image_path, "rb") as f:
                    data = aiohttp.FormData()
                    data.add_field("file", f, filename=Path(image_path).name)
                    async with session.post(f"{self._base_url}/infer", data=data) as response:
                        if response.status == 200:
                            result_bytes = await response.read()
                            output_path = settings.OUTPUT_DIR / "inference" / f"result_{datetime.now().strftime('%H%M%S')}.jpg"
                            output_path.parent.mkdir(parents=True, exist_ok=True)
                            output_path.write_bytes(result_bytes)
                            return {"success": True, "output_path": str(output_path)}
                        else:
                            return {"success": False, "error": f"Inference failed: {response.status}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_training_jobs(self) -> list[dict]:
        return await db_fetchall("SELECT * FROM training_jobs ORDER BY created_at DESC LIMIT 20")

    async def get_training_job(self, job_id: str) -> Optional[dict]:
        return await db_fetchone("SELECT * FROM training_jobs WHERE id=?", (job_id,))

    async def get_supported_models(self) -> dict:
        return SUPPORTED_TASKS


model_trainer = ModelTrainingAgent()

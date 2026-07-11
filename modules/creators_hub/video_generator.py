"""
KARYA Node — Video Editor Agent (Gemini Omni Flash)
Uses gemini-omni-flash-preview via the Interactions API for:
- Text-to-video generation
- Image-to-video animation
- Stateful conversational video editing
- Multi-turn iterative refinement
- Style transfers, element swapping, motion control

Also chains Nano Banana 2 Lite for ultra-fast image generation into Omni Flash.
"""
import asyncio
import base64
import json
import uuid
import time
from pathlib import Path
from datetime import datetime
from typing import Optional, Any
from core.audit import audit
from core.config import settings
from db.database import db_execute, db_fetchall, db_fetchone


OMNI_MODEL = "gemini-omni-flash-preview"
IMAGE_MODEL = "gemini-3.1-flash-image"  # Nano Banana 2


class VideoEditorAgent:
    """
    Full-featured video generation and editing agent using Gemini Omni Flash.
    Supports multi-turn conversational editing via the Interactions API.
    """

    def __init__(self):
        self._output_dir = settings.OUTPUT_DIR / "videos"
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._client = None
        self._interaction_cache: dict[str, str] = {}  # job_id -> interaction_id

    def _get_client(self):
        if self._client is None:
            from google import genai
            self._client = genai.Client(api_key=settings.GOOGLE_API_KEY)
        return self._client

    # ── Text-to-Video ──────────────────────────────────────────────────────────

    async def text_to_video(
        self,
        prompt: str,
        aspect_ratio: str = "16:9",
        job_id: str = None
    ) -> dict:
        """Generate video from text prompt using Omni Flash."""
        job_id = job_id or str(uuid.uuid4())
        await self._save_job(job_id, prompt, "text_to_video")

        try:
            client = self._get_client()
            interaction = await asyncio.to_thread(
                client.interactions.create,
                model=OMNI_MODEL,
                input=prompt,
                response_format={"type": "video", "aspect_ratio": aspect_ratio}
            )

            output_path = self._output_dir / f"{job_id}.mp4"
            if interaction.output_video and interaction.output_video.data:
                video_bytes = base64.b64decode(interaction.output_video.data)
                output_path.write_bytes(video_bytes)
            else:
                # Try URI delivery for large videos
                output_path = await self._download_via_uri(client, interaction, job_id)

            self._interaction_cache[job_id] = interaction.id

            await self._update_job(job_id, "completed", str(output_path))
            await audit.complete("video_editor", f"Generated video: {prompt[:60]}", details={
                "job_id": job_id, "interaction_id": interaction.id, "output": str(output_path)
            })

            return {
                "job_id": job_id,
                "interaction_id": interaction.id,
                "status": "completed",
                "output_path": str(output_path),
                "can_edit": True
            }
        except Exception as e:
            await self._update_job(job_id, "failed")
            await audit.error("video_editor", "text_to_video", str(e))
            return {"job_id": job_id, "status": "failed", "error": str(e)}

    # ── Image-to-Video ─────────────────────────────────────────────────────────

    async def image_to_video(
        self,
        image_path: str,
        prompt: str,
        job_id: str = None
    ) -> dict:
        """Animate an image into a video using Omni Flash."""
        job_id = job_id or str(uuid.uuid4())
        await self._save_job(job_id, prompt, "image_to_video")

        try:
            client = self._get_client()

            # Read and encode image
            image_bytes = Path(image_path).read_bytes()
            b64_image = base64.b64encode(image_bytes).decode("utf-8")
            mime = "image/jpeg" if image_path.lower().endswith((".jpg", ".jpeg")) else "image/png"

            interaction = await asyncio.to_thread(
                client.interactions.create,
                model=OMNI_MODEL,
                input=[
                    {"type": "image", "data": b64_image, "mime_type": mime},
                    {"type": "text", "text": prompt}
                ],
                generation_config={"video_config": {"task": "image_to_video"}}
            )

            output_path = self._output_dir / f"{job_id}.mp4"
            if interaction.output_video and interaction.output_video.data:
                output_path.write_bytes(base64.b64decode(interaction.output_video.data))

            self._interaction_cache[job_id] = interaction.id
            await self._update_job(job_id, "completed", str(output_path))

            return {
                "job_id": job_id,
                "interaction_id": interaction.id,
                "status": "completed",
                "output_path": str(output_path),
                "can_edit": True
            }
        except Exception as e:
            await self._update_job(job_id, "failed")
            return {"job_id": job_id, "status": "failed", "error": str(e)}

    # ── Conversational Video Editing ───────────────────────────────────────────

    async def edit_video(
        self,
        job_id: str,
        edit_prompt: str
    ) -> dict:
        """
        Edit a previously generated video conversationally.
        Uses previous_interaction_id for multi-turn editing.
        """
        previous_id = self._interaction_cache.get(job_id)
        if not previous_id:
            return {"status": "failed", "error": "No previous interaction found. Generate a video first."}

        try:
            client = self._get_client()
            interaction = await asyncio.to_thread(
                client.interactions.create,
                model=OMNI_MODEL,
                previous_interaction_id=previous_id,
                input=edit_prompt
            )

            edit_id = str(uuid.uuid4())[:8]
            output_path = self._output_dir / f"{job_id}_edit_{edit_id}.mp4"
            if interaction.output_video and interaction.output_video.data:
                output_path.write_bytes(base64.b64decode(interaction.output_video.data))

            # Update interaction cache to new ID for chaining
            self._interaction_cache[job_id] = interaction.id

            await audit.act("video_editor", "edit_video", edit_prompt[:60], details={
                "job_id": job_id, "edit_prompt": edit_prompt, "new_interaction_id": interaction.id
            })

            return {
                "job_id": job_id,
                "edit_id": edit_id,
                "interaction_id": interaction.id,
                "status": "completed",
                "output_path": str(output_path),
                "can_edit_further": True
            }
        except Exception as e:
            await audit.error("video_editor", "edit_video", str(e))
            return {"job_id": job_id, "status": "failed", "error": str(e)}

    # ── Edit Uploaded Video ────────────────────────────────────────────────────

    async def edit_uploaded_video(
        self,
        video_path: str,
        edit_prompt: str,
        job_id: str = None
    ) -> dict:
        """Upload and edit an existing video file."""
        job_id = job_id or str(uuid.uuid4())
        await self._save_job(job_id, edit_prompt, "edit_uploaded")

        try:
            client = self._get_client()

            # Upload via Files API
            video_file = await asyncio.to_thread(
                client.files.upload, file=video_path
            )

            # Poll until processed
            while video_file.state == "PROCESSING":
                await asyncio.sleep(5)
                video_file = await asyncio.to_thread(
                    client.files.get, name=video_file.name
                )

            if video_file.state == "FAILED":
                return {"job_id": job_id, "status": "failed", "error": "Video processing failed"}

            interaction = await asyncio.to_thread(
                client.interactions.create,
                model=OMNI_MODEL,
                input=[
                    {"type": "document", "uri": video_file.uri},
                    {"type": "text", "text": edit_prompt}
                ]
            )

            output_path = self._output_dir / f"{job_id}_edited.mp4"
            if interaction.output_video and interaction.output_video.data:
                output_path.write_bytes(base64.b64decode(interaction.output_video.data))

            self._interaction_cache[job_id] = interaction.id
            await self._update_job(job_id, "completed", str(output_path))

            return {
                "job_id": job_id,
                "interaction_id": interaction.id,
                "status": "completed",
                "output_path": str(output_path),
                "can_edit": True
            }
        except Exception as e:
            await self._update_job(job_id, "failed")
            return {"job_id": job_id, "status": "failed", "error": str(e)}

    # ── Reference-based Video ──────────────────────────────────────────────────

    async def reference_to_video(
        self,
        reference_images: list[str],
        prompt: str,
        job_id: str = None
    ) -> dict:
        """Generate video using reference images (subject/style transfer)."""
        job_id = job_id or str(uuid.uuid4())

        try:
            client = self._get_client()
            input_parts = []

            for i, img_path in enumerate(reference_images[:3]):
                img_bytes = Path(img_path).read_bytes()
                b64 = base64.b64encode(img_bytes).decode("utf-8")
                mime = "image/jpeg" if img_path.lower().endswith((".jpg", ".jpeg")) else "image/png"
                input_parts.append({"type": "image", "data": b64, "mime_type": mime})

            input_parts.append({"type": "text", "text": prompt})

            interaction = await asyncio.to_thread(
                client.interactions.create,
                model=OMNI_MODEL,
                input=input_parts,
                generation_config={"video_config": {"task": "reference_to_video"}}
            )

            output_path = self._output_dir / f"{job_id}.mp4"
            if interaction.output_video and interaction.output_video.data:
                output_path.write_bytes(base64.b64decode(interaction.output_video.data))

            self._interaction_cache[job_id] = interaction.id
            return {"job_id": job_id, "status": "completed", "output_path": str(output_path), "can_edit": True}
        except Exception as e:
            return {"job_id": job_id, "status": "failed", "error": str(e)}

    # ── Nano Banana Image → Omni Flash Video Pipeline ──────────────────────────

    async def image_gen_to_video(
        self,
        image_prompt: str,
        video_prompt: str,
        job_id: str = None
    ) -> dict:
        """
        Pipeline: Generate image via Nano Banana 2 Lite → animate via Omni Flash.
        """
        job_id = job_id or str(uuid.uuid4())

        try:
            client = self._get_client()

            # Step 1: Generate image with Nano Banana 2
            await audit.observe("video_editor", "Generating base image via Nano Banana 2", job_id)
            img_interaction = await asyncio.to_thread(
                client.interactions.create,
                model=IMAGE_MODEL,
                input=image_prompt
            )

            if not img_interaction.output_image or not img_interaction.output_image.data:
                return {"job_id": job_id, "status": "failed", "error": "Image generation failed"}

            # Save intermediate image
            img_path = self._output_dir / f"{job_id}_base.png"
            img_path.write_bytes(base64.b64decode(img_interaction.output_image.data))

            # Step 2: Animate image with Omni Flash
            await audit.observe("video_editor", "Animating image via Omni Flash", job_id)
            result = await self.image_to_video(str(img_path), video_prompt, job_id)
            result["base_image_path"] = str(img_path)
            result["pipeline"] = "nano_banana_to_omni_flash"

            return result
        except Exception as e:
            return {"job_id": job_id, "status": "failed", "error": str(e)}

    # ── URI Delivery for Large Videos ──────────────────────────────────────────

    async def _download_via_uri(self, client, interaction, job_id: str) -> Path:
        """Download video via URI for large files (>4MB)."""
        output_path = self._output_dir / f"{job_id}.mp4"

        if hasattr(interaction, 'output_video') and interaction.output_video:
            video_output = interaction.output_video
            if hasattr(video_output, 'uri') and video_output.uri:
                file_name = video_output.uri.split("/")[-1]
                while True:
                    f_info = await asyncio.to_thread(
                        client.files.get, name=f"files/{file_name}"
                    )
                    if f_info.state.name == "ACTIVE":
                        break
                    elif f_info.state.name == "FAILED":
                        raise RuntimeError("Video generation failed")
                    await asyncio.sleep(5)

                video_bytes = await asyncio.to_thread(
                    client.files.download, file=video_output.uri
                )
                output_path.write_bytes(video_bytes)

        return output_path

    # ── Trending Content Analysis ──────────────────────────────────────────────

    async def analyze_trending(self, category: str = "technology") -> list[dict]:
        """Use AI to suggest trending video topics."""
        from core.agent import agent
        result = await agent.reason(
            f"Generate 10 trending video topic ideas for {category} in India. "
            "Include: title, script_hook, visual_style, target_duration_seconds, estimated_engagement.",
            context={"category": category, "platform": "YouTube/Instagram", "region": "India"}
        )
        return result.get("action", []) if isinstance(result.get("action"), list) else [
            {"title": f"Top {category} trends 2025", "hook": "Must watch", "visual_style": "cinematic"},
        ]

    # ── DB helpers ─────────────────────────────────────────────────────────────

    async def _save_job(self, job_id: str, prompt: str, task_type: str):
        await db_execute(
            """INSERT INTO video_jobs (id, title, topic, status, created_at, metadata)
               VALUES (?, ?, ?, 'processing', CURRENT_TIMESTAMP, ?)""",
            (job_id, f"Video: {prompt[:50]}", prompt, json.dumps({"task_type": task_type}))
        )

    async def _update_job(self, job_id: str, status: str, output_path: str = None):
        if output_path:
            await db_execute(
                "UPDATE video_jobs SET status=?, output_path=?, completed_at=CURRENT_TIMESTAMP WHERE id=?",
                (status, output_path, job_id)
            )
        else:
            await db_execute("UPDATE video_jobs SET status=? WHERE id=?", (status, job_id))

    async def get_jobs(self) -> list[dict]:
        return await db_fetchall("SELECT * FROM video_jobs ORDER BY created_at DESC LIMIT 30")

    async def get_job(self, job_id: str) -> Optional[dict]:
        return await db_fetchone("SELECT * FROM video_jobs WHERE id=?", (job_id,))


video_editor = VideoEditorAgent()

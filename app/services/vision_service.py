"""
Vision service backed by NVIDIA NIM multimodal models.
"""

from __future__ import annotations

import base64
import io
import logging
from pathlib import Path
from typing import Optional

from PIL import Image

from config import NIM_MODEL_VISION
from app.services.nim_service import NIMService

logger = logging.getLogger("J.A.R.V.I.S")


class VisionService:
    """Describe images using the configured NVIDIA NIM vision model."""

    MAX_DIMENSION = 1568
    JPEG_QUALITY = 85

    def __init__(self, nim_service: Optional[NIMService] = None) -> None:
        self.nim_service = nim_service or NIMService()
        self._vision_model = NIM_MODEL_VISION
        if self.nim_service.is_vision_configured():
            logger.info("VisionService: NVIDIA NIM vision enabled (%s)", self._vision_model)
        else:
            logger.warning("VisionService: NVIDIA NIM vision is not configured")

    def describe_image(
        self,
        prompt: str,
        image_base64: str,
        mime_type: str = "image/jpeg",
    ) -> str:
        """
        Answer a question about an image or describe it concisely.
        """
        if not prompt or not image_base64:
            return "No image or prompt provided."
        if not self.nim_service.is_vision_configured():
            return "Vision analysis is unavailable because NVIDIA NIM vision is not configured."

        try:
            result = self.nim_service.get_vision_completion(
                prompt=prompt,
                image_base64=image_base64,
                mime_type=mime_type,
            ).strip()
            if result:
                return result
            logger.warning("NIM vision returned an empty response for model %s", self._vision_model)
        except Exception as exc:
            logger.warning("NIM vision request failed: %s", exc)

        return "I couldn't analyze the image with NVIDIA NIM vision."

    def describe_image_file(
        self,
        file_path: str,
        prompt: str = "What is in this image? Describe it concisely.",
        mime_type: Optional[str] = None,
    ) -> str:
        """
        Load an image from disk, encode it, and describe it.
        """
        path = Path(file_path)
        if not path.exists() or not path.is_file():
            return f"File not found: {file_path}"

        suffix = path.suffix.lower()
        if mime_type is None:
            mime_type = {
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".png": "image/png",
                ".gif": "image/gif",
                ".webp": "image/webp",
                ".bmp": "image/bmp",
            }.get(suffix, "image/jpeg")
        try:
            encoded, mime_type = self._encode_for_nim(path, mime_type)
        except Exception as exc:
            logger.warning("Could not read image file %s: %s", file_path, exc)
            return f"Could not read image file: {exc}"
        return self.describe_image(prompt, encoded, mime_type)

    def _encode_for_nim(self, path: Path, mime_type: str) -> tuple[str, str]:
        """
        Normalize large or lossless images into a smaller JPEG payload for NIM.
        """
        with Image.open(path) as image:
            if image.mode not in ("RGB", "L"):
                image = image.convert("RGB")
            elif image.mode == "L":
                image = image.convert("RGB")

            image.thumbnail((self.MAX_DIMENSION, self.MAX_DIMENSION))
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=self.JPEG_QUALITY, optimize=True)
            encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
            logger.info(
                "VisionService prepared image %s for NIM (%sx%s, %s bytes)",
                path.name,
                image.width,
                image.height,
                buffer.tell(),
            )
            return encoded, "image/jpeg"

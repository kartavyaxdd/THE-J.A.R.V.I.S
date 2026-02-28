"""
Vision Service — Image understanding with Groq (primary) and Ollama (fallback)
==============================================================================
Uses Groq's free-tier vision models (Llama 4 Scout). On failure (rate limit,
error, or no key), falls back to local Ollama (e.g. llava:7b).
Pull Ollama model: ollama pull llava:7b
"""

import base64
import json
import logging
import urllib.request
from pathlib import Path
from typing import Optional

from config import (
    GROQ_API_KEYS,
    GROQ_MODEL_VISION,
    OLLAMA_BASE_URL,
    OLLAMA_VISION_MODEL,
    PREFER_OLLAMA_VISION,
)

logger = logging.getLogger("J.A.R.V.I.S")

# Groq API is OpenAI-compatible
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


def _groq_vision(prompt: str, image_base64: str, mime_type: str = "image/jpeg") -> Optional[str]:
    """Call Groq vision API. Tries all configured keys. Returns response text or None on failure."""
    if not GROQ_API_KEYS or not image_base64:
        return None
    data_url = f"data:{mime_type};base64,{image_base64}"
    body = {
        "model": GROQ_MODEL_VISION,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
        "max_tokens": 1024,
    }
    last_err = None
    for key in GROQ_API_KEYS:
        if not key:
            continue
        req = urllib.request.Request(
            GROQ_CHAT_URL,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode())
                choice = data.get("choices", [{}])[0]
                msg = choice.get("message", {})
                return (msg.get("content") or "").strip()
        except Exception as e:
            last_err = e
            err_str = str(e).lower()
            if "403" in err_str or "forbidden" in err_str:
                logger.warning(
                    "Groq vision 403: Enable vision models in Groq Console → Settings → Model Permissions, "
                    "or set PREFER_OLLAMA_VISION=true to use Ollama first."
                )
            else:
                logger.warning("Groq vision (key) failed: %s", e)
    if last_err:
        logger.warning("Groq vision: all keys failed")
    return None


def _ollama_vision(prompt: str, image_base64: str) -> Optional[str]:
    """Call local Ollama vision API. Returns response text or None on failure."""
    url = f"{OLLAMA_BASE_URL.rstrip('/')}/api/chat"
    body = {
        "model": OLLAMA_VISION_MODEL,
        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": [image_base64],
            }
        ],
        "stream": False,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode())
            msg = data.get("message", {})
            return (msg.get("content") or "").strip()
    except Exception as e:
        err_str = str(e).lower()
        if "refused" in err_str or "10061" in err_str or "connection" in err_str:
            logger.warning(
                "Ollama not reachable at %s. Start Ollama (run the app or 'ollama serve'), then: ollama pull %s",
                OLLAMA_BASE_URL,
                OLLAMA_VISION_MODEL,
            )
        else:
            logger.warning("Ollama vision failed: %s", e)
        return None


def _ollama_available() -> bool:
    """Quick check if Ollama is reachable (for startup log)."""
    try:
        req = urllib.request.Request(
            f"{OLLAMA_BASE_URL.rstrip('/')}/api/tags",
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=2) as _:
            return True
    except Exception:
        return False


class VisionService:
    """
    Describe or answer questions about images. Tries Groq first, then Ollama.
    """

    def __init__(self):
        self._groq_available = bool(GROQ_API_KEYS)
        self._prefer_ollama = PREFER_OLLAMA_VISION
        ollama_ok = _ollama_available()
        if not ollama_ok:
            logger.info(
                "VisionService: Ollama not running. Start Ollama, then run: ollama pull %s",
                OLLAMA_VISION_MODEL,
            )
        logger.info(
            "VisionService: %s (%s), Ollama %s (%s @ %s)",
            "Ollama first" if self._prefer_ollama else "Groq primary",
            GROQ_MODEL_VISION if self._groq_available else "no key",
            "ready" if ollama_ok else "not running",
            OLLAMA_VISION_MODEL,
            OLLAMA_BASE_URL,
        )

    def describe_image(
        self,
        prompt: str,
        image_base64: str,
        mime_type: str = "image/jpeg",
    ) -> str:
        """
        Answer a question about an image (or describe it). Uses Groq first, then Ollama.
        prompt: e.g. "What is in this image?" or "Read the text in this screenshot."
        image_base64: base64-encoded image bytes (no data URL prefix).
        """
        if not prompt or not image_base64:
            return "No image or prompt provided."
        # Try Ollama first if preferred (avoids Groq 403 when vision not enabled in project)
        if self._prefer_ollama:
            out = _ollama_vision(prompt, image_base64)
            if out:
                logger.info("Vision: Ollama succeeded")
                return out
            out = _groq_vision(prompt, image_base64, mime_type)
            if out:
                logger.info("Vision: Groq fallback succeeded")
                return out
        else:
            out = _groq_vision(prompt, image_base64, mime_type)
            if out:
                logger.info("Vision: Groq succeeded")
                return out
            out = _ollama_vision(prompt, image_base64)
            if out:
                logger.info("Vision: Ollama fallback succeeded")
                return out
        return (
            "I couldn't analyze the image. "
            "Start Ollama (open the Ollama app or run 'ollama serve'), then in a terminal run: ollama pull llava:7b"
        )

    def describe_image_file(
        self,
        file_path: str,
        prompt: str = "What is in this image? Describe it concisely.",
        mime_type: Optional[str] = None,
    ) -> str:
        """
        Load image from file path, encode to base64, and describe.
        mime_type: inferred from suffix if not set (image/jpeg, image/png, etc.).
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
            }.get(suffix, "image/jpeg")
        try:
            b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        except Exception as e:
            return f"Could not read image file: {e}"
        return self.describe_image(prompt, b64, mime_type)

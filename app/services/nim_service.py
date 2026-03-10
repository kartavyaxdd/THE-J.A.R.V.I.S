"""
NVIDIA NIM service using the OpenAI-compatible API surface.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any, Dict, List, Optional

from openai import OpenAI

from config import NIM_API_KEY, NIM_BASE_URL, NIM_MODEL_DEEPSEEK, NIM_MODEL_KIMI, NIM_MODEL_VISION

logger = logging.getLogger("J.A.R.V.I.S")


class NIMService:
    """Wrapper for NVIDIA NIM models used for coding and agentic reasoning."""

    def __init__(self) -> None:
        self._api_key = NIM_API_KEY
        self._base_url = NIM_BASE_URL.rstrip("/")
        self._deepseek_model = NIM_MODEL_DEEPSEEK
        self._kimi_model = NIM_MODEL_KIMI
        self._vision_model = NIM_MODEL_VISION
        self._client: Optional[OpenAI] = None
        self._cache: Dict[str, tuple[str, float]] = {}
        self._cache_lock = threading.RLock()
        self._cache_ttl_seconds = 300
        self._timeout_seconds = 120

        if self.is_configured():
            self._client = OpenAI(
                api_key=self._api_key,
                base_url=self._base_url,
                timeout=self._timeout_seconds,
            )
            logger.info("NVIDIA NIM service initialized")
        else:
            logger.warning("NVIDIA NIM service not configured; falling back to Groq where needed")

    def is_configured(self) -> bool:
        """Return True when the NIM client can be used."""
        return bool(self._api_key and self._base_url and self._deepseek_model and self._kimi_model)

    def is_vision_configured(self) -> bool:
        """Return True when the NIM client can be used for multimodal requests."""
        return bool(self.is_configured() and self._vision_model)

    def get_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: Optional[int] = None,
        extra_body: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Get a text completion from the requested NIM model."""
        if not self.is_configured() or not self._client:
            return ""

        request_model = model or self._deepseek_model
        cache_key = self._make_cache_key(messages, request_model, temperature, max_tokens, extra_body)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            response = self._client.chat.completions.create(
                model=request_model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                extra_body=extra_body,
            )
            content = response.choices[0].message.content or ""
            self._cache_put(cache_key, content)
            return content
        except Exception as exc:
            logger.error("NIM completion failed for model %s: %s", request_model, exc)
            return ""

    def get_json_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Get a JSON object from a NIM model with safe parsing."""
        raw = self.get_completion(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return self._safe_json_parse(raw)

    def get_reasoning_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.2,
        max_tokens: Optional[int] = 900,
    ) -> str:
        """Run a reasoning-heavy completion using the configured Kimi model."""
        return self.get_completion(
            messages=messages,
            model=self._kimi_model,
            temperature=temperature,
            max_tokens=max_tokens,
            extra_body={"chat_template_kwargs": {"thinking": True}},
        )

    def get_deepseek_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.2,
        max_tokens: Optional[int] = 1200,
    ) -> str:
        """Run a coding/review completion using the configured DeepSeek model."""
        return self.get_completion(
            messages=messages,
            model=self._deepseek_model,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def get_vision_completion(
        self,
        prompt: str,
        image_base64: str,
        mime_type: str = "image/jpeg",
        model: Optional[str] = None,
        max_tokens: Optional[int] = 700,
    ) -> str:
        """Run an image understanding request against the configured NIM VLM."""
        if not self.is_vision_configured() or not self._client or not prompt or not image_base64:
            return ""

        data_url = f"data:{mime_type};base64,{image_base64}"
        messages: List[Dict[str, Any]] = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ]
        return self.get_completion(
            messages=messages,
            model=model or self._vision_model,
            temperature=0.2,
            max_tokens=max_tokens,
        )

    def _invoke_llm(self, prompt_template: Any, chat_history: List[Any], user_prompt: str, model_task: str = "deepseek") -> str:
        """Compatibility wrapper matching the Groq service call shape used by agent nodes."""
        try:
            if hasattr(prompt_template, "format_messages"):
                formatted = prompt_template.format_messages(question=user_prompt)
                messages = []
                for item in formatted:
                    role = getattr(item, "type", "human")
                    content = getattr(item, "content", "")
                    messages.append({
                        "role": "assistant" if role == "ai" else "user" if role == "human" else role,
                        "content": content,
                    })
            else:
                messages = prompt_template
        except Exception as exc:
            logger.error("Failed to format NIM prompt: %s", exc)
            return ""

        if model_task == "reasoning":
            return self.get_reasoning_completion(messages, max_tokens=900)
        return self.get_deepseek_completion(messages, max_tokens=1200)

    def _get_completion(self, messages: List[Dict[str, str]], model_task: str = "deepseek") -> str:
        """Compatibility wrapper matching the Groq helper used by agent nodes."""
        if model_task == "reasoning":
            return self.get_reasoning_completion(messages, max_tokens=900)
        return self.get_deepseek_completion(messages, max_tokens=1200)

    def _safe_json_parse(self, raw_text: str) -> Dict[str, Any]:
        """Extract and parse the first JSON object in a model response."""
        text = (raw_text or "").strip()
        if not text:
            return {}
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return {}
        try:
            parsed = json.loads(text[start:end + 1])
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}

    def _make_cache_key(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: Optional[int],
        extra_body: Optional[Dict[str, Any]],
    ) -> str:
        payload = json.dumps({
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "extra_body": extra_body,
            "messages": messages,
        }, sort_keys=True)
        return payload

    def _cache_get(self, key: str) -> Optional[str]:
        with self._cache_lock:
            cached = self._cache.get(key)
            if not cached:
                return None
            value, ts = cached
            if time.time() - ts > self._cache_ttl_seconds:
                self._cache.pop(key, None)
                return None
            return value

    def _cache_put(self, key: str, value: str) -> None:
        with self._cache_lock:
            self._cache[key] = (value, time.time())

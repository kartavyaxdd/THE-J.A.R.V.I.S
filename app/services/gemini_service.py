"""
Gemini chatbot service.

This service is intentionally scoped to ordinary conversation flows.
It does not replace Groq or NVIDIA NIM for agentic, coding, or automation work.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Dict, Iterator, List, Optional, Tuple

import requests

from config import GEMINI_API_KEYS, GEMINI_CHAT_ENABLED, GEMINI_MODEL_FAST, GEMINI_MODEL_MAIN
from app.services.usage_tracker import UsageTracker

logger = logging.getLogger("J.A.R.V.I.S")

_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
_DEFAULT_TIMEOUT = (10, 45)


class GeminiService:
    """REST wrapper for Gemini chat-safe text generation."""

    def __init__(self) -> None:
        self._api_keys = GEMINI_API_KEYS.copy()
        self._enabled = GEMINI_CHAT_ENABLED
        self._main_model = GEMINI_MODEL_MAIN
        self._fast_model = GEMINI_MODEL_FAST
        self._key_lock = threading.Lock()
        self._current_key_index = 0
        self._cache: Dict[str, Tuple[str, float]] = {}
        self._cache_lock = threading.RLock()
        self._cache_ttl_seconds = 180
        self._session = requests.Session()

        if self.is_configured():
            logger.info("Gemini chatbot service initialized")
        else:
            logger.info("Gemini chatbot service not configured; chatbot routes will stay on Groq")

    def is_configured(self) -> bool:
        return bool(self._enabled and self._api_keys and self._main_model and self._fast_model)

    def get_response(
        self,
        question: str,
        chat_history: Optional[List[Tuple[str, str]]] = None,
        soul_context: str = "",
        model_task: str = "main",
    ) -> str:
        if not self.is_configured():
            return ""

        if chat_history is None:
            chat_history = []

        model = self._select_model(model_task)
        cache_key = self._cache_key(model, question, chat_history, soul_context)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        payload = self._build_payload(question, chat_history, soul_context, model_task)
        result = self._request_text(model, "generateContent", payload)
        if result:
            self._cache_put(cache_key, result)
        return result

    def get_response_stream(
        self,
        question: str,
        chat_history: Optional[List[Tuple[str, str]]] = None,
        soul_context: str = "",
        model_task: str = "main",
        skip_retrieval: bool = False,
    ) -> Iterator[str]:
        del skip_retrieval  # kept for interface compatibility with GroqService
        if not self.is_configured():
            return

        if chat_history is None:
            chat_history = []

        model = self._select_model(model_task)
        payload = self._build_payload(question, chat_history, soul_context, model_task)
        yield from self._request_stream(model, payload)

    def background_completion(
        self,
        system: str,
        user: str,
        model_task: str = "fast",
        temperature: float = 0.7,
        timeout: float = 30.0,
    ) -> str:
        if not self.is_configured():
            return ""

        model = self._select_model(model_task)
        payload = {
            "system_instruction": {
                "parts": [{"text": system or "You are a helpful assistant."}],
            },
            "contents": [
                {"role": "user", "parts": [{"text": user}]},
            ],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": 512 if model_task == "fast" else 900,
            },
        }
        return self._request_text(model, "generateContent", payload, timeout=(10, max(10, int(timeout))))

    def _build_payload(
        self,
        question: str,
        chat_history: List[Tuple[str, str]],
        soul_context: str,
        model_task: str,
    ) -> Dict:
        contents: List[Dict] = []
        for user_msg, ai_msg in chat_history[-8:]:
            if user_msg:
                contents.append({"role": "user", "parts": [{"text": user_msg}]})
            if ai_msg:
                contents.append({"role": "model", "parts": [{"text": ai_msg}]})
        contents.append({"role": "user", "parts": [{"text": question}]})

        system_text = "You are a helpful assistant."
        if soul_context:
            system_text += f"\n\n[Soul Context]\n{soul_context}"

        return {
            "system_instruction": {"parts": [{"text": system_text}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.5 if model_task == "fast" else 0.7,
                "maxOutputTokens": 400 if model_task == "fast" else 900,
            },
        }

    def _request_text(
        self,
        model: str,
        action: str,
        payload: Dict,
        timeout: Tuple[int, int] = _DEFAULT_TIMEOUT,
    ) -> str:
        last_error = None
        for key_index, api_key in self._iter_keys():
            try:
                response = self._session.post(
                    self._build_url(model, action),
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json=payload,
                    timeout=timeout,
                )
                if response.status_code >= 400:
                    last_error = RuntimeError(f"Gemini HTTP {response.status_code}: {response.text[:300]}")
                    logger.warning(
                        "Gemini request failed on key %s: %s",
                        self._mask_key(api_key),
                        last_error,
                    )
                    continue
                data = response.json()
                text = self._extract_text(data)
                self._record_usage(model, data, key_index)
                if text:
                    return text
                last_error = RuntimeError("Gemini response contained no text")
            except Exception as exc:
                last_error = exc
                logger.warning("Gemini request failed on key %s: %s", self._mask_key(api_key), exc)
        if last_error:
            logger.error("Gemini text generation failed: %s", last_error)
        return ""

    def _request_stream(self, model: str, payload: Dict) -> Iterator[str]:
        last_error = None
        for key_index, api_key in self._iter_keys():
            yielded_any = False
            usage_recorded = False
            try:
                response = self._session.post(
                    self._build_url(model, "streamGenerateContent", alt="sse"),
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json=payload,
                    timeout=_DEFAULT_TIMEOUT,
                    stream=True,
                )
                if response.status_code >= 400:
                    last_error = RuntimeError(f"Gemini stream HTTP {response.status_code}: {response.text[:300]}")
                    logger.warning(
                        "Gemini stream failed on key %s: %s",
                        self._mask_key(api_key),
                        last_error,
                    )
                    continue

                for raw_line in response.iter_lines(decode_unicode=True):
                    line = (raw_line or "").strip()
                    if not line.startswith("data:"):
                        continue
                    payload_text = line[5:].strip()
                    if not payload_text or payload_text == "[DONE]":
                        continue
                    try:
                        data = json.loads(payload_text)
                    except Exception:
                        continue
                    chunk = self._extract_text(data)
                    if not usage_recorded:
                        self._record_usage(model, data, key_index)
                        usage_recorded = True
                    if chunk:
                        yielded_any = True
                        yield chunk
                if yielded_any:
                    return
            except Exception as exc:
                last_error = exc
                logger.warning("Gemini stream failed on key %s: %s", self._mask_key(api_key), exc)
        if last_error:
            logger.error("Gemini streaming failed: %s", last_error)

    def _select_model(self, model_task: str) -> str:
        return self._fast_model if model_task == "fast" else self._main_model

    def _build_url(self, model: str, action: str, alt: Optional[str] = None) -> str:
        url = f"{_GEMINI_BASE_URL}/{model}:{action}"
        if alt:
            return f"{url}?alt={alt}"
        return url

    def _iter_keys(self) -> List[Tuple[int, str]]:
        with self._key_lock:
            ordered = []
            if not self._api_keys:
                return ordered
            start = self._current_key_index % len(self._api_keys)
            for offset in range(len(self._api_keys)):
                index = (start + offset) % len(self._api_keys)
                ordered.append((index, self._api_keys[index]))
            self._current_key_index = (start + 1) % len(self._api_keys)
            return ordered

    def _cache_key(
        self,
        model: str,
        question: str,
        chat_history: List[Tuple[str, str]],
        soul_context: str,
    ) -> str:
        return json.dumps(
            {
                "model": model,
                "question": question,
                "history": chat_history,
                "soul": soul_context,
            },
            sort_keys=True,
        )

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

    def _extract_text(self, data: Dict) -> str:
        parts = []
        for candidate in data.get("candidates", []) or []:
            content = candidate.get("content") or {}
            for part in content.get("parts", []) or []:
                text = (part or {}).get("text")
                if text:
                    parts.append(text)
        return "".join(parts).strip()

    def _record_usage(self, model: str, data: Dict, key_index: int) -> None:
        usage = data.get("usageMetadata") or {}
        prompt_tokens = int(usage.get("promptTokenCount") or 0)
        completion_tokens = int(usage.get("candidatesTokenCount") or 0)
        if prompt_tokens or completion_tokens:
            UsageTracker.get().record(f"gemini/{model}", prompt_tokens, completion_tokens, key_index)

    def _mask_key(self, key: str) -> str:
        if not key:
            return "<empty>"
        if len(key) <= 8:
            return "***"
        return f"{key[:4]}***{key[-4:]}"

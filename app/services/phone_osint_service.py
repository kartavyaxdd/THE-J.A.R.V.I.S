"""
Phone OSINT service for inbound voice calls.

Collects lightweight caller identity/context from:
- Twilio Lookup API (caller name, line type, country)
- Tavily web search on the phone number (when configured)

Results are cached on disk because repeated call lookups should not burn
latency or budget on every turn.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import quote_plus

import requests

from config import (
    TAVILY_API_KEY,
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    TWILIO_LOOKUP_ENABLED,
)

logger = logging.getLogger("J.A.R.V.I.S")


class PhoneOSINTService:
    def __init__(
        self,
        cache_path: Path,
        *,
        twilio_account_sid: str = TWILIO_ACCOUNT_SID,
        twilio_auth_token: str = TWILIO_AUTH_TOKEN,
        lookup_enabled: bool = TWILIO_LOOKUP_ENABLED,
        tavily_api_key: str = TAVILY_API_KEY,
    ) -> None:
        self._cache_path = cache_path
        self._lock = threading.RLock()
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._twilio_account_sid = (twilio_account_sid or "").strip()
        self._twilio_auth_token = (twilio_auth_token or "").strip()
        self._lookup_enabled = bool(lookup_enabled and self._twilio_account_sid and self._twilio_auth_token)
        self._tavily_api_key = (tavily_api_key or "").strip()
        self._load()

    @staticmethod
    def normalize_number(phone_number: str) -> str:
        raw = (phone_number or "").strip()
        if not raw:
            return ""
        if raw.startswith("+"):
            prefix = "+"
            digits = "".join(ch for ch in raw if ch.isdigit())
            return prefix + digits
        return "".join(ch for ch in raw if ch.isdigit() or ch == "+")

    async def lookup_number(self, phone_number: str) -> Dict[str, Any]:
        normalized = self.normalize_number(phone_number)
        if not normalized:
            return self._empty_profile(phone_number)

        cached = self._get_cached(normalized)
        if cached:
            return cached

        async def _run_twilio() -> Dict[str, Any]:
            return await asyncio.to_thread(self._lookup_twilio_sync, normalized)

        async def _run_tavily() -> Dict[str, Any]:
            return await asyncio.to_thread(self._lookup_tavily_sync, normalized)

        twilio_task = asyncio.create_task(_run_twilio())
        tavily_task = asyncio.create_task(_run_tavily())

        twilio_result: Dict[str, Any] = {}
        tavily_result: Dict[str, Any] = {}

        try:
            twilio_result, tavily_result = await asyncio.gather(twilio_task, tavily_task)
        except Exception as exc:
            logger.warning("Phone OSINT lookup failed for %s: %s", normalized, exc)

        merged = self._merge_profiles(normalized, twilio_result, tavily_result)
        self._store_cached(normalized, merged)
        return merged

    def _empty_profile(self, phone_number: str) -> Dict[str, Any]:
        return {
            "phone_number": self.normalize_number(phone_number),
            "caller_name": "",
            "line_type": "",
            "country_code": "",
            "carrier_name": "",
            "web_summary": "",
            "source_summary": [],
            "looked_up_at": time.time(),
        }

    def _lookup_twilio_sync(self, normalized_number: str) -> Dict[str, Any]:
        if not self._lookup_enabled:
            return {}

        url = (
            "https://lookups.twilio.com/v2/PhoneNumbers/"
            f"{quote_plus(normalized_number)}"
            "?Fields=caller_name,line_type_intelligence"
        )
        try:
            response = requests.get(
                url,
                auth=(self._twilio_account_sid, self._twilio_auth_token),
                timeout=5,
            )
            response.raise_for_status()
            payload = response.json()
            caller_name = ((payload.get("caller_name") or {}).get("caller_name") or "").strip()
            line_type = ((payload.get("line_type_intelligence") or {}).get("type") or "").strip()
            carrier_name = ((payload.get("line_type_intelligence") or {}).get("carrier_name") or "").strip()
            country_code = (payload.get("country_code") or "").strip()
            return {
                "caller_name": caller_name,
                "line_type": line_type,
                "carrier_name": carrier_name,
                "country_code": country_code,
                "source_summary": ["twilio_lookup"],
            }
        except Exception as exc:
            logger.info("Twilio Lookup unavailable for %s: %s", normalized_number, exc)
            return {}

    def _lookup_tavily_sync(self, normalized_number: str) -> Dict[str, Any]:
        if not self._tavily_api_key:
            return {}
        try:
            from tavily import TavilyClient

            client = TavilyClient(api_key=self._tavily_api_key)
            response = client.search(
                query=f'"{normalized_number}" phone number identity',
                search_depth="basic",
                max_results=3,
                include_answer=True,
                include_raw_content=False,
            )
            answer = (response.get("answer") or "").strip()
            result_summaries = []
            for item in response.get("results", [])[:3]:
                title = (item.get("title") or "").strip()
                content = (item.get("content") or "").strip()
                url = (item.get("url") or "").strip()
                parts = [part for part in (title, content, url) if part]
                if parts:
                    result_summaries.append(" | ".join(parts))
            return {
                "web_summary": answer or " ".join(result_summaries[:2]).strip(),
                "source_summary": ["tavily_search"] if answer or result_summaries else [],
            }
        except Exception as exc:
            logger.info("Tavily phone OSINT unavailable for %s: %s", normalized_number, exc)
            return {}

    def _merge_profiles(
        self,
        normalized_number: str,
        twilio_result: Dict[str, Any],
        tavily_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        sources = []
        for source_list in (twilio_result.get("source_summary") or [], tavily_result.get("source_summary") or []):
            for source in source_list:
                if source not in sources:
                    sources.append(source)

        return {
            "phone_number": normalized_number,
            "caller_name": (twilio_result.get("caller_name") or "").strip(),
            "line_type": (twilio_result.get("line_type") or "").strip(),
            "country_code": (twilio_result.get("country_code") or "").strip(),
            "carrier_name": (twilio_result.get("carrier_name") or "").strip(),
            "web_summary": (tavily_result.get("web_summary") or "").strip(),
            "source_summary": sources,
            "looked_up_at": time.time(),
        }

    def _get_cached(self, normalized_number: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            cached = self._cache.get(normalized_number)
            if not cached:
                return None
            return dict(cached)

    def _store_cached(self, normalized_number: str, profile: Dict[str, Any]) -> None:
        with self._lock:
            self._cache[normalized_number] = dict(profile)
            self._save()

    def _load(self) -> None:
        if not self._cache_path.exists():
            return
        try:
            self._cache = json.loads(self._cache_path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Phone OSINT cache load failed: %s", exc)
            self._cache = {}

    def _save(self) -> None:
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            self._cache_path.write_text(json.dumps(self._cache, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            logger.warning("Phone OSINT cache save failed: %s", exc)

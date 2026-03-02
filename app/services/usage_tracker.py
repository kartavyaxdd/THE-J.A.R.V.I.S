"""
Usage Tracker + Cost Controls
==============================
Singleton that counts tokens, calculates API cost, and enforces spending limits.
Persists lifetime totals to disk so counts survive server restarts.
Session totals reset each time the server starts.

Cost Controls:
  - Daily and monthly spending caps (configurable via env or settings)
  - Auto-downgrade to fast model when approaching limits
  - Block requests when hard limit is reached
"""

import json
import logging
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger("J.A.R.V.I.S")

# ---------------------------------------------------------------------------
# Groq pricing table  (USD per 1 million tokens, Jan 2026)
# input_price, output_price
# ---------------------------------------------------------------------------
_PRICING: Dict[str, tuple] = {
    "llama-3.3-70b-versatile":        (0.59, 0.79),
    "llama-3.1-70b-versatile":        (0.59, 0.79),
    "llama3-70b-8192":                 (0.59, 0.79),
    "llama-3.1-8b-instant":            (0.05, 0.08),
    "llama3-8b-8192":                  (0.05, 0.08),
    "llama-3.2-1b-preview":            (0.04, 0.04),
    "llama-3.2-3b-preview":            (0.06, 0.06),
    "llama-3.2-11b-vision-preview":    (0.18, 0.18),
    "llama-3.2-90b-vision-preview":    (0.90, 0.90),
    "mixtral-8x7b-32768":              (0.24, 0.24),
    "gemma2-9b-it":                    (0.20, 0.20),
    "gemma-7b-it":                     (0.07, 0.07),
}
_DEFAULT_PRICING = (0.59, 0.79)  # fallback for unknown models


def _calc_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Return USD cost for this call."""
    # Normalize model name: strip provider prefix if present (e.g. "groq/llama-...")
    key = model.split("/")[-1].lower() if model else ""
    inp, out = _PRICING.get(key, _DEFAULT_PRICING)
    return (prompt_tokens * inp + completion_tokens * out) / 1_000_000


class UsageTracker:
    """Thread-safe singleton for tracking token usage and cost across all LLM calls."""

    _instance: Optional["UsageTracker"] = None
    _class_lock = threading.Lock()

    @classmethod
    def get(cls) -> "UsageTracker":
        if cls._instance is None:
            with cls._class_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def __init__(self):
        self._lock = threading.Lock()
        self._save_lock = threading.Lock()
        self._persist_path: Optional[Path] = None

        # Lifetime totals (loaded from disk on startup)
        self.lifetime_prompt_tokens: int = 0
        self.lifetime_completion_tokens: int = 0
        self.lifetime_requests: int = 0
        self.lifetime_cost_usd: float = 0.0

        # Session totals (always start at 0)
        self.session_prompt_tokens: int = 0
        self.session_completion_tokens: int = 0
        self.session_requests: int = 0
        self.session_cost_usd: float = 0.0

        # Per-model breakdown (lifetime)
        self.models: Dict[str, dict] = {}
        
        # Per-API-key breakdown (daily & lifetime)
        self._key_usage: Dict[int, dict] = {}  # key_index -> {prompt, completion, requests, cost}

        # Daily tracking (persisted to disk)
        self._today: str = datetime.now().strftime("%Y-%m-%d")
        self._daily_prompt_tokens: int = 0
        self._daily_completion_tokens: int = 0
        self._daily_requests: int = 0
        self._daily_cost: float = 0.0
        self._monthly_cost: float = 0.0
        self._month: str = datetime.now().strftime("%Y-%m")

        # Cost limits (0 = unlimited)
        self.daily_limit: float = float(os.getenv("DAILY_COST_LIMIT", "0"))
        self.monthly_limit: float = float(os.getenv("MONTHLY_COST_LIMIT", "0"))
        # Auto-downgrade threshold (% of limit at which to switch to fast model)
        self.downgrade_threshold: float = 0.80

    def set_persist_path(self, path: Path) -> None:
        """Call once at startup to enable disk persistence."""
        self._persist_path = path
        self._load()

    def record(self, model: str, prompt_tokens: int, completion_tokens: int, key_index: Optional[int] = None) -> None:
        """Record a completed LLM call. key_index is the API key rotation index (0-based)."""
        if not (prompt_tokens or completion_tokens):
            return
        cost = _calc_cost(model, prompt_tokens, completion_tokens)
        model_key = (model.split("/")[-1] if model else "unknown").lower() or "unknown"

        with self._lock:
            # Roll over daily/monthly counters if needed
            today = datetime.now().strftime("%Y-%m-%d")
            month = datetime.now().strftime("%Y-%m")
            if today != self._today:
                self._daily_prompt_tokens = 0
                self._daily_completion_tokens = 0
                self._daily_requests = 0
                self._daily_cost = 0.0
                self._today = today
                # Reset daily per-key tracking on new day
                for k in list(self._key_usage.keys()):
                    try:
                        self._key_usage[k]["daily_prompt_tokens"] = 0
                        self._key_usage[k]["daily_completion_tokens"] = 0
                        self._key_usage[k]["daily_requests"] = 0
                        self._key_usage[k]["daily_cost"] = 0.0
                    except KeyError:
                        # Key was removed by another thread
                        continue
            if month != self._month:
                self._monthly_cost = 0.0
                self._month = month

            # lifetime
            self.lifetime_prompt_tokens += prompt_tokens
            self.lifetime_completion_tokens += completion_tokens
            self.lifetime_requests += 1
            self.lifetime_cost_usd += cost
            # session
            self.session_prompt_tokens += prompt_tokens
            self.session_completion_tokens += completion_tokens
            self.session_requests += 1
            self.session_cost_usd += cost
            # daily/monthly
            self._daily_prompt_tokens += prompt_tokens
            self._daily_completion_tokens += completion_tokens
            self._daily_requests += 1
            self._daily_cost += cost
            self._monthly_cost += cost
            # per-model
            if model_key not in self.models:
                self.models[model_key] = {
                    "prompt_tokens": 0, "completion_tokens": 0,
                    "requests": 0, "cost_usd": 0.0,
                }
            self.models[model_key]["prompt_tokens"]    += prompt_tokens
            self.models[model_key]["completion_tokens"] += completion_tokens
            self.models[model_key]["requests"]          += 1
            self.models[model_key]["cost_usd"]          += cost
            # per-API-key
            if key_index is not None:
                if key_index not in self._key_usage:
                    self._key_usage[key_index] = {
                        "prompt_tokens": 0, "completion_tokens": 0,
                        "requests": 0, "cost_usd": 0.0,
                        "daily_prompt_tokens": 0, "daily_completion_tokens": 0,
                        "daily_requests": 0, "daily_cost": 0.0,
                    }
                try:
                    self._key_usage[key_index]["prompt_tokens"] += prompt_tokens
                    self._key_usage[key_index]["completion_tokens"] += completion_tokens
                    self._key_usage[key_index]["requests"] += 1
                    self._key_usage[key_index]["cost_usd"] += cost
                    self._key_usage[key_index]["daily_prompt_tokens"] += prompt_tokens
                    self._key_usage[key_index]["daily_completion_tokens"] += completion_tokens
                    self._key_usage[key_index]["daily_requests"] += 1
                    self._key_usage[key_index]["daily_cost"] += cost
                except KeyError:
                    # Key was removed by another thread, create it again
                    self._key_usage[key_index] = {
                        "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                        "requests": 1, "cost_usd": cost,
                        "daily_prompt_tokens": prompt_tokens, "daily_completion_tokens": completion_tokens,
                        "daily_requests": 1, "daily_cost": cost,
                    }

        # Persist every 5 requests to avoid excessive I/O
        # Use local copy from within lock context to avoid race reads.
        should_persist = False
        with self._lock:
            if self.lifetime_requests % 5 == 0:
                should_persist = True
        if should_persist:
            self._save()

    # ── Cost Controls ──────────────────────────────────────────────────

    def is_over_limit(self) -> bool:
        """Return True if daily or monthly hard limit has been hit."""
        with self._lock:
            if self.daily_limit > 0 and self._daily_cost >= self.daily_limit:
                return True
            if self.monthly_limit > 0 and self._monthly_cost >= self.monthly_limit:
                return True
        return False

    def should_downgrade(self) -> bool:
        """Return True if we're approaching limits and should use the fast (cheap) model."""
        with self._lock:
            if self.daily_limit > 0 and self._daily_cost >= self.daily_limit * self.downgrade_threshold:
                return True
            if self.monthly_limit > 0 and self._monthly_cost >= self.monthly_limit * self.downgrade_threshold:
                return True
        return False

    def _cost_status_unlocked(self) -> Dict:
        """Build cost status dict. Caller MUST already hold self._lock."""
        over = (self.daily_limit > 0 and self._daily_cost >= self.daily_limit) or \
               (self.monthly_limit > 0 and self._monthly_cost >= self.monthly_limit)
        downgraded = (self.daily_limit > 0 and self._daily_cost >= self.daily_limit * self.downgrade_threshold) or \
                     (self.monthly_limit > 0 and self._monthly_cost >= self.monthly_limit * self.downgrade_threshold)
        return {
            "today_usage": round(self._daily_cost, 2),
            "month_usage": round(self._monthly_cost, 2),
            "daily_cost": round(self._daily_cost, 6),
            "daily_limit": self.daily_limit,
            "daily_pct": round(self._daily_cost / self.daily_limit * 100, 1) if self.daily_limit > 0 else 0,
            "monthly_cost": round(self._monthly_cost, 6),
            "monthly_limit": self.monthly_limit,
            "monthly_pct": round(self._monthly_cost / self.monthly_limit * 100, 1) if self.monthly_limit > 0 else 0,
            "over_limit": over,
            "downgraded": downgraded,
            "today": self._today,
            "month": self._month,
        }

    def get_cost_status(self) -> Dict:
        """Return current cost control status."""
        with self._lock:
            return self._cost_status_unlocked()

    def set_limits(self, daily: Optional[float] = None, monthly: Optional[float] = None):
        """Update spending limits at runtime."""
        with self._lock:
            if daily is not None:
                self.daily_limit = max(0, daily)
            if monthly is not None:
                self.monthly_limit = max(0, monthly)

    def get_stats(self) -> dict:
        with self._lock:
            lt_total = self.lifetime_prompt_tokens + self.lifetime_completion_tokens
            s_total  = self.session_prompt_tokens  + self.session_completion_tokens
            d_total  = self._daily_prompt_tokens + self._daily_completion_tokens
            return {
                "session": {
                    "tokens":           s_total,
                    "prompt_tokens":     self.session_prompt_tokens,
                    "completion_tokens": self.session_completion_tokens,
                    "total_tokens":      s_total,
                    "requests":          self.session_requests,
                    "cost":             round(self.session_cost_usd, 2),
                    "cost_usd":          round(self.session_cost_usd, 6),
                },
                "daily": {
                    "date":              self._today,
                    "tokens":            d_total,
                    "prompt_tokens":     self._daily_prompt_tokens,
                    "completion_tokens": self._daily_completion_tokens,
                    "total_tokens":      d_total,
                    "requests":          self._daily_requests,
                    "cost":             round(self._daily_cost, 2),
                    "cost_usd":          round(self._daily_cost, 6),
                },
                "all_time": {
                    "tokens":           lt_total,
                    "prompt_tokens":     self.lifetime_prompt_tokens,
                    "completion_tokens": self.lifetime_completion_tokens,
                    "total_tokens":      lt_total,
                    "requests":          self.lifetime_requests,
                    "cost":             round(self.lifetime_cost_usd, 2),
                    "cost_usd":          round(self.lifetime_cost_usd, 6),
                },
                "lifetime": {
                    "prompt_tokens":     self.lifetime_prompt_tokens,
                    "completion_tokens": self.lifetime_completion_tokens,
                    "total_tokens":      lt_total,
                    "requests":          self.lifetime_requests,
                    "cost_usd":          round(self.lifetime_cost_usd, 6),
                },
                "models": {
                    k: {**v, "cost_usd": round(v["cost_usd"], 6)}
                    for k, v in self.models.items()
                },
                "api_keys": {
                    f"key_{k}": {
                        "tokens": v.get("prompt_tokens", 0) + v.get("completion_tokens", 0),
                        "prompt_tokens": v.get("prompt_tokens", 0),
                        "completion_tokens": v.get("completion_tokens", 0),
                        "requests": v.get("requests", 0),
                        "cost": round(v.get("cost_usd", 0), 2),
                        "daily_tokens": v.get("daily_prompt_tokens", 0) + v.get("daily_completion_tokens", 0),
                        "daily_cost": round(v.get("daily_cost", 0), 2),
                    }
                    for k, v in self._key_usage.items()
                },
                "cost_controls": self._cost_status_unlocked(),
            }

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _save(self) -> None:
        if not self._persist_path:
            return
        # Avoid overlapping writes under concurrent load.
        if not self._save_lock.acquire(blocking=False):
            return
        try:
            with self._lock:
                data = {
                    "lifetime_prompt_tokens":     self.lifetime_prompt_tokens,
                    "lifetime_completion_tokens": self.lifetime_completion_tokens,
                    "lifetime_requests":          self.lifetime_requests,
                    "lifetime_cost_usd":          self.lifetime_cost_usd,
                    "models":                     self.models,
                    "daily": {
                        "date":                  self._today,
                        "prompt_tokens":         self._daily_prompt_tokens,
                        "completion_tokens":     self._daily_completion_tokens,
                        "requests":              self._daily_requests,
                        "cost_usd":              round(self._daily_cost, 6),
                    },
                    "api_keys": self._key_usage,
                }
            self._persist_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._persist_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as exc:
            logger.debug("UsageTracker save failed: %s", exc)
        finally:
            self._save_lock.release()

    def _load(self) -> None:
        if not self._persist_path or not self._persist_path.exists():
            return
        try:
            with open(self._persist_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.lifetime_prompt_tokens     = int(data.get("lifetime_prompt_tokens", 0))
            self.lifetime_completion_tokens = int(data.get("lifetime_completion_tokens", 0))
            self.lifetime_requests          = int(data.get("lifetime_requests", 0))
            self.lifetime_cost_usd          = float(data.get("lifetime_cost_usd", 0.0))
            self.models                     = data.get("models", {})
            
            # Load daily stats - reset if it's a new day
            daily = data.get("daily", {})
            saved_date = daily.get("date", "")
            today = datetime.now().strftime("%Y-%m-%d")
            
            if saved_date == today:
                self._today = today
                self._daily_prompt_tokens = int(daily.get("prompt_tokens", 0))
                self._daily_completion_tokens = int(daily.get("completion_tokens", 0))
                self._daily_requests = int(daily.get("requests", 0))
                self._daily_cost = float(daily.get("cost_usd", 0.0))
            else:
                # New day - reset daily counters (keep lifetime)
                self._today = today
                self._daily_prompt_tokens = 0
                self._daily_completion_tokens = 0
                self._daily_requests = 0
                self._daily_cost = 0.0
            
            # Load per-API-key stats - reset daily if it's a new day
            self._key_usage = data.get("api_keys", {})
            if saved_date != today:
                for k in self._key_usage:
                    self._key_usage[k]["daily_prompt_tokens"] = 0
                    self._key_usage[k]["daily_completion_tokens"] = 0
                    self._key_usage[k]["daily_requests"] = 0
                    self._key_usage[k]["daily_cost"] = 0.0
            
            logger.info(
                "UsageTracker loaded: %d lifetime tokens (daily: %d), $%.6f lifetime cost",
                self.lifetime_prompt_tokens + self.lifetime_completion_tokens,
                self._daily_prompt_tokens + self._daily_completion_tokens,
                self.lifetime_cost_usd,
            )
        except Exception as exc:
            logger.warning("UsageTracker load failed (starting fresh): %s", exc)


# ---------------------------------------------------------------------------
# Module-level helper used by GroqService
# ---------------------------------------------------------------------------
def _extract_usage(obj) -> tuple[int, int]:
    """
    Extract (prompt_tokens, completion_tokens) from a LangChain AIMessage
    or AIMessageChunk.  Tries multiple attribute / key paths that different
    LangChain + Groq versions use.
    """
    # 1. usage_metadata  (streaming chunks, langchain >= 0.2)
    um = getattr(obj, "usage_metadata", None)
    if isinstance(um, dict) and (um.get("input_tokens") or um.get("output_tokens")):
        return um.get("input_tokens", 0), um.get("output_tokens", 0)

    # 2. response_metadata.token_usage  (non-streaming invoke)
    rm = getattr(obj, "response_metadata", None)
    if isinstance(rm, dict):
        tu = rm.get("token_usage") or rm.get("usage") or {}
        if isinstance(tu, dict):
            p = tu.get("prompt_tokens") or tu.get("input_tokens") or 0
            c = tu.get("completion_tokens") or tu.get("output_tokens") or 0
            if p or c:
                return int(p), int(c)

    return 0, 0

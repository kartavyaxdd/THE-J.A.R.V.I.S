"""
Settings Service
================
Persists user-configurable settings to database/settings.json.
Singleton – all services read from the one shared instance.
"""

import json
import logging
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger("J.A.R.V.I.S")

DEFAULT_SETTINGS: dict = {
    # ── Voice / TTS ───────────────────────────────────────────────
    "voice_enabled":       True,
    "auto_listen":         False,
    "wake_word":           "jarvis",
    "voice_silence_ms":    1000,
    "voice_continuous_mode": True,
    "tts_voice":           "en-US-AndrewMultilingualNeural",
    "tts_sentences_cap":   3,
    "tts_enabled_default": False,
    "telegram_voice_replies": False,

    # ── AI Models ─────────────────────────────────────────────────
    "primary_model":  "llama-3.3-70b-versatile",
    "fast_model":     "llama-3.1-8b-instant",
    "response_style": "balanced",   # concise | balanced | detailed

    # ── Chat ──────────────────────────────────────────────────────
    "max_history_turns": 8,
    "welcome_chips":     True,

    # ── Appearance ────────────────────────────────────────────────
    "accent_color": "#7c6aef",
    "font_size":    "medium",       # small | medium | large

    # ── Notifications ─────────────────────────────────────────────
    "notification_sound": True,
}

# Allowed values for enum-type settings
SETTING_ENUMS: dict = {
    "response_style": ["concise", "balanced", "detailed"],
    "font_size":      ["small", "medium", "large"],
    "primary_model":  [
        "llama-3.3-70b-versatile",
        "llama-3.1-70b-versatile",
        "llama-3.1-8b-instant",
        "mixtral-8x7b-32768",
        "gemma2-9b-it",
    ],
    "fast_model": [
        "llama-3.1-8b-instant",
        "llama-3.3-70b-versatile",
        "gemma2-9b-it",
        "mixtral-8x7b-32768",
    ],
    "tts_voice": [
        "en-US-AndrewMultilingualNeural",
        "en-US-BrianMultilingualNeural",
        "en-US-AriaNeural",
        "en-US-GuyNeural",
        "en-US-RogerNeural",
        "en-US-EricNeural",
        "en-US-ChristopherNeural",
        "en-GB-RyanNeural",
        "en-GB-SoniaNeural",
        "en-AU-WilliamNeural",
        "en-IN-NeerjaNeural",
        "en-CA-LiamNeural",
    ],
}


class SettingsService:
    """Thread-safe singleton settings store."""

    _instance: "SettingsService | None" = None
    _class_lock = threading.Lock()

    def __init__(self, persist_path: Path):
        self._path = persist_path
        self._data: dict = dict(DEFAULT_SETTINGS)
        self._lock = threading.Lock()
        self._load()

    # ── Singleton ─────────────────────────────────────────────────

    @classmethod
    def get(cls) -> "SettingsService":
        if cls._instance is None:
            raise RuntimeError("SettingsService not initialised – call SettingsService.init() first")
        return cls._instance

    @classmethod
    def init(cls, persist_path: Path) -> "SettingsService":
        with cls._class_lock:
            if cls._instance is None:
                cls._instance = cls(persist_path)
        return cls._instance

    # ── Public API ────────────────────────────────────────────────

    def get_all(self) -> dict:
        with self._lock:
            return dict(self._data)

    def get_value(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def update(self, patch: dict) -> dict:
        """Apply a partial update.  Unknown or invalid keys are silently dropped."""
        with self._lock:
            for k, v in patch.items():
                if k not in DEFAULT_SETTINGS:
                    continue
                # Type-check / coerce
                expected = type(DEFAULT_SETTINGS[k])
                if expected is bool:
                    v = bool(v)
                elif expected is int:
                    try:
                        v = int(v)
                    except (TypeError, ValueError):
                        continue
                elif expected is str:
                    v = str(v)
                # Enum validation
                if k in SETTING_ENUMS and v not in SETTING_ENUMS[k]:
                    continue
                self._data[k] = v
        self._save()
        logger.info("Settings updated: %s", list(patch.keys()))
        return self.get_all()

    def get_schema(self) -> dict:
        """Return defaults + allowed values for the frontend to render controls."""
        return {
            "defaults": DEFAULT_SETTINGS,
            "enums":    SETTING_ENUMS,
        }

    # ── Persistence ───────────────────────────────────────────────

    def _save(self):
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2)
        except Exception as exc:
            logger.warning("SettingsService save failed: %s", exc)

    def _load(self):
        if not self._path.exists():
            return
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            with self._lock:
                for k, v in saved.items():
                    if k in DEFAULT_SETTINGS:
                        self._data[k] = v
            logger.info("Settings loaded from %s", self._path)
        except Exception as exc:
            logger.warning("SettingsService load failed: %s", exc)


"""Android call session orchestration for the Capacitor client."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from fastapi import WebSocket, WebSocketDisconnect

from config import VOICE_WAKE_WORD
from app.services.browser_voice_call import BrowserVoiceCallSession, BrowserVoiceSettings
from app.services.settings_service import SettingsService

logger = logging.getLogger("J.A.R.V.I.S")
_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


@dataclass
class AndroidCallRecord:
    """In-memory metadata for one Android call session."""

    session_id: str
    direction: str
    device_id: str
    device_name: str
    state: str = "idle"
    status: str = "created"
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    updated_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    connected: bool = False
    accepted: bool = False
    caller_label: str = "Jarvis"
    question: str = ""
    last_error: str = ""
    websocket_attached: bool = False
    created_at_ts: float = field(default_factory=time.time, repr=False)
    updated_at_ts: float = field(default_factory=time.time, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable view of the call session."""
        return {
            "session_id": self.session_id,
            "direction": self.direction,
            "device_id": self.device_id,
            "device_name": self.device_name,
            "state": self.state,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "connected": self.connected,
            "accepted": self.accepted,
            "caller_label": self.caller_label,
            "question": self.question,
            "last_error": self.last_error,
            "websocket_attached": self.websocket_attached,
        }


class AndroidCallService:
    """Create, track, and transport Android app call sessions."""

    RINGING_TIMEOUT_SEC = 120.0
    FINISHED_RETENTION_SEC = 900.0

    def __init__(
        self,
        *,
        agent_service: Any,
        chat_service: Any,
        stt_service: Any,
        voice_service: Any,
        telegram_service: Optional[Any] = None,
    ) -> None:
        self._agent_service = agent_service
        self._chat_service = chat_service
        self._stt_service = stt_service
        self._voice_service = voice_service
        self._telegram_service = telegram_service
        self._sessions: Dict[str, AndroidCallRecord] = {}
        self._lock = threading.RLock()

    def create_outbound_session(
        self,
        *,
        device_id: str,
        device_name: str,
        question: str = "",
    ) -> Dict[str, Any]:
        """Create a user-initiated Android call session."""
        self._prune_sessions()
        record = self._build_record(
            direction="outbound",
            device_id=device_id,
            device_name=device_name,
            question=question,
        )
        record.status = "connecting"
        record.accepted = True
        self._store_record(record)
        return record.to_dict()

    def create_inbound_session(
        self,
        *,
        device_id: str,
        device_name: str,
        caller_label: str = "Jarvis",
        question: str = "",
    ) -> Dict[str, Any]:
        """Create an inbound Android call that the app can answer or reject."""
        self._prune_sessions()
        record = self._build_record(
            direction="inbound",
            device_id=device_id,
            device_name=device_name,
            question=question,
            caller_label=caller_label,
        )
        record.state = "ringing"
        record.status = "ringing"
        self._store_record(record)
        self._notify_incoming_call(record)
        return record.to_dict()

    def list_incoming_sessions(self, device_id: str) -> List[Dict[str, Any]]:
        """Return currently ringing inbound sessions for one Android device."""
        normalized_device = self._normalize_device_id(device_id)
        self._prune_sessions()
        with self._lock:
            return [
                record.to_dict()
                for record in self._sessions.values()
                if record.device_id == normalized_device and record.direction == "inbound" and record.status == "ringing"
            ]

    def accept_session(self, session_id: str) -> Dict[str, Any]:
        """Accept an inbound Android call session."""
        record = self._require_session(session_id)
        if record.direction != "inbound":
            raise ValueError("Only inbound Android calls can be accepted")
        if record.status == "expired":
            raise ValueError("Android call session has expired")
        if record.status not in {"ringing", "connecting"}:
            raise ValueError(f"Android call cannot be accepted from status '{record.status}'")
        with self._lock:
            record.accepted = True
            record.status = "connecting"
            record.state = "connecting"
            record.updated_at = self._now()
            record.updated_at_ts = time.time()
        return record.to_dict()

    def reject_session(self, session_id: str) -> Dict[str, Any]:
        """Reject an inbound Android call session."""
        return self._end_session(session_id, status="rejected", state="ended")

    def hangup_session(self, session_id: str) -> Dict[str, Any]:
        """Hang up an Android call session."""
        return self._end_session(session_id, status="ended", state="ended")

    def interrupt_session(self, session_id: str) -> Dict[str, Any]:
        """Mark a call session as interrupted from the client side."""
        record = self._require_session(session_id)
        if record.status in {"ended", "rejected", "expired"}:
            return record.to_dict()
        with self._lock:
            record.state = "interrupted"
            record.updated_at = self._now()
            record.updated_at_ts = time.time()
        return record.to_dict()

    def get_session(self, session_id: str) -> Dict[str, Any]:
        """Return the current metadata for a call session."""
        return self._require_session(session_id).to_dict()

    async def handle_websocket(self, websocket: WebSocket, session_id: str) -> None:
        """Serve the Android call websocket for one call session."""
        record = self._require_session(session_id)
        if record.status == "expired":
            raise FileNotFoundError(f"Android call session expired: {session_id}")
        await websocket.accept()

        settings = self._build_settings()

        async def _send_event(payload: Dict[str, Any]) -> None:
            self._apply_event(record, payload)
            await websocket.send_json(payload)

        session = BrowserVoiceCallSession(
            send_event=_send_event,
            agent_service=self._agent_service,
            chat_service=self._chat_service,
            stt_service=self._stt_service,
            voice_service=self._voice_service,
            settings=settings,
            session_id=session_id,
        )

        with self._lock:
            if record.websocket_attached and record.connected:
                await websocket.send_json({"type": "error", "message": "Android call session already attached"})
                await websocket.close(code=4409)
                return
            record.websocket_attached = True
            record.connected = True
            if record.accepted:
                record.status = "connecting"
                record.state = "connecting"
            record.updated_at = self._now()
            record.updated_at_ts = time.time()

        await websocket.send_json(
            {
                "type": "ready",
                "session": record.to_dict(),
                "settings": {
                    "wake_word": settings.wake_word,
                    "voice_silence_ms": settings.silence_ms,
                    "voice_continuous_mode": settings.continuous_mode,
                },
            }
        )

        if record.direction == "outbound" or record.accepted:
            await session.start()

        try:
            while True:
                try:
                    message = await asyncio.wait_for(websocket.receive(), timeout=30.0)
                except asyncio.TimeoutError:
                    await websocket.send_json({"type": "ping", "session_id": session_id})
                    continue

                if message.get("type") == "websocket.disconnect":
                    break

                if message.get("text"):
                    try:
                        data = self._decode_text_message(message["text"])
                    except ValueError as exc:
                        await websocket.send_json({"type": "error", "message": str(exc)})
                        continue
                    event_type = str(data.get("type") or "").strip().lower()
                    if event_type == "start":
                        await session.start()
                    elif event_type == "stop":
                        await session.stop()
                        self._apply_end_state(record, status="ended", state="ended")
                    elif event_type == "interrupt":
                        await session.interrupt()
                        self._apply_event(record, {"type": "state", "state": "interrupted"})
                    elif event_type == "accept":
                        try:
                            self.accept_session(session_id)
                        except ValueError as exc:
                            await websocket.send_json({"type": "error", "message": str(exc)})
                            continue
                        await session.start()
                    elif event_type == "reject":
                        self.reject_session(session_id)
                        await websocket.send_json({"type": "call_status", "status": "rejected"})
                        break
                    elif event_type == "hangup":
                        await session.stop()
                        self.hangup_session(session_id)
                        await websocket.send_json({"type": "call_status", "status": "ended"})
                        break
                    elif event_type == "audio_chunk":
                        audio_b64 = data.get("audio") or ""
                        if not audio_b64:
                            continue
                        try:
                            audio_bytes = base64.b64decode(audio_b64)
                        except Exception:
                            await websocket.send_json({"type": "error", "message": "Invalid audio chunk encoding"})
                            continue
                        await session.handle_audio_chunk(audio_bytes)
                    else:
                        await websocket.send_json({"type": "error", "message": f"Unknown client event: {event_type}"})
                    continue

                if message.get("bytes"):
                    await session.handle_audio_chunk(message["bytes"])
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.warning("Android call websocket error for %s: %s", session_id, exc)
            self._apply_error(record, str(exc))
            try:
                await websocket.send_json({"type": "error", "message": f"WebSocket down: {exc}"})
            except Exception:
                pass
        finally:
            await session.stop()
            with self._lock:
                record.connected = False
                record.websocket_attached = False
                if record.status not in {"rejected", "ended"}:
                    record.status = "ended"
                    record.state = "ended"
                record.updated_at = self._now()
                record.updated_at_ts = time.time()
            self._prune_sessions()

    def _build_record(
        self,
        *,
        direction: str,
        device_id: str,
        device_name: str,
        question: str = "",
        caller_label: str = "Jarvis",
    ) -> AndroidCallRecord:
        normalized_device = self._normalize_device_id(device_id)
        normalized_name = (device_name or "Jarvis Android").strip()[:128]
        normalized_question = (question or "").strip()[:500]
        normalized_caller = (caller_label or "Jarvis").strip()[:80]
        return AndroidCallRecord(
            session_id=f"acall_{uuid.uuid4().hex[:12]}",
            direction=direction,
            device_id=normalized_device,
            device_name=normalized_name or "Jarvis Android",
            caller_label=normalized_caller or "Jarvis",
            question=normalized_question,
        )

    def _store_record(self, record: AndroidCallRecord) -> None:
        with self._lock:
            if record.direction == "inbound":
                for existing in self._sessions.values():
                    if existing.device_id == record.device_id and existing.direction == "inbound" and existing.status == "ringing":
                        existing.status = "expired"
                        existing.state = "ended"
                        existing.updated_at = self._now()
                        existing.updated_at_ts = time.time()
            self._sessions[record.session_id] = record

    def _require_session(self, session_id: str) -> AndroidCallRecord:
        self._prune_sessions()
        with self._lock:
            record = self._sessions.get(session_id)
            if not record:
                raise FileNotFoundError(f"Android call session not found: {session_id}")
            return record

    def _end_session(self, session_id: str, *, status: str, state: str) -> Dict[str, Any]:
        record = self._require_session(session_id)
        self._apply_end_state(record, status=status, state=state)
        return record.to_dict()

    def _apply_end_state(self, record: AndroidCallRecord, *, status: str, state: str) -> None:
        with self._lock:
            record.status = status
            record.state = state
            record.connected = False
            record.updated_at = self._now()
            record.updated_at_ts = time.time()

    def _apply_error(self, record: AndroidCallRecord, message: str) -> None:
        with self._lock:
            record.status = "error"
            record.state = "error"
            record.last_error = message
            record.updated_at = self._now()
            record.updated_at_ts = time.time()

    def _apply_event(self, record: AndroidCallRecord, payload: Dict[str, Any]) -> None:
        event_type = str(payload.get("type") or "").lower()
        with self._lock:
            if event_type == "state":
                state = str(payload.get("state") or record.state)
                record.state = state
                if state in {"listening", "processing", "speaking", "interrupted"}:
                    record.status = "active"
                elif state == "idle":
                    record.status = "idle"
            elif event_type == "error":
                record.status = "error"
                record.state = "error"
                record.last_error = str(payload.get("message") or "Android call failed")
            elif event_type == "interrupted":
                record.state = "interrupted"
                record.status = "active"
            record.updated_at = self._now()
            record.updated_at_ts = time.time()

    def _build_settings(self) -> BrowserVoiceSettings:
        settings_service = SettingsService.get()
        return BrowserVoiceSettings(
            wake_word=(settings_service.get_value("wake_word", VOICE_WAKE_WORD) or VOICE_WAKE_WORD).strip().lower(),
            silence_ms=int(settings_service.get_value("voice_silence_ms", 700) or 700),
            continuous_mode=True,
        )

    def _notify_incoming_call(self, record: AndroidCallRecord) -> None:
        if not self._telegram_service:
            return
        message = (
            f"Android inbound call queued for {record.device_name}\n"
            f"Session: {record.session_id}\n"
            f"Prompt: {record.question or 'No prompt'}"
        )
        try:
            self._telegram_service.send_message(message, parse_mode=None)
        except Exception:
            logger.debug("Telegram inbound call notification failed", exc_info=True)

    @staticmethod
    def _decode_text_message(raw: str) -> Dict[str, Any]:
        try:
            data = json.loads(raw)
        except Exception as exc:
            raise ValueError("Malformed JSON message") from exc
        if not isinstance(data, dict):
            raise ValueError("Call websocket message must be an object")
        return data

    def _prune_sessions(self) -> None:
        now = time.time()
        stale_ids: List[str] = []
        with self._lock:
            for session_id, record in self._sessions.items():
                if record.status == "ringing" and (now - record.created_at_ts) > self.RINGING_TIMEOUT_SEC:
                    record.status = "expired"
                    record.state = "ended"
                    record.updated_at = self._now()
                    record.updated_at_ts = now
                if record.status in {"ended", "rejected", "expired", "error"} and (now - record.updated_at_ts) > self.FINISHED_RETENTION_SEC:
                    stale_ids.append(session_id)
            for session_id in stale_ids:
                self._sessions.pop(session_id, None)

    @staticmethod
    def _normalize_device_id(device_id: str) -> str:
        candidate = (device_id or "jarvis-android").strip()
        if not candidate:
            candidate = "jarvis-android"
        if not _DEVICE_ID_RE.match(candidate):
            raise ValueError("Invalid Android device id")
        return candidate

    @staticmethod
    def _now() -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

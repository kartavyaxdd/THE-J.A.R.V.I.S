"""Native Android real-call companion session service."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import WebSocket, WebSocketDisconnect

from config import BASE_DIR

logger = logging.getLogger("J.A.R.V.I.S")
_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_NO_SUMMARY_TEXT = "No detailed call summary was captured."


@dataclass
class AndroidCompanionRecord:
    session_id: str
    call_id: str
    device_id: str
    device_name: str
    provider: str = "cellular"
    direction: str = "unknown"
    native_state: str = "idle"
    status: str = "created"
    caller_number: str = ""
    caller_label: str = "Unknown caller"
    caller_context: str = ""
    capabilities: Dict[str, bool] = field(default_factory=dict)
    transcription_mode: str = "unavailable"
    live_transcript: str = ""
    transcript_entries: List[Dict[str, Any]] = field(default_factory=list)
    live_suggestions: List[str] = field(default_factory=list)
    suggestions_status: str = "idle"
    notes_draft: str = ""
    summary_text: str = ""
    action_items: List[str] = field(default_factory=list)
    summary_status: str = "idle"
    connected: bool = False
    websocket_attached: bool = False
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    updated_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    ended_at: str = ""
    created_at_ts: float = field(default_factory=time.time, repr=False)
    updated_at_ts: float = field(default_factory=time.time, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "call_id": self.call_id,
            "device_id": self.device_id,
            "device_name": self.device_name,
            "provider": self.provider,
            "direction": self.direction,
            "native_state": self.native_state,
            "status": self.status,
            "caller_number": self.caller_number,
            "caller_label": self.caller_label,
            "caller_context": self.caller_context,
            "capabilities": dict(self.capabilities),
            "transcription_mode": self.transcription_mode,
            "live_transcript": self.live_transcript,
            "transcript_entries": list(self.transcript_entries),
            "live_suggestions": list(self.live_suggestions),
            "suggestions_status": self.suggestions_status,
            "notes_draft": self.notes_draft,
            "summary_text": self.summary_text,
            "action_items": list(self.action_items),
            "summary_status": self.summary_status,
            "connected": self.connected,
            "websocket_attached": self.websocket_attached,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "ended_at": self.ended_at,
        }

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "AndroidCompanionRecord":
        return cls(
            session_id=str(payload.get("session_id") or f"comp_{uuid.uuid4().hex[:10]}"),
            call_id=str(payload.get("call_id") or ""),
            device_id=str(payload.get("device_id") or ""),
            device_name=str(payload.get("device_name") or "Jarvis Android"),
            provider=str(payload.get("provider") or "cellular"),
            direction=str(payload.get("direction") or "unknown"),
            native_state=str(payload.get("native_state") or "idle"),
            status=str(payload.get("status") or "created"),
            caller_number=str(payload.get("caller_number") or ""),
            caller_label=str(payload.get("caller_label") or "Unknown caller"),
            caller_context=str(payload.get("caller_context") or ""),
            capabilities=dict(payload.get("capabilities") or {}),
            transcription_mode=str(payload.get("transcription_mode") or "unavailable"),
            live_transcript=str(payload.get("live_transcript") or ""),
            transcript_entries=list(payload.get("transcript_entries") or []),
            live_suggestions=list(payload.get("live_suggestions") or []),
            suggestions_status=str(payload.get("suggestions_status") or "idle"),
            notes_draft=str(payload.get("notes_draft") or ""),
            summary_text=str(payload.get("summary_text") or ""),
            action_items=list(payload.get("action_items") or []),
            summary_status=str(payload.get("summary_status") or "idle"),
            connected=False,
            websocket_attached=False,
            created_at=str(payload.get("created_at") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            updated_at=str(payload.get("updated_at") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            ended_at=str(payload.get("ended_at") or ""),
            created_at_ts=float(payload.get("created_at_ts") or time.time()),
            updated_at_ts=float(payload.get("updated_at_ts") or time.time()),
        )


class AndroidCompanionService:
    FINISHED_RETENTION_SEC = 21600.0
    STALE_LIVE_RETENTION_SEC = 900.0
    SAVE_DEBOUNCE_SEC = 1.0
    SUGGESTIONS_TIMEOUT_SEC = 5.0
    SUMMARY_TIMEOUT_SEC = 9.0
    SUMMARY_FAST_LIMIT_CHARS = 1200

    def __init__(
        self,
        *,
        agent_service: Any,
        groq_service: Optional[Any] = None,
        goal_service: Optional[Any] = None,
        reminder_service: Optional[Any] = None,
        self_learning_service: Optional[Any] = None,
        social_memory_service: Optional[Any] = None,
    ) -> None:
        self._agent_service = agent_service
        self._groq_service = groq_service or getattr(agent_service, "groq_service", None)
        self._goal_service = goal_service
        self._reminder_service = reminder_service
        self._self_learning_service = self_learning_service
        self._social_memory_service = social_memory_service
        self._sessions: Dict[str, AndroidCompanionRecord] = {}
        self._lock = threading.RLock()
        self._sessions_path = BASE_DIR / "database" / "android_companion" / "sessions.json"
        self._socket_targets: Dict[str, WebSocket] = {}
        self._socket_locks: Dict[str, asyncio.Lock] = {}
        self._suggestion_tasks: Dict[str, asyncio.Task] = {}
        self._summary_tasks: Dict[str, asyncio.Task] = {}
        self._context_tasks: Dict[str, asyncio.Task] = {}
        self._dirty = False
        self._dirty_event = threading.Event()
        self._save_stop = threading.Event()
        self._save_thread = threading.Thread(target=self._save_worker_loop, daemon=True, name="android-companion-save")
        self._save_thread.start()
        self._load()

    def create_or_update_session(
        self,
        *,
        device_id: str,
        device_name: str,
        call_id: str,
        provider: str = "cellular",
        direction: str = "unknown",
        native_state: str = "ringing",
        caller_number: str = "",
        caller_label: str = "Unknown caller",
        capabilities: Optional[Dict[str, bool]] = None,
    ) -> Dict[str, Any]:
        normalized_device = self._normalize_device_id(device_id)
        self._prune_sessions()

        context_refresh_needed = False
        with self._lock:
            record = self._find_by_call_locked(normalized_device, call_id)
            if record is None:
                record = AndroidCompanionRecord(
                    session_id=f"comp_{uuid.uuid4().hex[:12]}",
                    call_id=call_id.strip(),
                    device_id=normalized_device,
                    device_name=(device_name or "Jarvis Android").strip() or "Jarvis Android",
                    provider=self._normalize_provider(provider),
                    direction=(direction or "unknown").strip() or "unknown",
                    native_state=(native_state or "ringing").strip() or "ringing",
                    status=self._status_from_native_state(native_state),
                    caller_number=(caller_number or "").strip(),
                    caller_label=(caller_label or "Unknown caller").strip() or "Unknown caller",
                )
                self._sessions[record.session_id] = record

            previous_provider = record.provider
            previous_caller_number = record.caller_number
            previous_caller_label = record.caller_label
            record.device_name = (device_name or record.device_name).strip() or record.device_name
            record.provider = self._normalize_provider(provider or record.provider)
            record.direction = (direction or record.direction).strip() or record.direction
            record.native_state = (native_state or record.native_state).strip() or record.native_state
            record.status = self._status_from_native_state(record.native_state)
            record.caller_number = (caller_number or record.caller_number).strip()
            record.caller_label = (caller_label or record.caller_label).strip() or record.caller_label
            if capabilities:
                record.capabilities = {key: bool(value) for key, value in capabilities.items()}
            record.transcription_mode = self._derive_transcription_mode(record.capabilities)

            if record.status in {"ringing", "active"} and not record.live_suggestions:
                record.live_suggestions = self._starter_suggestions(record)
                record.suggestions_status = "starter"

            if (
                not record.caller_context
                or record.provider != previous_provider
                or record.caller_number != previous_caller_number
                or record.caller_label != previous_caller_label
            ):
                if self._get_running_loop() is None:
                    record.caller_context = self._build_full_caller_context(record)
                else:
                    record.caller_context = self._build_minimal_caller_context(record)
                    context_refresh_needed = True

            record.updated_at = self._now()
            record.updated_at_ts = time.time()
            payload = record.to_dict()

        self._schedule_save()
        if context_refresh_needed:
            self._schedule_context_refresh(record.session_id)
        return payload

    def get_session(self, session_id: str) -> Dict[str, Any]:
        return self._require_session(session_id).to_dict()

    def get_active_session(self, device_id: str, call_id: str = "") -> Optional[Dict[str, Any]]:
        normalized_device = self._normalize_device_id(device_id)
        self._prune_sessions()
        with self._lock:
            if call_id:
                record = self._find_by_call_locked(normalized_device, call_id)
                return record.to_dict() if record else None
            candidates = [
                item
                for item in self._sessions.values()
                if item.device_id == normalized_device and item.status not in {"ended", "expired"}
            ]
            if not candidates:
                return None
            candidates.sort(key=lambda item: item.updated_at_ts, reverse=True)
            return candidates[0].to_dict()

    def update_notes(self, session_id: str, notes_draft: str) -> Dict[str, Any]:
        record = self._require_session(session_id)
        cleaned = (notes_draft or "").strip()
        with self._lock:
            if record.notes_draft == cleaned:
                return record.to_dict()
            record.notes_draft = cleaned
            record.updated_at = self._now()
            record.updated_at_ts = time.time()
            payload = record.to_dict()
        self._schedule_save()
        return payload

    def add_transcript_entry(
        self,
        session_id: str,
        *,
        text: str,
        speaker: str = "caller",
        final: bool = True,
        source: str = "manual",
    ) -> Dict[str, Any]:
        record = self._require_session(session_id)
        cleaned = (text or "").strip()
        if not cleaned:
            return record.to_dict()
        entry = {
            "text": cleaned,
            "speaker": (speaker or "caller").strip() or "caller",
            "final": bool(final),
            "source": (source or "manual").strip() or "manual",
            "timestamp": self._now(),
        }
        with self._lock:
            record.transcript_entries.append(entry)
            if final:
                joined = "\n".join(item["text"] for item in record.transcript_entries if item.get("final"))
                record.live_transcript = joined.strip()
            else:
                record.live_transcript = f"{record.live_transcript}\n{cleaned}".strip()
            record.updated_at = self._now()
            record.updated_at_ts = time.time()
            payload = record.to_dict()
        self._schedule_save()
        return payload

    async def refresh_suggestions(self, session_id: str) -> Dict[str, Any]:
        record = self._require_session(session_id)
        signature = self._suggestion_signature(record)
        task_key = f"{session_id}:{signature}"

        with self._lock:
            if record.status in {"ringing", "active"} and not record.live_suggestions:
                record.live_suggestions = self._starter_suggestions(record)
                record.suggestions_status = "starter"
            if record.status in {"ringing", "active"}:
                record.suggestions_status = "processing"
                record.updated_at = self._now()
                record.updated_at_ts = time.time()

        self._schedule_save()
        await self._emit_session_update(session_id)

        task = self._suggestion_tasks.get(task_key)
        if task is None:
            task = asyncio.create_task(self._run_suggestions_job(session_id, signature))
            self._suggestion_tasks[task_key] = task
        try:
            await task
        finally:
            if task.done():
                self._suggestion_tasks.pop(task_key, None)
        return self.get_session(session_id)

    async def end_session(
        self,
        session_id: str,
        *,
        final_notes: str = "",
        native_state: str = "ended",
    ) -> Dict[str, Any]:
        record = self._require_session(session_id)
        with self._lock:
            if final_notes.strip():
                record.notes_draft = final_notes.strip()
            record.native_state = native_state
            record.status = "ended"
            record.summary_status = "processing"
            record.ended_at = self._now()
            record.updated_at = self._now()
            record.updated_at_ts = time.time()
            payload = record.to_dict()
        self._schedule_save(force=True)
        self._schedule_summary(session_id)
        return payload

    async def handle_websocket(self, websocket: WebSocket, session_id: str) -> None:
        record = self._require_session(session_id)
        await websocket.accept()

        with self._lock:
            if record.websocket_attached and record.connected:
                await websocket.send_json({"type": "error", "message": "Companion session already attached"})
                await websocket.close(code=4409)
                return
            record.websocket_attached = True
            record.connected = True
            record.updated_at = self._now()
            record.updated_at_ts = time.time()
            self._socket_targets[session_id] = websocket
            self._socket_locks.setdefault(session_id, asyncio.Lock())
            payload = record.to_dict()

        self._schedule_save(force=True)
        await self._safe_send(session_id, {"type": "ready", "session": payload})

        try:
            while True:
                try:
                    message = await asyncio.wait_for(websocket.receive(), timeout=30.0)
                except asyncio.TimeoutError:
                    await self._safe_send(session_id, {"type": "ping", "session_id": session_id})
                    continue

                if message.get("type") == "websocket.disconnect":
                    break

                if message.get("bytes"):
                    await self._safe_send(
                        session_id,
                        {
                            "type": "error",
                            "message": "Binary audio streaming is not available for this device companion path yet.",
                        },
                    )
                    continue

                payload_raw = message.get("text") or ""
                if not payload_raw:
                    continue
                try:
                    payload = json.loads(payload_raw)
                except json.JSONDecodeError:
                    await self._safe_send(session_id, {"type": "error", "message": "Invalid companion socket payload"})
                    continue

                event_type = str(payload.get("type") or "").strip().lower()
                if event_type == "notes_update":
                    session = self.update_notes(session_id, str(payload.get("notes") or payload.get("text") or ""))
                    await self._safe_send(session_id, {"type": "session_update", "session": session})
                elif event_type == "transcript_update":
                    session = self.add_transcript_entry(
                        session_id,
                        text=str(payload.get("text") or ""),
                        speaker=str(payload.get("speaker") or "caller"),
                        final=bool(payload.get("final", True)),
                        source=str(payload.get("source") or "manual"),
                    )
                    await self._safe_send(session_id, {"type": "session_update", "session": session})
                elif event_type == "request_suggestions":
                    await self.refresh_suggestions(session_id)
                elif event_type == "call_state":
                    session = self.create_or_update_session(
                        device_id=str(payload.get("device_id") or record.device_id),
                        device_name=str(payload.get("device_name") or record.device_name),
                        call_id=str(payload.get("call_id") or record.call_id),
                        provider=str(payload.get("provider") or record.provider),
                        direction=str(payload.get("direction") or record.direction),
                        native_state=str(payload.get("state") or record.native_state),
                        caller_number=str(payload.get("caller_number") or record.caller_number),
                        caller_label=str(payload.get("caller_label") or record.caller_label),
                        capabilities=dict(payload.get("capabilities") or record.capabilities),
                    )
                    await self._safe_send(session_id, {"type": "session_update", "session": session})
                elif event_type == "end":
                    session = await self.end_session(
                        session_id,
                        final_notes=str(payload.get("notes") or ""),
                        native_state=str(payload.get("state") or "ended"),
                    )
                    await self._safe_send(session_id, {"type": "session_update", "session": session})
                elif event_type == "ping":
                    await self._safe_send(session_id, {"type": "pong", "session_id": session_id})
                else:
                    await self._safe_send(session_id, {"type": "error", "message": f"Unknown companion event: {event_type}"})
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.warning("Android companion websocket error for %s: %s", session_id, exc)
            try:
                await self._safe_send(session_id, {"type": "error", "message": f"Companion socket error: {exc}"})
            except Exception:
                pass
        finally:
            with self._lock:
                record.connected = False
                record.websocket_attached = False
                record.updated_at = self._now()
                record.updated_at_ts = time.time()
                self._socket_targets.pop(session_id, None)
            self._schedule_save(force=True)

    async def _run_suggestions_job(self, session_id: str, signature: str) -> None:
        record = self._require_session(session_id)
        snapshot = self._snapshot_record(record)
        raw_text = ""
        try:
            raw_text = await asyncio.wait_for(
                asyncio.to_thread(self._generate_suggestions_text, snapshot),
                timeout=self.SUGGESTIONS_TIMEOUT_SEC + 1.0,
            )
        except Exception as exc:
            logger.info("Companion suggestions failed for %s: %s", session_id, exc)

        suggestions = self._extract_bullets(raw_text)
        with self._lock:
            current = self._sessions.get(session_id)
            if not current or self._suggestion_signature(current) != signature:
                return
            if suggestions:
                current.live_suggestions = suggestions[:3]
                current.suggestions_status = "ready"
            else:
                current.live_suggestions = current.live_suggestions or self._starter_suggestions(current)
                current.suggestions_status = "failed" if not current.live_suggestions else "starter"
            current.updated_at = self._now()
            current.updated_at_ts = time.time()
            payload = current.to_dict()

        self._schedule_save()
        await self._safe_send(
            session_id,
            {
                "type": "suggestions",
                "suggestions": payload.get("live_suggestions", []),
                "session": payload,
            },
        )

    async def _run_summary_job(self, session_id: str) -> None:
        try:
            record = self._require_session(session_id)
            snapshot = self._snapshot_record(record)
            summary_text = ""
            action_items: List[str] = []
            try:
                summary_text, action_items = await asyncio.wait_for(
                    asyncio.to_thread(self._generate_summary_text, snapshot),
                    timeout=self.SUMMARY_TIMEOUT_SEC + 1.0,
                )
            except Exception as exc:
                logger.info("Companion summary failed for %s: %s", session_id, exc)

            with self._lock:
                current = self._sessions.get(session_id)
                if not current:
                    return
                current.summary_text = summary_text
                current.action_items = action_items[:5]
                current.summary_status = "ready" if summary_text else "failed"
                current.updated_at = self._now()
                current.updated_at_ts = time.time()
                payload = current.to_dict()

            self._schedule_save(force=True)
            self._write_memory_entry(current)
            if self._social_memory_service:
                self._social_memory_service.record_call_summary(
                    source="android_companion",
                    session_id=current.session_id,
                    caller_label=current.caller_label,
                    caller_number=current.caller_number,
                    transcript_or_summary=current.summary_text or current.live_transcript,
                    notes=current.notes_draft,
                    action_items=current.action_items,
                    metadata={
                        "provider": current.provider,
                        "call_id": current.call_id,
                        "device_id": current.device_id,
                    },
                    background=True,
                )
            await self._safe_send(
                session_id,
                {
                    "type": "summary",
                    "summary_text": payload.get("summary_text", ""),
                    "action_items": payload.get("action_items", []),
                    "session": payload,
                },
            )
        finally:
            self._summary_tasks.pop(session_id, None)

    def _generate_suggestions_text(self, record: AndroidCompanionRecord) -> str:
        prompt = self._build_suggestions_prompt(record)
        if self._groq_service:
            return self._groq_service.background_completion(
                system=(
                    "You are J.A.R.V.I.S. Give exactly three short live call coaching bullets. "
                    "Return only bullet lines and keep each under 18 words."
                ),
                user=prompt,
                model_task="fast",
                temperature=0.2,
                timeout=self.SUGGESTIONS_TIMEOUT_SEC,
            ).strip()

        result = self._agent_service.execute(
            session_id=record.session_id,
            user_request=prompt,
            approved=True,
            notify_on_complete=False,
            timeout_seconds=int(self.SUGGESTIONS_TIMEOUT_SEC),
        )
        return str((result or {}).get("response") or "").strip()

    def _generate_summary_text(self, record: AndroidCompanionRecord) -> tuple[str, List[str]]:
        prompt = self._build_summary_prompt(record)
        content_size = len(record.live_transcript) + len(record.notes_draft)
        model_task = "fast" if content_size <= self.SUMMARY_FAST_LIMIT_CHARS else "main"
        raw_text = ""
        if self._groq_service:
            raw_text = self._groq_service.background_completion(
                system=(
                    "You are J.A.R.V.I.S. Summarize the completed call concisely and include action items as bullet lines. "
                    "Do not invent details."
                ),
                user=prompt,
                model_task=model_task,
                temperature=0.2,
                timeout=self.SUMMARY_TIMEOUT_SEC,
            ).strip()
        else:
            result = self._agent_service.execute(
                session_id=record.session_id,
                user_request=prompt,
                approved=True,
                notify_on_complete=False,
                timeout_seconds=int(self.SUMMARY_TIMEOUT_SEC),
            )
            raw_text = str((result or {}).get("response") or "").strip()

        if not raw_text:
            if record.notes_draft.strip():
                raw_text = record.notes_draft.strip()
            elif record.live_transcript.strip():
                raw_text = record.live_transcript.strip()
            else:
                raw_text = _NO_SUMMARY_TEXT
        action_items = self._extract_bullets(raw_text)
        return raw_text, action_items[:5]

    def _starter_suggestions(self, record: AndroidCompanionRecord) -> List[str]:
        suggestions: List[str] = []
        if record.provider == "whatsapp":
            suggestions.append("Confirm whether this is urgent before committing to anything.")
        else:
            suggestions.append("Ask what they need from you in one sentence.")
        if record.notes_draft.strip():
            suggestions.append("Repeat the key promise aloud so your notes stay aligned.")
        else:
            suggestions.append("Capture any deadline or promise in notes immediately.")
        if record.live_transcript.strip():
            suggestions.append("Summarize the last point back before moving on.")
        else:
            suggestions.append("Ask one clarifying question before offering a solution.")
        return suggestions[:3]

    def _build_minimal_caller_context(self, record: AndroidCompanionRecord) -> str:
        label = record.caller_label or record.caller_number or "Unknown caller"
        provider_label = "WhatsApp" if record.provider == "whatsapp" else "phone"
        parts = [f"Call provider: {provider_label}.", f"Current caller: {label}."]
        if record.provider == "whatsapp":
            parts.append("WhatsApp detection is notification-based on this device.")
        return " ".join(parts).strip()

    def _build_full_caller_context(self, record: AndroidCompanionRecord) -> str:
        parts = [self._build_minimal_caller_context(record)]
        if self._goal_service:
            try:
                goal_summary = str(self._goal_service.get_active_goals_summary() or "").strip()
                if goal_summary:
                    parts.append(f"Active goals context: {goal_summary}")
            except Exception:
                pass
        if self._reminder_service:
            try:
                reminders = self._reminder_service.get_all()[:3]
                if reminders:
                    reminder_lines = []
                    for item in reminders:
                        title = item.get("title") or item.get("message") or "Reminder"
                        when = item.get("when") or item.get("scheduled_at") or item.get("due_at") or ""
                        reminder_lines.append(f"{title} {when}".strip())
                    if reminder_lines:
                        parts.append("Upcoming reminders: " + "; ".join(reminder_lines))
            except Exception:
                pass
        return " ".join(part.strip() for part in parts if part.strip()).strip()

    def _build_suggestions_prompt(self, record: AndroidCompanionRecord) -> str:
        transcript_tail = (record.live_transcript or "")[-320:] or "none"
        notes_tail = (record.notes_draft or "")[-200:] or "none"
        return (
            "[ANDROID REAL CALL COMPANION]\n"
            "Give exactly three short, practical live suggestions for Kartavya.\n"
            "Do not use tools. Do not claim to hear audio that is not provided.\n"
            f"Call provider: {record.provider}\n"
            f"Native call state: {record.native_state}\n"
            f"Transcription mode: {record.transcription_mode}\n"
            f"Caller label: {record.caller_label}\n"
            f"Caller context: {record.caller_context}\n"
            f"Transcript tail: {transcript_tail}\n"
            f"Notes tail: {notes_tail}\n\n"
            "Return plain bullet lines only."
        )

    def _build_summary_prompt(self, record: AndroidCompanionRecord) -> str:
        return (
            "[ANDROID REAL CALL COMPANION SUMMARY]\n"
            "Summarize the completed phone or WhatsApp call for Kartavya.\n"
            "Keep it concise and useful. Then include action items as bullet lines.\n"
            "Do not invent details that were not captured.\n"
            f"Call provider: {record.provider}\n"
            f"Caller label: {record.caller_label}\n"
            f"Caller number: {record.caller_number}\n"
            f"Caller context: {record.caller_context}\n"
            f"Transcription mode: {record.transcription_mode}\n"
            f"Transcript: {record.live_transcript or 'none'}\n"
            f"Notes: {record.notes_draft or 'none'}\n"
        )

    def _write_memory_entry(self, record: AndroidCompanionRecord) -> None:
        if not self._self_learning_service or not record.summary_text.strip():
            return
        if record.summary_text.strip() == _NO_SUMMARY_TEXT:
            return
        try:
            label = record.caller_label or record.caller_number or "unknown caller"
            fact = f"Phone companion summary with {label}: {record.summary_text[:400]}"
            self._self_learning_service.add_fact_explicit(fact, category="phone_companion_call")
        except Exception as exc:
            logger.info("Companion memory write skipped for %s: %s", record.session_id, exc)

    def _extract_bullets(self, raw_text: str) -> List[str]:
        items = []
        for line in (raw_text or "").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith(("-", "*", "•")):
                stripped = stripped[1:].strip()
            elif re.match(r"^\d+[.)]\s+", stripped):
                stripped = re.sub(r"^\d+[.)]\s+", "", stripped).strip()
            if stripped and stripped not in items:
                items.append(stripped)
        return items

    def _derive_transcription_mode(self, capabilities: Dict[str, bool]) -> str:
        if capabilities.get("supportsFullTranscription") or capabilities.get("canCaptureCallAudio"):
            return "full"
        if capabilities.get("canCaptureMicDuringCall"):
            return "partial"
        return "unavailable"

    def _status_from_native_state(self, native_state: str) -> str:
        normalized = (native_state or "").strip().lower()
        if normalized in {"ringing", "dialing"}:
            return "ringing"
        if normalized in {"offhook", "active", "listening", "speaking"}:
            return "active"
        if normalized in {"ended", "idle", "disconnected"}:
            return "ended"
        return normalized or "created"

    def _require_session(self, session_id: str) -> AndroidCompanionRecord:
        self._prune_sessions()
        with self._lock:
            record = self._sessions.get(session_id)
            if not record:
                raise FileNotFoundError(f"Android companion session not found: {session_id}")
            return record

    def _find_by_call_locked(self, device_id: str, call_id: str) -> Optional[AndroidCompanionRecord]:
        for record in self._sessions.values():
            if record.device_id == device_id and record.call_id == call_id and record.status != "expired":
                return record
        return None

    def _normalize_device_id(self, device_id: str) -> str:
        normalized = (device_id or "").strip()
        if not _DEVICE_ID_RE.match(normalized):
            raise ValueError("Invalid Android companion device id")
        return normalized

    def _normalize_provider(self, provider: str) -> str:
        normalized = (provider or "cellular").strip().lower()
        if normalized not in {"cellular", "whatsapp"}:
            return "cellular"
        return normalized

    def _suggestion_signature(self, record: AndroidCompanionRecord) -> str:
        payload = "|".join(
            [
                record.session_id,
                record.native_state,
                record.caller_label,
                record.live_transcript[-320:],
                record.notes_draft[-200:],
            ]
        )
        return hashlib.sha1(payload.encode("utf-8", errors="ignore")).hexdigest()

    def _snapshot_record(self, record: AndroidCompanionRecord) -> AndroidCompanionRecord:
        return AndroidCompanionRecord.from_dict(
            record.to_dict()
            | {
                "created_at_ts": record.created_at_ts,
                "updated_at_ts": record.updated_at_ts,
            }
        )

    def _schedule_context_refresh(self, session_id: str) -> None:
        loop = self._get_running_loop()
        if loop is None:
            return
        existing = self._context_tasks.get(session_id)
        if existing and not existing.done():
            return
        self._context_tasks[session_id] = loop.create_task(self._run_context_refresh(session_id))

    async def _run_context_refresh(self, session_id: str) -> None:
        try:
            record = self._require_session(session_id)
            enriched = await asyncio.to_thread(self._build_full_caller_context, self._snapshot_record(record))
            with self._lock:
                current = self._sessions.get(session_id)
                if not current:
                    return
                current.caller_context = enriched
                current.updated_at = self._now()
                current.updated_at_ts = time.time()
            self._schedule_save()
            await self._emit_session_update(session_id)
        except Exception as exc:
            logger.info("Companion caller-context enrichment skipped for %s: %s", session_id, exc)
        finally:
            self._context_tasks.pop(session_id, None)

    def _schedule_summary(self, session_id: str) -> None:
        loop = self._get_running_loop()
        if loop is None:
            summary_text, action_items = self._generate_summary_text(self._snapshot_record(self._require_session(session_id)))
            record = self._require_session(session_id)
            with self._lock:
                record.summary_text = summary_text
                record.action_items = action_items[:5]
                record.summary_status = "ready" if summary_text else "failed"
                record.updated_at = self._now()
                record.updated_at_ts = time.time()
            self._schedule_save(force=True)
            self._write_memory_entry(record)
            return
        existing = self._summary_tasks.get(session_id)
        if existing and not existing.done():
            return
        self._summary_tasks[session_id] = loop.create_task(self._run_summary_job(session_id))

    async def _emit_session_update(self, session_id: str) -> None:
        try:
            payload = self.get_session(session_id)
        except FileNotFoundError:
            return
        await self._safe_send(session_id, {"type": "session_update", "session": payload})

    async def _safe_send(self, session_id: str, payload: Dict[str, Any]) -> None:
        websocket = self._socket_targets.get(session_id)
        if websocket is None:
            return
        lock = self._socket_locks.setdefault(session_id, asyncio.Lock())
        async with lock:
            try:
                await websocket.send_json(payload)
            except Exception as exc:
                logger.debug("Android companion socket send skipped for %s: %s", session_id, exc)

    def _schedule_save(self, *, force: bool = False) -> None:
        if force:
            self._flush_save()
            return
        with self._lock:
            self._dirty = True
        self._dirty_event.set()

    def _save_worker_loop(self) -> None:
        while not self._save_stop.is_set():
            self._dirty_event.wait(self.SAVE_DEBOUNCE_SEC)
            self._dirty_event.clear()
            if self._save_stop.is_set():
                break
            if self._dirty:
                self._flush_save()

    def _flush_save(self) -> None:
        with self._lock:
            payload = []
            for record in self._sessions.values():
                item = record.to_dict()
                item["created_at_ts"] = record.created_at_ts
                item["updated_at_ts"] = record.updated_at_ts
                payload.append(item)
            self._dirty = False
        try:
            self._sessions_path.parent.mkdir(parents=True, exist_ok=True)
            self._sessions_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            logger.warning("Android companion session save failed: %s", exc)

    def _prune_sessions(self) -> None:
        now = time.time()
        finished_cutoff = now - self.FINISHED_RETENTION_SEC
        stale_live_cutoff = now - self.STALE_LIVE_RETENTION_SEC
        modified = False
        with self._lock:
            removable = []
            for session_id, record in self._sessions.items():
                if (
                    record.status not in {"ended", "expired"}
                    and not record.connected
                    and not record.websocket_attached
                    and record.updated_at_ts < stale_live_cutoff
                ):
                    record.status = "expired"
                    record.native_state = "ended"
                    record.ended_at = record.ended_at or self._now()
                    modified = True
                if record.status in {"ended", "expired"} and record.updated_at_ts < finished_cutoff:
                    removable.append(session_id)
            for session_id in removable:
                self._sessions.pop(session_id, None)
                self._socket_targets.pop(session_id, None)
                self._socket_locks.pop(session_id, None)
                modified = True
        if modified:
            self._schedule_save(force=True)

    def _load(self) -> None:
        if not self._sessions_path.exists():
            return
        try:
            payload = json.loads(self._sessions_path.read_text(encoding="utf-8"))
            sessions = {}
            for item in payload:
                session_id = item.get("session_id")
                if not session_id:
                    continue
                record = AndroidCompanionRecord.from_dict(item)
                record.connected = False
                record.websocket_attached = False
                sessions[session_id] = record
            self._sessions = sessions
            self._prune_sessions()
        except Exception as exc:
            logger.warning("Android companion session load failed: %s", exc)
            self._sessions = {}

    def _now(self) -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def _get_running_loop(self) -> Optional[asyncio.AbstractEventLoop]:
        try:
            return asyncio.get_running_loop()
        except RuntimeError:
            return None

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.services.thread_manager import ThreadManager


class SocialMemoryService:
    """Write-ingestion layer for Tier 7 social memory events."""

    EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
    PHONE_RE = re.compile(r"(?:(?:\+?\d[\d\-\s]{7,}\d))")
    NAME_RE = re.compile(r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})?)\b")
    RELATIONSHIP_HINTS = {
        "mom": "family",
        "mother": "family",
        "dad": "family",
        "father": "family",
        "brother": "family",
        "sister": "family",
        "friend": "friend",
        "colleague": "colleague",
        "boss": "colleague",
        "manager": "colleague",
        "recruiter": "recruiter",
        "client": "client",
    }
    STOP_NAMES = {"Jarvis", "JARVIS", "WhatsApp", "Telegram", "Google", "Desktop", "Android", "Friday", "Monday"}

    def __init__(self, *, person_intelligence_service: Any, emotional_intelligence_service: Optional[Any] = None) -> None:
        self._people = person_intelligence_service
        self._emotional = emotional_intelligence_service

    def record_chat_turn(self, *, session_id: str, user_message: str, assistant_response: str, background: bool = True) -> None:
        transcript = f"User: {user_message}\nAssistant: {assistant_response}".strip()
        metadata = self._default_metadata_for_source("chat")
        payload = {
            "source": "chat",
            "session_id": session_id,
            "transcript_or_summary": transcript,
            "participants": self._extract_participants(user_message),
            "tone_or_emotion": self._derive_emotion(user_message, assistant_response),
            "promises_or_followups": self._extract_followups(user_message, assistant_response),
            "artifacts": {"session_id": session_id},
            **metadata,
        }
        self.record_interaction(payload, background=background)

    def record_call_summary(
        self,
        *,
        source: str,
        session_id: str,
        caller_label: str = "",
        caller_number: str = "",
        transcript_or_summary: str = "",
        notes: str = "",
        action_items: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        background: bool = True,
    ) -> None:
        participants = self._extract_participants(" ".join(part for part in [caller_label, caller_number, transcript_or_summary] if part))
        if caller_label or caller_number:
            participants.insert(0, {"name": caller_label.strip(), "phone": caller_number.strip(), "relationship": "unknown", "confidence": 0.9 if caller_label or caller_number else 0.5})
        metadata_values = self._default_metadata_for_source(source)
        payload = {
            "source": source,
            "session_id": session_id,
            "transcript_or_summary": "\n".join(part for part in [transcript_or_summary.strip(), notes.strip()] if part).strip(),
            "participants": participants,
            "tone_or_emotion": self._derive_emotion(transcript_or_summary or notes, ""),
            "promises_or_followups": list(action_items or []),
            "artifacts": dict(metadata or {}),
            **metadata_values,
        }
        self.record_interaction(payload, background=background)

    def record_email_draft(self, *, draft_id: str, session_id: str, to: str, subject: str, body: str, background: bool = True) -> None:
        participants = self._extract_participants(" ".join([to, subject, body]))
        email_match = self.EMAIL_RE.search(to or "")
        if email_match:
            participants.insert(0, {"name": self._display_name_from_email(email_match.group(0)), "email": email_match.group(0).lower(), "relationship": "unknown", "confidence": 0.95})
        metadata = self._default_metadata_for_source("email_draft")
        payload = {
            "source": "email_draft",
            "session_id": session_id,
            "transcript_or_summary": f"Subject: {subject}\nBody: {body}".strip(),
            "participants": participants,
            "tone_or_emotion": self._derive_emotion(body, ""),
            "promises_or_followups": self._extract_followups(body, ""),
            "artifacts": {"draft_id": draft_id, "to": to},
            **metadata,
        }
        self.record_interaction(payload, background=background)

    def record_interaction(self, interaction: Dict[str, Any], *, background: bool = True) -> None:
        payload = dict(interaction)
        if background:
            ThreadManager.get().fire_and_forget(lambda: self._people.ingest_interaction(payload))
            return
        self._people.ingest_interaction(payload)

    def _derive_emotion(self, user_message: str, assistant_response: str) -> str:
        if not self._emotional:
            return ""
        try:
            analysis = self._emotional.analyze_interaction(user_message=user_message or "", assistant_response=assistant_response or "")
        except Exception:
            return ""
        primary = str(analysis.get("primary_emotion") or "").strip()
        tone = str(analysis.get("preferred_tone") or "").strip()
        sentiment = str(analysis.get("sentiment") or "").strip()
        return ", ".join(part for part in [primary, tone, sentiment] if part)

    def _extract_participants(self, text: str) -> List[Dict[str, Any]]:
        cleaned = str(text or "")
        participants: List[Dict[str, Any]] = []
        seen = set()
        for email in self.EMAIL_RE.findall(cleaned):
            key = ("email", email.lower())
            if key in seen:
                continue
            seen.add(key)
            participants.append({"name": self._display_name_from_email(email), "email": email.lower(), "relationship": "unknown", "confidence": 0.95, "observed_facts": [{"kind": "email", "value": email.lower(), "confidence": 0.95, "source": "parsed"}]})
        for phone in self.PHONE_RE.findall(cleaned):
            normalized_phone = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
            if len(re.sub(r"\D", "", normalized_phone)) < 8:
                continue
            key = ("phone", normalized_phone)
            if key in seen:
                continue
            seen.add(key)
            participants.append({"name": "", "phone": normalized_phone, "relationship": "unknown", "confidence": 0.92, "observed_facts": [{"kind": "phone", "value": normalized_phone, "confidence": 0.92, "source": "parsed"}]})
        for match in self.NAME_RE.findall(cleaned):
            name = str(match).strip()
            if name in self.STOP_NAMES:
                continue
            key = ("name", name.lower())
            if key in seen:
                continue
            seen.add(key)
            relationship = self._infer_relationship(cleaned, name)
            participants.append({"name": name, "relationship": relationship, "confidence": 0.62 if relationship == "unknown" else 0.75, "observed_facts": [], "inferred_traits": []})
        return participants[:6]

    def _extract_followups(self, user_message: str, assistant_response: str) -> List[str]:
        text = " ".join(part.strip() for part in [user_message or "", assistant_response or ""] if part).strip()
        if not text:
            return []
        patterns = [
            re.compile(r"\b(?:send|share|follow up|reply|call|message|ping|meet)\b[^.!?\n]{0,60}", re.I),
            re.compile(r"\b(?:tonight|tomorrow|later today|next week|by [A-Za-z0-9: ]+)\b[^.!?\n]{0,60}", re.I),
        ]
        found: List[str] = []
        for pattern in patterns:
            for match in pattern.findall(text):
                phrase = " ".join(str(match).split()).strip(" .")
                if phrase and phrase not in found:
                    found.append(phrase)
        return found[:4]

    def _infer_relationship(self, text: str, name: str) -> str:
        lowered = text.lower()
        for marker, relationship in self.RELATIONSHIP_HINTS.items():
            if marker in lowered:
                return relationship
        if "with " + name.lower() in lowered or "to " + name.lower() in lowered:
            return "contact"
        return "unknown"

    @staticmethod
    def _display_name_from_email(email: str) -> str:
        local = email.split("@", 1)[0]
        local = re.sub(r"[._-]+", " ", local)
        return " ".join(part.capitalize() for part in local.split() if part) or email

    @staticmethod
    def _default_metadata_for_source(source: str) -> Dict[str, Any]:
        normalized = (source or "unknown").strip().lower()
        consent = "owner_visible"
        retention = "local_persistent"
        confidence = 0.72
        if normalized in {"android_companion", "phone_call"}:
            consent = "call_context_enabled"
            confidence = 0.78
        elif normalized == "email_draft":
            consent = "draft_context_enabled"
            confidence = 0.85
        return {
            "consent_state": consent,
            "retention_class": retention,
            "confidence": confidence,
        }

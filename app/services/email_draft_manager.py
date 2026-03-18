"""
Email Draft Manager
=================
Manages pending email drafts for user approval before sending.
"""

import json
import logging
from pathlib import Path
from typing import Dict, Optional, Any
from datetime import datetime, timedelta

logger = logging.getLogger("J.A.R.V.I.S")

DRAFTS_FILE = Path("database/pending_email_drafts.json")
MAX_DRAFT_AGE_DAYS = 14
MAX_TOTAL_DRAFTS = 200


class DraftManager:
    """
    Manages email drafts pending user approval.
    
    Flow:
    1. User asks to draft reply → create_draft()
    2. Show draft to user → wait for approval
    3. User says "send it" → approve_draft() → send email
    4. Or user says "discard" → delete_draft()
    """
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._drafts: Dict[str, Dict] = {}  # session_id -> draft data
        self._create_observers = []
        self._load()
        self._initialized = True
        logger.info("DraftManager initialized")
    
    def _load(self):
        """Load drafts from disk."""
        if DRAFTS_FILE.exists():
            try:
                with open(DRAFTS_FILE) as f:
                    loaded = json.load(f)
                self._drafts = loaded if isinstance(loaded, dict) else {}
            except Exception:
                self._drafts = {}
        else:
            self._drafts = {}

        self._sanitize_and_prune()
    
    def _save(self):
        """Save drafts to disk."""
        try:
            self._sanitize_and_prune()
            DRAFTS_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(DRAFTS_FILE, "w") as f:
                json.dump(self._drafts, f, indent=2)
        except Exception as e:
            logger.warning(f"Failed to save drafts: {e}")

    def _sanitize_and_prune(self):
        """Normalize draft records and remove stale/invalid entries."""
        now = datetime.now()
        oldest_allowed = now - timedelta(days=MAX_DRAFT_AGE_DAYS)
        sanitized: Dict[str, Dict[str, Any]] = {}

        for draft_id, draft in self._drafts.items():
            if not isinstance(draft_id, str) or not isinstance(draft, dict):
                continue

            to = str(draft.get("to") or "").strip()
            subject = str(draft.get("subject") or "").strip()
            body = str(draft.get("body") or "").strip()
            if not to or not subject or not body:
                continue

            created_raw = str(draft.get("created_at") or "").strip()
            try:
                created_dt = datetime.fromisoformat(created_raw) if created_raw else now
            except ValueError:
                created_dt = now

            if created_dt < oldest_allowed:
                continue

            sanitized[draft_id] = {
                "session_id": str(draft.get("session_id") or "default"),
                "to": to,
                "subject": subject,
                "body": body,
                "original_email": str(draft.get("original_email") or ""),
                "created_at": created_dt.isoformat(),
            }

        # Keep the newest N drafts to avoid unbounded state growth.
        ordered = sorted(
            sanitized.items(),
            key=lambda item: item[1].get("created_at", ""),
            reverse=True,
        )
        self._drafts = dict(ordered[:MAX_TOTAL_DRAFTS])

    def _find_duplicate_draft(
        self,
        session_id: str,
        to: str,
        subject: str,
        body: str,
        original_email: str,
    ) -> Optional[str]:
        """Return matching draft_id if an identical draft already exists."""
        for draft_id, draft in self._drafts.items():
            if (
                draft.get("session_id") == session_id
                and draft.get("to") == to
                and draft.get("subject") == subject
                and draft.get("body") == body
                and draft.get("original_email", "") == original_email
            ):
                return draft_id
        return None
    
    def create_draft(
        self,
        session_id: str,
        to: str,
        subject: str,
        body: str,
        original_email: str = "",
    ) -> str:
        """
        Create a pending draft. Returns draft_id.
        """
        session_id = (session_id or "default").strip() or "default"
        to = (to or "").strip()
        subject = (subject or "").strip()
        body = (body or "").strip()
        original_email = original_email or ""

        duplicate_id = self._find_duplicate_draft(session_id, to, subject, body, original_email)
        if duplicate_id:
            logger.info(f"Draft duplicate detected; reusing {duplicate_id} for session {session_id}")
            return duplicate_id

        # Keep one active draft per session so old drafts do not keep resurfacing in UI.
        self.clear_session(session_id)

        draft_id = f"draft_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
        
        self._drafts[draft_id] = {
            "session_id": session_id,
            "to": to,
            "subject": subject,
            "body": body,
            "original_email": original_email,
            "created_at": datetime.now().isoformat(),
        }
        
        self._save()
        logger.info(f"Created draft {draft_id} for session {session_id}")
        draft_payload = {"id": draft_id, **self._drafts[draft_id]}
        for observer in list(self._create_observers):
            try:
                observer(draft_payload)
            except Exception as e:
                logger.debug(f"Draft observer failed for {draft_id}: {e}")
        
        return draft_id

    def add_create_observer(self, callback):
        """Register a callback invoked after a draft is created."""
        if callback and callback not in self._create_observers:
            self._create_observers.append(callback)
    
    def get_draft(self, session_id: str) -> Optional[Dict]:
        """Get the most recent draft for a session."""
        drafts_by_time = []
        for draft_id, draft in self._drafts.items():
            if draft.get("session_id") == session_id:
                drafts_by_time.append((draft_id, draft))
        
        if not drafts_by_time:
            return None
        
        drafts_by_time.sort(key=lambda x: x[1].get("created_at", ""), reverse=True)
        draft_id, draft = drafts_by_time[0]
        return {"id": draft_id, **draft}
    
    def get_draft_by_id(self, draft_id: str) -> Optional[Dict]:
        """Get draft by ID."""
        if draft_id in self._drafts:
            return {"id": draft_id, **self._drafts[draft_id]}
        return None
    
    def approve_draft(self, draft_id: str) -> Optional[Dict]:
        """Approve a draft, returns the draft data for sending."""
        if draft_id not in self._drafts:
            return None
        
        draft = self._drafts.pop(draft_id)
        self._save()
        
        logger.info(f"Approved draft {draft_id}")
        return draft
    
    def discard_draft(self, draft_id: str) -> bool:
        """Discard a draft."""
        if draft_id not in self._drafts:
            return False
        
        del self._drafts[draft_id]
        self._save()
        
        logger.info(f"Discarded draft {draft_id}")
        return True
    
    def list_drafts(self, session_id: str = None) -> list:
        """List all drafts, optionally filtered by session."""
        self._sanitize_and_prune()
        drafts = []
        for draft_id, draft in self._drafts.items():
            if session_id is None or draft.get("session_id") == session_id:
                drafts.append({"id": draft_id, **draft})
        drafts.sort(key=lambda d: d.get("created_at", ""), reverse=True)
        return drafts
    
    def clear_session(self, session_id: str):
        """Clear all drafts for a session."""
        to_remove = [
            draft_id for draft_id, draft in self._drafts.items()
            if draft.get("session_id") == session_id
        ]
        for draft_id in to_remove:
            del self._drafts[draft_id]
        if to_remove:
            self._save()


# Global instance
_draft_manager = None


def get_draft_manager() -> DraftManager:
    global _draft_manager
    if _draft_manager is None:
        _draft_manager = DraftManager()
    return _draft_manager

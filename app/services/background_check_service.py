"""
Background Check Service
=====================
Periodically checks Gmail and Calendar, sends notifications via Telegram.
"""

import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Any

logger = logging.getLogger("J.A.R.V.I.S")

# Default settings
DEFAULT_INTERVAL_MINUTES = 120  # 2 hours
STATE_FILE = Path("database/background_check_state.json")
MAX_TRACKED_EMAIL_KEYS = 500


class BackgroundCheckService:
    """
    Runs background checks every N minutes.
    Checks Gmail for important emails and Calendar for busy days.
    Sends notifications via Telegram if items found.
    """
    
    def __init__(
        self,
        interval_minutes: int = DEFAULT_INTERVAL_MINUTES,
        telegram_service=None,
        groq_service=None,
        enabled: bool = True,
    ):
        self.interval_seconds = interval_minutes * 60
        self.telegram = telegram_service
        self._groq_service = groq_service
        self.enabled = enabled
        
        self._state: Dict = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None
        
        self._load_state()
        logger.info(f"BackgroundCheckService initialized (every {interval_minutes}min, enabled={enabled})")
    
    def _load_state(self):
        """Load state from disk."""
        if STATE_FILE.exists():
            try:
                with open(STATE_FILE, "r") as f:
                    self._state = json.load(f)
                self._state.setdefault("notified_email_keys", [])
                return
            except Exception:
                pass
        
        self._state = {
            "last_check": None,
            "last_email_check": None,
            "last_calendar_check": None,
            "notification_count": 0,
            "last_notification": None,
            "notified_email_keys": [],
        }
    
    def _save_state(self):
        """Save state to disk."""
        try:
            STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(STATE_FILE, "w") as f:
                json.dump(self._state, f, indent=2)
        except Exception as e:
            logger.warning(f"Failed to save background check state: {e}")
    
    def start(self):
        """Start the background check loop."""
        if self._running:
            return
        if not self.enabled:
            logger.info("BackgroundCheckService disabled")
            return
        
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="background-check")
        self._thread.start()
        logger.info("BackgroundCheckService started")
    
    def stop(self):
        """Stop the background check loop."""
        self._running = False
    
    def _loop(self):
        """Main background loop."""
        # Wait a bit before first check
        time.sleep(30)
        
        while self._running:
            try:
                self._run_check()
            except Exception as e:
                logger.warning(f"Background check error: {e}")
            
            # Sleep in small increments for responsive shutdown
            for _ in range(self.interval_seconds // 10):
                if not self._running:
                    return
                time.sleep(10)
    
    def _run_check(self):
        """Run the actual check."""
        now = datetime.now(timezone.utc)
        
        notifications = []
        
        # Check emails - with auto-draft for urgent ones
        email_result = self._check_emails(auto_draft=True)
        if email_result:
            notifications.append(email_result)
        
        # Check calendar
        calendar_notification = self._check_calendar()
        if calendar_notification:
            notifications.append(calendar_notification)
        
        # Send combined notification if any
        if notifications:
            combined = self._combine_notifications(notifications)
            self._send_notification(combined)
            
            self._state["last_notification"] = now.isoformat()
            self._state["notification_count"] = self._state.get("notification_count", 0) + 1
        
        self._state["last_check"] = now.isoformat()
        self._save_state()

    def _email_key(self, email_msg: Dict[str, Any]) -> str:
        """Build a stable key for deduplicating email notifications across restarts."""
        msg_id = str(email_msg.get("id") or "").strip()
        if msg_id:
            return f"id:{msg_id}"

        thread_id = str(email_msg.get("threadId") or "").strip()
        if thread_id:
            return f"thread:{thread_id}"

        subject = str(email_msg.get("subject") or "").strip().lower()
        sender = str(email_msg.get("from") or "").strip().lower()
        date = str(email_msg.get("date") or "").strip()
        return f"meta:{subject}|{sender}|{date}"
    
    def _check_emails(self, auto_draft: bool = False) -> Optional[str]:
        """Check for important/unread emails. Optionally auto-draft replies."""
        try:
            from app.connectors.registry import ConnectorRegistry
            registry = ConnectorRegistry()
            gmail = registry.get("gmail")

            if not gmail:
                return None

            # Check for important unread emails
            result = gmail.search_emails(query="is:important is:unread", max_results=5)

            if result.success:
                emails = result.data.get("messages", []) if result.data else []
                seen_keys = set(self._state.get("notified_email_keys", []))
                new_emails: List[Dict[str, Any]] = []
                new_keys: List[str] = []

                for email_msg in emails:
                    key = self._email_key(email_msg)
                    if key in seen_keys:
                        continue
                    new_emails.append(email_msg)
                    new_keys.append(key)

                if not new_emails:
                    return None

                # Get details
                subjects = [e.get("subject", "No subject")[:40] for e in new_emails[:3]]
                subjects_str = "\n".join(f"  - {s}" for s in subjects)

                # Auto-draft for the most recent important email if enabled
                draft_info = ""
                if auto_draft:
                    draft_msg = self._auto_draft_reply(gmail, new_emails[0])
                    if draft_msg:
                        draft_info = "\n\nI've drafted a reply! Say 'send it' to approve."

                tracked = self._state.get("notified_email_keys", [])
                tracked.extend(new_keys)
                if len(tracked) > MAX_TRACKED_EMAIL_KEYS:
                    tracked = tracked[-MAX_TRACKED_EMAIL_KEYS:]
                self._state["notified_email_keys"] = tracked

                return f"{len(new_emails)} new important unread email(s):\n{subjects_str}{draft_info}"

            return None
        except Exception as e:
            logger.debug(f"Email check failed: {e}")
            return None

    def _auto_draft_reply(self, gmail, email_msg) -> Optional[str]:
        """Auto-draft a reply to an important email."""
        try:
            from app.services.email_draft_manager import get_draft_manager
            
            # Get email details
            subject = email_msg.get("subject", "No subject")
            from_email = email_msg.get("from", "")
            
            # Extract email address
            import re
            match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', from_email)
            to_email = match.group(0) if match else from_email
            
            # Get full email content
            # For now, use subject + snippet as context
            snippet = email_msg.get("snippet", "")
            
            # Use LLM to draft reply
            from app.services.groq_service import GroqService
            groq_service = getattr(self, '_groq_service', None)
            
            if not groq_service:
                # Try to get it from main app
                return None
            
            system_prompt = """You are Jarvis, an AI assistant. Draft a short, professional reply to the email below.
Keep it concise (2 sentences)."""
            
            response = groq_service.background_completion(
                system=system_prompt,
                user=f"Email:\nSubject: {subject}\n\n{snippet}",
                model_task="fast"
            )
            
            if not response:
                logger.debug("Auto-draft: LLM returned empty response")
                return None
            
            # Save as draft
            dm = get_draft_manager()
            draft_id = dm.create_draft(
                session_id="background_check",
                to=to_email,
                subject=f"Re: {subject}",
                body=response,
                original_email=f"Subject: {subject}\n\n{snippet}",
            )
            
            logger.info(f"Auto-created draft {draft_id} for email from {to_email}")
            
            return f"Reply drafted to {to_email}: {response[:100]}..."
            
        except Exception as e:
            logger.debug(f"Auto-draft failed: {e}")
            return None
    
    def _check_calendar(self) -> Optional[str]:
        """Check if tomorrow is busy."""
        try:
            from app.connectors.registry import ConnectorRegistry
            registry = ConnectorRegistry()
            calendar = registry.get("calendar")
            
            if not calendar:
                return None
            
            # Check tomorrow
            tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
            start = tomorrow.replace(hour=0, minute=0, second=0)
            end = tomorrow.replace(hour=23, minute=59, second=59)
            
            result = calendar.upcoming_events(
                calendar_id="primary",
                time_min=start.isoformat(),
                time_max=end.isoformat(),
                max_results=50
            )
            
            if result.success:
                events = result.data.get("items", []) if result.data else []
                count = len(events)
                
                if count >= 5:
                    titles = [e.get("summary", "Untitled")[:30] for e in events[:3]]
                    titles_str = "\n".join(f"  • {t}" for t in titles)
                    
                    return f"📅 Tomorrow is busy: {count} meetings:\n{titles_str}"
            
            return None
        except Exception as e:
            logger.debug(f"Calendar check failed: {e}")
            return None
    
    def _combine_notifications(self, notifications: List[str]) -> str:
        """Combine multiple notifications into one message."""
        header = "🔔 Jarvis Update:\n\n"
        body = "\n\n".join(notifications)
        footer = "\n\nNeed help with anything?"
        return header + body + footer
    
    def _send_notification(self, message: str):
        """Send notification via Telegram."""
        if not self.telegram:
            logger.info(f"Would send notification: {message[:100]}...")
            return
        
        try:
            self.telegram.send_message(message)
            logger.info("Background check notification sent")
        except Exception as e:
            logger.warning(f"Failed to send Telegram notification: {e}")
    
    def trigger_now(self) -> str:
        """Manually trigger a check. Returns notification message."""
        self._run_check()
        
        last = self._state.get("last_notification")
        if last:
            return f"Check complete. Last notification was at {last}"
        return "Check complete. No new items found."
    
    def get_status(self) -> Dict:
        """Get service status."""
        return {
            "enabled": self.enabled,
            "interval_minutes": self.interval_seconds // 60,
            "running": self._running,
            "last_check": self._state.get("last_check"),
            "notification_count": self._state.get("notification_count", 0),
            "last_notification": self._state.get("last_notification"),
        }


# Global instance
_background_check_service = None


def get_background_check_service() -> Optional[BackgroundCheckService]:
    return _background_check_service


def init_background_check_service(
    interval_minutes: int = DEFAULT_INTERVAL_MINUTES,
    telegram_service=None,
    groq_service=None,
    enabled: bool = True,
) -> BackgroundCheckService:
    """Initialize the global background check service."""
    global _background_check_service

    _background_check_service = BackgroundCheckService(
        interval_minutes=interval_minutes,
        telegram_service=telegram_service,
        groq_service=groq_service,
        enabled=enabled,
    )

    return _background_check_service

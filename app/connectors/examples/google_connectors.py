"""
Google Connectors (Gmail + Calendar)
====================================
Practical connector implementations for Tier 3:
- Gmail: inbox read/search/draft/send + thread linking + lightweight summarization
- Calendar: upcoming/check availability/create event + NL scheduling + conflict detection
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.connectors.base import (
    BaseConnector,
    ConnectorAction,
    ConnectorConfig,
    RequestMethod,
    ConnectorResponse,
)

logger = logging.getLogger("J.A.R.V.I.S")


def _to_rfc3339(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _extract_email_parts(gmail_message: Dict[str, Any]) -> Dict[str, Any]:
    payload = gmail_message.get("payload", {}) or {}
    headers = {h.get("name", "").lower(): h.get("value", "") for h in payload.get("headers", [])}
    snippet = gmail_message.get("snippet", "")
    return {
        "id": gmail_message.get("id"),
        "threadId": gmail_message.get("threadId"),
        "subject": headers.get("subject", "(no subject)"),
        "from": headers.get("from", ""),
        "to": headers.get("to", ""),
        "date": headers.get("date", ""),
        "snippet": snippet,
    }


class GmailConnector(BaseConnector):
    """Google Gmail API connector."""

    def __init__(self, config: ConnectorConfig):
        super().__init__("gmail", config)

    def _register_actions(self):
        self.register_action(
            ConnectorAction(
                name="read_inbox",
                description="Read inbox messages",
                method=RequestMethod.GET,
                endpoint="/gmail/v1/users/me/messages",
                parameters=[
                    {"name": "max_results", "type": "integer", "description": "Max messages", "default": 10},
                    {"name": "label_ids", "type": "string", "description": "Comma-separated labels", "default": "INBOX"},
                ],
            )
        )
        self.register_action(
            ConnectorAction(
                name="search_emails",
                description="Search emails using Gmail query",
                method=RequestMethod.GET,
                endpoint="/gmail/v1/users/me/messages",
                parameters=[
                    {"name": "query", "type": "string", "description": "Gmail search query"},
                    {"name": "max_results", "type": "integer", "description": "Max results", "default": 10},
                ],
                required_params=["query"],
            )
        )
        self.register_action(
            ConnectorAction(
                name="draft_email",
                description="Create a draft email",
                method=RequestMethod.POST,
                endpoint="/gmail/v1/users/me/drafts",
                parameters=[
                    {"name": "to", "type": "string", "description": "Recipient email"},
                    {"name": "subject", "type": "string", "description": "Subject line"},
                    {"name": "body", "type": "string", "description": "Email body"},
                ],
                required_params=["to", "subject", "body"],
            )
        )
        self.register_action(
            ConnectorAction(
                name="send_email",
                description="Send an email immediately",
                method=RequestMethod.POST,
                endpoint="/gmail/v1/users/me/messages/send",
                parameters=[
                    {"name": "to", "type": "string", "description": "Recipient email"},
                    {"name": "subject", "type": "string", "description": "Subject line"},
                    {"name": "body", "type": "string", "description": "Email body"},
                ],
                required_params=["to", "subject", "body"],
                dangerous=True,
            )
        )

    def _gmail_request(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> ConnectorResponse:
        return self.get(endpoint, params=params or {})

    def _format_gmail_message(self, to: str, subject: str, body: str) -> str:
        raw = f"To: {to}\r\nSubject: {subject}\r\n\r\n{body}"
        import base64
        return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("utf-8")

    def read_inbox(self, max_results: int = 10, label_ids: str = "INBOX") -> ConnectorResponse:
        labels = [x.strip() for x in label_ids.split(",") if x.strip()]
        resp = self._gmail_request(
            "/gmail/v1/users/me/messages",
            params={"maxResults": max_results, "labelIds": labels},
        )
        if not resp.is_ok:
            return resp
        items = resp.data.get("messages", []) if isinstance(resp.data, dict) else []
        detailed: List[Dict[str, Any]] = []
        for item in items:
            msg_id = item.get("id")
            if not msg_id:
                continue
            m = self.get(f"/gmail/v1/users/me/messages/{msg_id}", params={"format": "metadata"})
            if m.is_ok and isinstance(m.data, dict):
                detailed.append(_extract_email_parts(m.data))
        return ConnectorResponse(success=True, status_code=200, data={"messages": detailed})

    def search_emails(self, query: str, max_results: int = 10) -> ConnectorResponse:
        resp = self._gmail_request(
            "/gmail/v1/users/me/messages",
            params={"q": query, "maxResults": max_results},
        )
        if not resp.is_ok:
            return resp
        items = resp.data.get("messages", []) if isinstance(resp.data, dict) else []
        detailed: List[Dict[str, Any]] = []
        for item in items:
            msg_id = item.get("id")
            if not msg_id:
                continue
            m = self.get(f"/gmail/v1/users/me/messages/{msg_id}", params={"format": "metadata"})
            if m.is_ok and isinstance(m.data, dict):
                detailed.append(_extract_email_parts(m.data))
        return ConnectorResponse(success=True, status_code=200, data={"messages": detailed})

    def draft_email(self, to: str, subject: str, body: str) -> ConnectorResponse:
        encoded = self._format_gmail_message(to, subject, body)
        return self.post("/gmail/v1/users/me/drafts", json_data={"message": {"raw": encoded}})

    def send_email(self, to: str, subject: str, body: str) -> ConnectorResponse:
        encoded = self._format_gmail_message(to, subject, body)
        return self.post("/gmail/v1/users/me/messages/send", json_data={"raw": encoded})

    def summarize_email_thread(self, thread_id: str, max_messages: int = 10) -> ConnectorResponse:
        resp = self.get(f"/gmail/v1/users/me/threads/{thread_id}")
        if not resp.is_ok:
            return resp
        messages = (resp.data or {}).get("messages", [])[:max_messages] if isinstance(resp.data, dict) else []
        parsed = [_extract_email_parts(m) for m in messages]
        lines = []
        for m in parsed:
            lines.append(f"- {m.get('date','')}: {m.get('from','')} -> {m.get('subject','')} | {m.get('snippet','')}")
        summary = "\n".join(lines) if lines else "No messages found in thread."
        return ConnectorResponse(success=True, status_code=200, data={"thread_id": thread_id, "summary": summary, "messages": parsed})

    def link_thread_memory(self, thread_id: str, memory_service: Any) -> ConnectorResponse:
        summary_resp = self.summarize_email_thread(thread_id)
        if not summary_resp.is_ok:
            return summary_resp
        try:
            content = summary_resp.data.get("summary", "")
            if hasattr(memory_service, "remember"):
                memory_service.remember(f"gmail_thread_{thread_id}", content)
            elif hasattr(memory_service, "store"):
                memory_service.store("gmail", f"thread:{thread_id}", content)
            return ConnectorResponse(success=True, status_code=200, data={"linked": True, "thread_id": thread_id})
        except Exception as e:
            return ConnectorResponse(success=False, status_code=500, error=f"Failed to link thread memory: {e}")

    def execute_action(self, action_name: str, **params) -> ConnectorResponse:
        if action_name in ("read_inbox", "gmail_read_inbox"):
            return self.read_inbox(
                max_results=int(params.get("max_results", 10)),
                label_ids=str(params.get("label_ids", "INBOX")),
            )
        if action_name in ("search_emails", "gmail_search_emails"):
            query = params.get("query")
            if not query:
                return ConnectorResponse(success=False, status_code=400, error="Missing required parameter: query")
            return self.search_emails(query=str(query), max_results=int(params.get("max_results", 10)))
        if action_name in ("draft_email", "gmail_draft_email"):
            for p in ("to", "subject", "body"):
                if p not in params:
                    return ConnectorResponse(success=False, status_code=400, error=f"Missing required parameter: {p}")
            return self.draft_email(str(params["to"]), str(params["subject"]), str(params["body"]))
        if action_name in ("send_email", "gmail_send_email"):
            for p in ("to", "subject", "body"):
                if p not in params:
                    return ConnectorResponse(success=False, status_code=400, error=f"Missing required parameter: {p}")
            return self.send_email(str(params["to"]), str(params["subject"]), str(params["body"]))
        return super().execute_action(action_name, **params)


class GoogleCalendarConnector(BaseConnector):
    """Google Calendar API connector."""

    def __init__(self, config: ConnectorConfig):
        super().__init__("calendar", config)

    def _register_actions(self):
        self.register_action(
            ConnectorAction(
                name="upcoming_events",
                description="View upcoming events",
                method=RequestMethod.GET,
                endpoint="/calendar/v3/calendars/{calendar_id}/events",
                parameters=[
                    {"name": "calendar_id", "type": "string", "description": "Calendar id", "default": "primary", "in": "path"},
                    {"name": "max_results", "type": "integer", "description": "Max results", "default": 10},
                ],
            )
        )
        self.register_action(
            ConnectorAction(
                name="check_availability",
                description="Check free/busy availability",
                method=RequestMethod.POST,
                endpoint="/calendar/v3/freeBusy",
                parameters=[
                    {"name": "start", "type": "string", "description": "RFC3339 start"},
                    {"name": "end", "type": "string", "description": "RFC3339 end"},
                    {"name": "calendar_id", "type": "string", "description": "Calendar id", "default": "primary"},
                ],
                required_params=["start", "end"],
            )
        )
        self.register_action(
            ConnectorAction(
                name="create_event",
                description="Create a calendar event",
                method=RequestMethod.POST,
                endpoint="/calendar/v3/calendars/{calendar_id}/events",
                parameters=[
                    {"name": "calendar_id", "type": "string", "description": "Calendar id", "default": "primary", "in": "path"},
                    {"name": "title", "type": "string", "description": "Event title"},
                    {"name": "start", "type": "string", "description": "RFC3339 start"},
                    {"name": "end", "type": "string", "description": "RFC3339 end"},
                    {"name": "description", "type": "string", "description": "Description", "default": ""},
                ],
                required_params=["title", "start", "end"],
                dangerous=True,
            )
        )

    def upcoming_events(self, calendar_id: str = "primary", max_results: int = 10) -> ConnectorResponse:
        now = _to_rfc3339(datetime.utcnow().replace(tzinfo=timezone.utc))
        return self.get(
            f"/calendar/v3/calendars/{calendar_id}/events",
            params={
                "timeMin": now,
                "singleEvents": True,
                "orderBy": "startTime",
                "maxResults": max_results,
            },
        )

    def check_availability(self, start: str, end: str, calendar_id: str = "primary") -> ConnectorResponse:
        body = {"timeMin": start, "timeMax": end, "items": [{"id": calendar_id}]}
        resp = self.post("/calendar/v3/freeBusy", json_data=body)
        if not resp.is_ok:
            return resp
        busy = (((resp.data or {}).get("calendars", {}).get(calendar_id, {})).get("busy", []) if isinstance(resp.data, dict) else [])
        return ConnectorResponse(success=True, status_code=200, data={"available": len(busy) == 0, "busy_slots": busy})

    def detect_conflicts(self, start: str, end: str, calendar_id: str = "primary") -> ConnectorResponse:
        return self.check_availability(start=start, end=end, calendar_id=calendar_id)

    def create_event(self, title: str, start: str, end: str, description: str = "", calendar_id: str = "primary") -> ConnectorResponse:
        conflict = self.detect_conflicts(start, end, calendar_id=calendar_id)
        if not conflict.is_ok:
            return conflict
        if not conflict.data.get("available", False):
            return ConnectorResponse(success=False, status_code=409, error="Time conflict detected", data=conflict.data)
        body = {
            "summary": title,
            "description": description,
            "start": {"dateTime": start},
            "end": {"dateTime": end},
        }
        return self.post(f"/calendar/v3/calendars/{calendar_id}/events", json_data=body)

    def natural_language_schedule(
        self,
        text: str,
        default_duration_minutes: int = 30,
        now: Optional[datetime] = None,
    ) -> ConnectorResponse:
        """
        Lightweight NL parser examples:
        - "tomorrow 3pm" / "today 7:30 pm"
        - "in 2 hours"
        """
        now = now or datetime.now(timezone.utc)
        lower = text.strip().lower()

        match_in_hours = re.search(r"in\s+(\d+)\s+hour", lower)
        if match_in_hours:
            hours = int(match_in_hours.group(1))
            start_dt = now + timedelta(hours=hours)
            end_dt = start_dt + timedelta(minutes=default_duration_minutes)
            return ConnectorResponse(success=True, status_code=200, data={"start": _to_rfc3339(start_dt), "end": _to_rfc3339(end_dt)})

        day_offset = 0
        if "tomorrow" in lower:
            day_offset = 1
        elif "today" in lower:
            day_offset = 0

        m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", lower)
        if not m:
            return ConnectorResponse(success=False, status_code=400, error="Could not parse time from natural language")

        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        ampm = m.group(3)
        if ampm == "pm" and hour != 12:
            hour += 12
        if ampm == "am" and hour == 12:
            hour = 0

        target_date = (now + timedelta(days=day_offset)).date()
        start_dt = datetime(target_date.year, target_date.month, target_date.day, hour, minute, tzinfo=timezone.utc)
        end_dt = start_dt + timedelta(minutes=default_duration_minutes)
        return ConnectorResponse(success=True, status_code=200, data={"start": _to_rfc3339(start_dt), "end": _to_rfc3339(end_dt)})

    def execute_action(self, action_name: str, **params) -> ConnectorResponse:
        if action_name in ("upcoming_events", "calendar_upcoming_events"):
            return self.upcoming_events(
                calendar_id=str(params.get("calendar_id", "primary")),
                max_results=int(params.get("max_results", 10)),
            )
        if action_name in ("check_availability", "calendar_check_availability"):
            if "start" not in params or "end" not in params:
                return ConnectorResponse(success=False, status_code=400, error="Missing required parameters: start, end")
            return self.check_availability(
                start=str(params["start"]),
                end=str(params["end"]),
                calendar_id=str(params.get("calendar_id", "primary")),
            )
        if action_name in ("create_event", "calendar_create_event"):
            for p in ("title", "start", "end"):
                if p not in params:
                    return ConnectorResponse(success=False, status_code=400, error=f"Missing required parameter: {p}")
            return self.create_event(
                title=str(params["title"]),
                start=str(params["start"]),
                end=str(params["end"]),
                description=str(params.get("description", "")),
                calendar_id=str(params.get("calendar_id", "primary")),
            )
        return super().execute_action(action_name, **params)

"""
Gmail and Calendar Tools
========================
Tools for interacting with Gmail and Google Calendar via OAuth2 connectors.
"""

import logging
from typing import Any, Dict, List, Optional

from app.connectors.registry import ConnectorRegistry
from app.tools.base import Tool, ToolSchema, ToolParameter, ToolCategory

logger = logging.getLogger("J.A.R.V.I.S")


def _get_gmail_connector():
    """Get the Gmail connector from registry."""
    registry = ConnectorRegistry()
    return registry.get("gmail")


def _get_calendar_connector():
    """Get the Calendar connector from registry."""
    registry = ConnectorRegistry()
    return registry.get("calendar")


class GmailReadInboxTool(Tool):
    """Read emails from Gmail inbox."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="gmail_read_inbox",
            description="Read emails from Gmail inbox. Returns sender, subject, date, and snippet.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("max_results", int, "Maximum number of emails to retrieve", required=False, default=10),
                ToolParameter("label_ids", str, "Gmail label (INBOX, SPAM, TRASH, etc.)", required=False, default="INBOX"),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        gmail = _get_gmail_connector()
        if not gmail:
            return {"status": "error", "output": "", "error": "Gmail connector not configured"}
        
        max_results = kwargs.get("max_results", 10)
        label_ids = kwargs.get("label_ids", "INBOX")
        
        result = gmail.read_inbox(max_results=max_results, label_ids=label_ids)
        
        if result.success:
            emails = result.data.get("messages", []) if result.data else []
            if not emails:
                return {"status": "ok", "output": "No emails found.", "error": ""}
            
            lines = ["Your recent emails:"]
            for i, msg in enumerate(emails, 1):
                subject = msg.get("subject", "(no subject)")
                from_email = msg.get("from", "Unknown")
                date = msg.get("date", "")
                snippet = msg.get("snippet", "")[:150]
                lines.append(f"{i}. From: {from_email}")
                lines.append(f"   Subject: {subject}")
                lines.append(f"   Date: {date}")
                lines.append(f"   Preview: {snippet}")
                lines.append("")
            
            return {"status": "ok", "output": "\n".join(lines), "error": ""}
        else:
            return {"status": "error", "output": "", "error": result.error}


class GmailSearchEmailsTool(Tool):
    """Search emails in Gmail."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="gmail_search_emails",
            description="Search emails using Gmail query syntax. Useful for finding emails from specific senders, with specific subjects, etc.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("query", str, "Gmail search query (e.g., 'from:john@gmail.com', 'subject:meeting', 'is:unread')", required=True),
                ToolParameter("max_results", int, "Maximum number of results", required=False, default=10),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        gmail = _get_gmail_connector()
        if not gmail:
            return {"status": "error", "output": "", "error": "Gmail connector not configured"}
        
        query = kwargs.get("query", "")
        max_results = kwargs.get("max_results", 10)
        
        result = gmail.search_emails(query=query, max_results=max_results)
        
        if result.success:
            emails = result.data.get("messages", []) if result.data else []
            if not emails:
                return {"status": "ok", "output": "No emails found matching your search.", "error": ""}
            
            lines = [f"Emails matching '{query}':"]
            for i, msg in enumerate(emails, 1):
                subject = msg.get("subject", "(no subject)")
                from_email = msg.get("from", "Unknown")
                date = msg.get("date", "")
                snippet = msg.get("snippet", "")[:150]
                lines.append(f"{i}. From: {from_email}")
                lines.append(f"   Subject: {subject}")
                lines.append(f"   Date: {date}")
                lines.append(f"   Preview: {snippet}")
                lines.append("")
            
            return {"status": "ok", "output": "\n".join(lines), "error": ""}
        else:
            return {"status": "error", "output": "", "error": result.error}


class GmailSendEmailTool(Tool):
    """Send an email via Gmail."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="gmail_send_email",
            description="Send an email via Gmail.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("to", str, "Recipient email address", required=True),
                ToolParameter("subject", str, "Email subject", required=True),
                ToolParameter("body", str, "Email body content", required=True),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        gmail = _get_gmail_connector()
        if not gmail:
            return {"status": "error", "output": "", "error": "Gmail connector not configured"}
        
        to_email = kwargs.get("to", "")
        subject = kwargs.get("subject", "")
        body = kwargs.get("body", "")
        
        if not to_email or not subject:
            return {"status": "error", "output": "", "error": "Missing to or subject"}
        
        result = gmail.send_email(to=to_email, subject=subject, body=body)
        
        if result.success:
            return {"status": "ok", "output": f"Email sent to {to_email} with subject '{subject}'", "error": ""}
        else:
            return {"status": "error", "output": "", "error": result.error}


class GmailGetUnreadTool(Tool):
    """Get unread emails from Gmail."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="gmail_get_unread",
            description="Get all unread emails from Gmail inbox.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("max_results", int, "Maximum number of emails", required=False, default=20),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        gmail = _get_gmail_connector()
        if not gmail:
            return {"status": "error", "output": "", "error": "Gmail connector not configured"}
        
        max_results = kwargs.get("max_results", 20)
        
        # Search for unread emails
        result = gmail.search_emails(query="is:unread", max_results=max_results)
        
        if result.success:
            emails = result.data.get("messages", []) if result.data else []
            if not emails:
                return {"status": "ok", "output": "No unread emails.", "error": ""}
            
            lines = [f"You have {len(emails)} unread emails:"]
            for i, msg in enumerate(emails, 1):
                subject = msg.get("subject", "(no subject)")
                from_email = msg.get("from", "Unknown")
                date = msg.get("date", "")
                snippet = msg.get("snippet", "")[:150]
                lines.append(f"{i}. From: {from_email}")
                lines.append(f"   Subject: {subject}")
                lines.append(f"   Date: {date}")
                lines.append(f"   Preview: {snippet}")
                lines.append("")
            
            return {"status": "ok", "output": "\n".join(lines), "error": ""}
        else:
            return {"status": "error", "output": "", "error": result.error}


class GmailGetImportantTool(Tool):
    """Get important emails (marked as important by Gmail)."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="gmail_get_important",
            description="Get emails marked as important by Gmail.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("max_results", int, "Maximum number of emails", required=False, default=10),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        gmail = _get_gmail_connector()
        if not gmail:
            return {"status": "error", "output": "", "error": "Gmail connector not configured"}
        
        max_results = kwargs.get("max_results", 10)
        
        # Search for important emails
        result = gmail.search_emails(query="is:important", max_results=max_results)
        
        if result.success:
            emails = result.data.get("messages", []) if result.data else []
            if not emails:
                return {"status": "ok", "output": "No important emails.", "error": ""}
            
            lines = [f"Important emails ({len(emails)}):"]
            for i, msg in enumerate(emails, 1):
                subject = msg.get("subject", "(no subject)")
                from_email = msg.get("from", "Unknown")
                date = msg.get("date", "")
                snippet = msg.get("snippet", "")[:150]
                lines.append(f"{i}. From: {from_email}")
                lines.append(f"   Subject: {subject}")
                lines.append(f"   Date: {date}")
                lines.append(f"   Preview: {snippet}")
                lines.append("")
            
            return {"status": "ok", "output": "\n".join(lines), "error": ""}
        else:
            return {"status": "error", "output": "", "error": result.error}


class CalendarGetEventsTool(Tool):
    """Get upcoming calendar events."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="calendar_get_events",
            description="Get upcoming events from Google Calendar.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("max_results", int, "Maximum number of events", required=False, default=10),
                ToolParameter("calendar_id", str, "Calendar ID (usually 'primary')", required=False, default="primary"),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        calendar = _get_calendar_connector()
        if not calendar:
            return {"status": "error", "output": "", "error": "Calendar connector not configured"}
        
        max_results = kwargs.get("max_results", 10)
        calendar_id = kwargs.get("calendar_id", "primary")
        
        result = calendar.upcoming_events(calendar_id=calendar_id, max_results=max_results)
        
        if result.success:
            events = result.data.get("items", []) if result.data else []
            if not events:
                return {"status": "ok", "output": "No upcoming events.", "error": ""}
            
            lines = ["Your upcoming events:"]
            for i, event in enumerate(events, 1):
                start = event.get("start", {})
                end = event.get("end", {})
                title = event.get("summary", "(no title)")
                start_time = start.get("dateTime", start.get("date", "TBD"))
                end_time = end.get("dateTime", end.get("date", "TBD"))
                desc = event.get("description", "")[:100]
                
                lines.append(f"{i}. {title}")
                lines.append(f"   Start: {start_time}")
                lines.append(f"   End: {end_time}")
                if desc:
                    lines.append(f"   Description: {desc}")
                lines.append("")
            
            return {"status": "ok", "output": "\n".join(lines), "error": ""}
        else:
            return {"status": "error", "output": "", "error": result.error}


def _parse_datetime(dt_str: str, is_end: bool = False) -> str:
    """Parse various datetime formats and return ISO 8601 with timezone.
    
    Args:
        dt_str: The datetime string to parse
        is_end: If True, extract the end time from dict-like input
    """
    from datetime import datetime, timezone
    dt_str = dt_str.strip()
    
    # Handle dict-like output from parse_datetime tool (e.g., "Start: 2026-03-03T03:00:00Z\nEnd: 2026-03-03T04:00:00Z")
    if ('Start:' in dt_str or 'start:' in dt_str.lower() or 'End:' in dt_str):
        import re
        # If extracting end time, look for End pattern first
        if is_end:
            match = re.search(r'[Ee]nd[:\s]*(\d{4}-\d{2}-\d{2}T[\d:]+Z?)', dt_str)
            if match:
                dt_str = match.group(1)
            else:
                # Fallback: find second datetime occurrence
                matches = re.findall(r'(\d{4}-\d{2}-\d{2}T[\d:]+Z?)', dt_str)
                dt_str = matches[1] if len(matches) > 1 else matches[0] if matches else dt_str
        else:
            match = re.search(r'[Ss]tart[:\s]*(\d{4}-\d{2}-\d{2}T[\d:]+Z?)', dt_str)
            if match:
                dt_str = match.group(1)
            else:
                # Try to find any ISO-like pattern
                match = re.search(r'(\d{4}-\d{2}-\d{2}T[\d:]+Z?)', dt_str)
                if match:
                    dt_str = match.group(1)
    
    # Already has timezone or Z
    if 'Z' in dt_str or '+' in dt_str or dt_str.endswith('Z'):
        return dt_str if dt_str.endswith('Z') else dt_str
    
    # Try parsing common formats
    formats = [
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ]
    
    for fmt in formats:
        try:
            dt = datetime.strptime(dt_str, fmt)
            dt = dt.replace(tzinfo=timezone.utc)
            return dt.isoformat().replace("+00:00", "Z")
        except ValueError:
            continue
    
    # Return as-is if parsing fails (let API handle error)
    return dt_str


class CalendarCreateEventTool(Tool):
    """Create a calendar event."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="calendar_create_event",
            description="Create a new event in Google Calendar.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("title", str, "Event title", required=True),
                ToolParameter("start", str, "Start time (e.g., 2026-03-02T14:00:00Z or 2026-03-02 14:00:00)", required=True),
                ToolParameter("end", str, "End time (e.g., 2026-03-02T14:30:00Z or 2026-03-02 14:30:00)", required=True),
                ToolParameter("description", str, "Event description", required=False, default=""),
                ToolParameter("calendar_id", str, "Calendar ID", required=False, default="primary"),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        calendar = _get_calendar_connector()
        if not calendar:
            return {"status": "error", "output": "", "error": "Calendar connector not configured"}
        
        title = kwargs.get("title", "")
        start = kwargs.get("start", "")
        end = kwargs.get("end", "")
        description = kwargs.get("description", "")
        calendar_id = kwargs.get("calendar_id", "primary")
        
        if not title or not start or not end:
            return {"status": "error", "output": "", "error": "Missing title, start, or end"}
        
        # Parse and normalize datetime format
        start = _parse_datetime(start, is_end=False)
        end = _parse_datetime(end, is_end=True)
        
        import logging
        logging.getLogger("J.A.R.V.I.S").info(f"Calendar create_event: title={title}, start={start}, end={end}")
        
        # Validate datetime format
        if 'T' not in start or 'T' not in end:
            return {"status": "error", "output": "", "error": f"Invalid date format: start={start}, end={end}. Use ISO format like 2026-03-03T14:00:00Z"}
        
        result = calendar.create_event(
            title=title,
            start=start,
            end=end,
            description=description,
            calendar_id=calendar_id
        )
        
        if result.success:
            return {"status": "ok", "output": f"Event '{title}' created successfully", "error": ""}
        else:
            return {"status": "error", "output": "", "error": result.error}


class CalendarCheckAvailabilityTool(Tool):
    """Check calendar availability."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="calendar_check_availability",
            description="Check if a time slot is free in the calendar.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("start", str, "Start time in ISO 8601 format", required=True),
                ToolParameter("end", str, "End time in ISO 8601 format", required=True),
                ToolParameter("calendar_id", str, "Calendar ID", required=False, default="primary"),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        calendar = _get_calendar_connector()
        if not calendar:
            return {"status": "error", "output": "", "error": "Calendar connector not configured"}
        
        start = kwargs.get("start", "")
        end = kwargs.get("end", "")
        calendar_id = kwargs.get("calendar_id", "primary")
        
        if not start or not end:
            return {"status": "error", "output": "", "error": "Missing start or end time"}
        
        # Parse and normalize datetime format
        start = _parse_datetime(start, is_end=False)
        end = _parse_datetime(end, is_end=True)
        
        result = calendar.check_availability(start=start, end=end, calendar_id=calendar_id)
        
        if result.success:
            available = result.data.get("available", False) if result.data else False
            return {"status": "ok", "output": {"available": available}, "error": ""}
        else:
            return {"status": "error", "output": "", "error": result.error}


def create_gmail_tools() -> List[Tool]:
    """Create all Gmail tools."""
    return [
        GmailReadInboxTool(),
        GmailSearchEmailsTool(),
        GmailSendEmailTool(),
        GmailGetUnreadTool(),
        GmailGetImportantTool(),
    ]


def create_calendar_tools() -> List[Tool]:
    """Create all Calendar tools."""
    return [
        CalendarGetEventsTool(),
        CalendarCreateEventTool(),
        CalendarCheckAvailabilityTool(),
    ]

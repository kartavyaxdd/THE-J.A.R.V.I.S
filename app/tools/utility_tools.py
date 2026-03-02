"""
Utility Tools
============
Helper tools that LLM uses to process/transform data before main tools.
These bridge natural language to structured tool inputs.
"""

import re
import json
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta, timezone

from app.tools.base import Tool, ToolSchema, ToolParameter, ToolCategory


# =====================================================================
# DATE/TIME PARSING
# =====================================================================


class DateTimeParserTool(Tool):
    """Convert natural language date/time to ISO format for calendar."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="parse_datetime",
            description="Convert natural language to ISO datetime. Use FIRST when user mentions any date/time.",
            category=ToolCategory.UTILITY,
            parameters=[
                ToolParameter("input", str, "Natural language (e.g., 'tomorrow 2pm', 'next Friday', 'in 2 hours')", required=True),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        input_text = kwargs.get("input", "")
        if not input_text:
            return {"status": "error", "output": "", "error": "No input"}
        
        result = _parse_datetime(input_text)
        
        return {
            "status": "ok",
            "output": f"Start: {result['start']}\nEnd: {result['end']}",
            "data": result,
            "error": ""
        }


# =====================================================================
# EMAIL/PHONE/URL EXTRACTION
# =====================================================================


class ExtractEmailsTool(Tool):
    """Extract email addresses from text."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="extract_emails",
            description="Extract all email addresses from text. Use when user mentions a name and you need their email.",
            category=ToolCategory.UTILITY,
            parameters=[
                ToolParameter("text", str, "Text to extract emails from", required=True),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        text = kwargs.get("text", "")
        emails = re.findall(r'[\w\.-]+@[\w\.-]+\.\w+', text)
        
        if not emails:
            # Try to find patterns like "john" and suggest gmail
            names = re.findall(r'\b([a-z]+)\b', text.lower())
            suggestions = [f"{n}@gmail.com" for n in names[:3] if len(n) > 2]
            return {
                "status": "ok",
                "output": "No emails found. Suggestions: " + ", ".join(suggestions) if suggestions else "No suggestions",
                "data": {"emails": [], "suggestions": suggestions},
                "error": ""
            }
        
        return {
            "status": "ok",
            "output": f"Found: {', '.join(emails)}",
            "data": {"emails": emails},
            "error": ""
        }


class ExtractPhoneTool(Tool):
    """Extract phone numbers from text."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="extract_phone",
            description="Extract phone numbers from text.",
            category=ToolCategory.UTILITY,
            parameters=[
                ToolParameter("text", str, "Text to extract phone from", required=True),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        text = kwargs.get("text", "")
        phones = re.findall(r'[\+]?[(]?[0-9]{1,3}[)]?[-\s\.]?[(]?[0-9]{1,4}[)]?[-\s\.]?[0-9]{1,4}[-\s\.]?[0-9]{1,9}', text)
        
        return {
            "status": "ok",
            "output": f"Found: {', '.join(phones)}" if phones else "No phones found",
            "data": {"phones": phones},
            "error": ""
        }


class ExtractUrlsTool(Tool):
    """Extract URLs from text."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="extract_urls",
            description="Extract URLs from text.",
            category=ToolCategory.UTILITY,
            parameters=[
                ToolParameter("text", str, "Text to extract URLs from", required=True),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        text = kwargs.get("text", "")
        urls = re.findall(r'https?://[^\s<>"{}|\\^`\[\]]+', text)
        
        return {
            "status": "ok",
            "output": f"Found: {', '.join(urls)}" if urls else "No URLs found",
            "data": {"urls": urls},
            "error": ""
        }


# =====================================================================
# TEXT PROCESSING
# =====================================================================


class SummarizeTextTool(Tool):
    """Summarize long text using LLM. Use when output is too long."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="summarize_text",
            description="Summarize long text. Use when you have lots of data and need key points.",
            category=ToolCategory.UTILITY,
            parameters=[
                ToolParameter("text", str, "Text to summarize", required=True),
                ToolParameter("max_points", int, "Maximum bullet points", required=False, default=5),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        text = kwargs.get("text", "")
        max_points = kwargs.get("max_points", 5)
        
        if len(text) < 200:
            return {"status": "ok", "output": text, "error": ""}
        
        # Simple extractive summarization
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 20]
        
        # Take first N sentences as summary
        summary = sentences[:max_points]
        
        return {
            "status": "ok",
            "output": "\n".join(f"- {s}" for s in summary),
            "error": ""
        }


class ExtractKeyInfoTool(Tool):
    """Extract structured info from unstructured text."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="extract_key_info",
            description="Extract structured info (names, dates, emails, actions) from text.",
            category=ToolCategory.UTILITY,
            parameters=[
                ToolParameter("text", str, "Text to analyze", required=True),
                ToolParameter("info_type", str, "What to extract: names, dates, emails, action_items", required=False, default="all"),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        text = kwargs.get("text", "")
        info_type = kwargs.get("info_type", "all")
        
        results = {}
        
        # Extract emails
        if info_type in ["all", "emails"]:
            results["emails"] = re.findall(r'[\w\.-]+@[\w\.-]+\.\w+', text)
        
        # Extract phones
        if info_type in ["all", "phones"]:
            results["phones"] = re.findall(r'[\+]?[(]?[0-9]{1,3}[)]?[-\s\.]?[(]?[0-9]{1,4}[)]?[-\s\.]?[0-9]{1,4}[-\s\.]?[0-9]{1,9}', text)
        
        # Extract URLs
        if info_type in ["all", "urls"]:
            results["urls"] = re.findall(r'https?://[^\s<>"{}|\\^`\[\]]+', text)
        
        # Extract potential names (capitalized words)
        if info_type in ["all", "names"]:
            words = re.findall(r'\b([A-Z][a-z]+)\b', text)
            results["names"] = list(set(words))[:10]
        
        output = "\n".join(f"{k}: {v}" for k, v in results.items())
        
        return {
            "status": "ok",
            "output": output,
            "data": results,
            "error": ""
        }


# =====================================================================
# HELPER FUNCTIONS
# =====================================================================


def _parse_datetime(input_text: str) -> Dict[str, str]:
    """Parse natural language to ISO datetime."""
    now = datetime.now(timezone.utc)
    text = input_text.lower().strip()
    
    # Handle "in X hours/minutes"
    hours_match = re.search(r'in (\d+)\s*hours?', text)
    if hours_match:
        hours = int(hours_match.group(1))
        future = now + timedelta(hours=hours)
        return {
            "start": future.isoformat().replace("+00:00", "Z"),
            "end": (future + timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
        }
    
    mins_match = re.search(r'in (\d+)\s*minutes?', text)
    if mins_match:
        mins = int(mins_match.group(1))
        future = now + timedelta(minutes=mins)
        return {
            "start": future.isoformat().replace("+00:00", "Z"),
            "end": (future + timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
        }
    
    # Handle days
    days_map = {"today": 0, "tomorrow": 1, "monday": 0, "tuesday": 1, "wednesday": 2, 
                 "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
    
    base_day = now
    for day_name, day_offset in days_map.items():
        if day_name in text:
            if day_name in ["today", "tomorrow"]:
                base_day = now + timedelta(days=day_offset)
            else:
                days_ahead = (day_offset - now.weekday() + 7) % 7
                if days_ahead == 0 and day_name not in text:
                    days_ahead = 7
                base_day = now + timedelta(days=days_ahead)
            break
    
    # Parse time
    hour, minute = 14, 0  # Default 2pm
    time_match = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)?', text)
    if time_match:
        hour = int(time_match.group(1))
        minute = int(time_match.group(2)) if time_match.group(2) else 0
        period = time_match.group(3)
        if period:
            if period == "pm" and hour != 12:
                hour += 12
            elif period == "am" and hour == 12:
                hour = 0
    
    # Duration
    duration = 1  # Default 1 hour
    dur_match = re.search(r'(\d+)\s*hours?', text)
    if dur_match:
        duration = int(dur_match.group(1))
    
    start = base_day.replace(hour=hour, minute=minute, second=0, microsecond=0)
    end = start + timedelta(hours=duration)
    
    return {
        "start": start.isoformat().replace("+00:00", "Z"),
        "end": end.isoformat().replace("+00:00", "Z"),
    }


def create_utility_tools() -> List[Tool]:
    return [
        DateTimeParserTool(),
        ExtractEmailsTool(),
        ExtractPhoneTool(),
        ExtractUrlsTool(),
        SummarizeTextTool(),
        ExtractKeyInfoTool(),
    ]

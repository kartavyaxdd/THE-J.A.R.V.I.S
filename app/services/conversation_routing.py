"""Shared routing rules for fast-by-default conversation flows."""

from __future__ import annotations

import re

_WRAPPER_RE = re.compile(r"^\[[A-Z _:-]+\]\s*", re.MULTILINE)
_FULL_AGENT_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(open|launch|run|execute|start|close|kill|restart|shutdown|install)\b",
        r"\b(search|research|look up|google|browse|browser|web)\b",
        r"\b(debug|fix|write code|coding|python|javascript|typescript|sql|regex)\b",
        r"\b(file|folder|document|pdf|csv|spreadsheet|download|upload|rename|delete|create file)\b",
        r"\b(screen|screenshot|window|desktop|watch)\b",
        r"\b(remind|reminder|workflow|goal|milestone|telegram|email draft)\b",
        r"\b(analy[sz]e deeply|deep reasoning|use tools?|tool use|full jarvis)\b",
        r"\banaly[sz]e\b.*\bdeep",
        r"https?://",
        r"\[[A-Z_]+:.*\]",
    )
]
_MAX_FAST_WORDS = 40


def normalize_conversation_text(text: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    cleaned = _WRAPPER_RE.sub("", cleaned)
    reasoning_idx = cleaned.find("\n\n[Your reasoning so far:]")
    if reasoning_idx != -1:
        cleaned = cleaned[:reasoning_idx]
    return cleaned.strip()


def should_use_full_agent(text: str) -> bool:
    cleaned = normalize_conversation_text(text)
    if not cleaned:
        return False
    if len(cleaned.split()) > _MAX_FAST_WORDS:
        return True
    return any(pattern.search(cleaned) for pattern in _FULL_AGENT_PATTERNS)


def should_use_fast_conversation(text: str) -> bool:
    return not should_use_full_agent(text)

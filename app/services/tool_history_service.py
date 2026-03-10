"""
Tool History Manager
===================
Tracks tool usage across conversation sessions so LLM can be aware of past tool executions.
"""

import json
import time
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
from threading import RLock

logger = logging.getLogger("J.A.R.V.I.S")

TOOL_HISTORY_DIR = Path("database/tool_history")


class ToolHistoryManager:
    """
    Manages tool execution history per session.
    Stores last N tool results so LLM can reference them in conversation.
    """
    
    MAX_HISTORY = 10  # Keep last 10 tool executions per session
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._history: Dict[str, List[Dict[str, Any]]] = {}
        self._loaded_sessions = set()
        self._formatted_cache: Dict[str, str] = {}
        self._lock = RLock()
        TOOL_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
        self._initialized = True
        logger.info("ToolHistoryManager initialized")
    
    def add_tool_execution(self, session_id: str, tool_name: str, params: Dict, result: Dict[str, Any], persist: bool = True):
        """Add a tool execution to history."""
        with self._lock:
            if session_id not in self._history:
                self._history[session_id] = []

            entry = {
                "tool": tool_name,
                "params": params,
                "result_summary": self._summarize_result(result),
                "status": result.get("status", "unknown"),
                "timestamp": time.time(),
            }

            self._history[session_id].append(entry)
            if len(self._history[session_id]) > self.MAX_HISTORY:
                self._history[session_id] = self._history[session_id][-self.MAX_HISTORY:]
            self._loaded_sessions.add(session_id)
            self._formatted_cache.pop(session_id, None)

        if persist:
            self._persist(session_id)
    
    def _summarize_result(self, result: Dict) -> str:
        """Create a brief summary of tool result for LLM context."""
        status = result.get("status", "")
        output = result.get("output", "")
        error = result.get("error", "")
        
        if status == "error":
            return f"ERROR: {error}"
        
        # Truncate long outputs
        if output and len(output) > 300:
            output = output[:300] + "..."
        
        return output if output else "Completed successfully"
    
    def get_history(self, session_id: str) -> List[Dict[str, Any]]:
        """Get tool history for a session."""
        self.load_from_disk(session_id)
        return self._history.get(session_id, [])
    
    def format_for_llm(self, session_id: str) -> str:
        """Format tool history as context string for LLM."""
        self.load_from_disk(session_id)
        cached = self._formatted_cache.get(session_id)
        if cached is not None:
            return cached

        history = self._history.get(session_id, [])
        if not history:
            self._formatted_cache[session_id] = ""
            return ""

        lines = ["RECENT TOOL ACTIVITY:"]
        for i, entry in enumerate(history, 1):
            tool = entry.get("tool", "unknown")
            result = entry.get("result_summary", "")[:200]
            status = entry.get("status", "")
            lines.append(f"{i}. {tool}: {status} - {result}")

        formatted = "\n".join(lines)
        self._formatted_cache[session_id] = formatted
        return formatted
    
    def _persist(self, session_id: str):
        """Save history to disk."""
        with self._lock:
            if session_id not in self._history:
                return
            payload = list(self._history[session_id])

        filepath = TOOL_HISTORY_DIR / f"{session_id}.json"
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception as e:
            logger.warning(f"Failed to persist tool history: {e}")
    
    def load_from_disk(self, session_id: str):
        """Load history from disk."""
        with self._lock:
            if session_id in self._loaded_sessions:
                return
        filepath = TOOL_HISTORY_DIR / f"{session_id}.json"
        if filepath.exists():
            try:
                with open(filepath, encoding="utf-8") as f:
                    loaded = json.load(f)
                with self._lock:
                    self._history[session_id] = loaded
            except Exception as e:
                logger.warning(f"Failed to load tool history: {e}")
        with self._lock:
            self._loaded_sessions.add(session_id)
            self._formatted_cache.pop(session_id, None)
    
    def clear(self, session_id: str):
        """Clear history for a session."""
        with self._lock:
            if session_id in self._history:
                del self._history[session_id]
            self._loaded_sessions.discard(session_id)
            self._formatted_cache.pop(session_id, None)
        filepath = TOOL_HISTORY_DIR / f"{session_id}.json"
        if filepath.exists():
            filepath.unlink()

    def flush(self, session_id: str):
        """Persist the current in-memory history for a session."""
        self._persist(session_id)


# Global instance
_tool_history = None

def get_tool_history() -> ToolHistoryManager:
    global _tool_history
    if _tool_history is None:
        _tool_history = ToolHistoryManager()
    return _tool_history

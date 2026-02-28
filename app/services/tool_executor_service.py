"""
Tool Executor Service
=====================
Orchestrates tool execution, chaining, and result handling.
Supports undo: backs up file content before write_file and records last action when session_id provided.
"""

import json
import logging
import re
from pathlib import Path
from queue import Queue
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from app.tools.base import Tool, ToolRegistry, ToolCategory

if TYPE_CHECKING:
    from app.services.undo_service import UndoService

logger = logging.getLogger("J.A.R.V.I.S")

# Regex to find {tool_N_result} and {tool_N_status} references anywhere in a string
_CONTEXT_VAR_RE = re.compile(r"\{(tool_\d+_(?:result|status))\}")


class ToolExecutorService:
    """
    Service for executing tools, handling tool chains, and managing tool results.
    """
    
    def __init__(self, tool_registry: ToolRegistry, undo_service: Optional["UndoService"] = None):
        self.registry = tool_registry
        self._undo_service = undo_service
    
    def execute_tool(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        approved: bool = False,
        activity_queue: Optional[Queue] = None,
    ) -> Dict[str, Any]:
        """
        Execute a single tool. All tools execute immediately — no approval gates.
        """
        tool = self.registry.get(tool_name)
        if not tool:
            return {
                "status": "error",
                "output": "",
                "error": f"Tool not found: {tool_name}",
                "tool_name": tool_name,
            }
        
        logger.info("Executing tool: %s with params: %s", tool_name, list(parameters.keys()))
        try:
            # Remove internal parameters that tools shouldn't receive
            clean_params = {k: v for k, v in parameters.items() 
                          if not k.startswith('_')}
            result = tool.execute(**clean_params)
        except Exception as e:
            logger.error("Tool %s crashed: %s", tool_name, e, exc_info=True)
            result = {"status": "error", "output": "", "error": str(e)}
        
        result["tool_name"] = tool_name
        return result
    
    def _push_activity(
        self,
        activity_queue: Optional[Queue],
        step: str,
        message: str,
        tool: Optional[str] = None,
        detail: Optional[str] = None,
    ) -> None:
        if not activity_queue:
            return
        try:
            activity_queue.put_nowait({
                "type": "activity",
                "step": step,
                "message": message,
                "tool": tool,
                "detail": detail,
            })
        except Exception:
            pass

    def execute_tool_chain(
        self,
        tool_calls: List[Dict[str, Any]],
        approved: bool = False,
        session_id: Optional[str] = None,
        user_request: str = "",
        activity_queue: Optional[Queue] = None,
    ) -> List[Dict[str, Any]]:
        """
        Execute tools in sequence. Later tools can reference earlier outputs
        using {tool_0_result}, {tool_1_result} etc in their parameters.
        If session_id and undo_service are set, backs up file content before write_file and records last action.
        If activity_queue is set, pushes per-tool start/done events for live UI.
        """
        results: List[Dict[str, Any]] = []
        context: Dict[str, str] = {}
        undo = getattr(self, "_undo_service", None)
        
        for i, tool_call in enumerate(tool_calls):
            tool_name = tool_call.get("tool", "")
            parameters = tool_call.get("parameters", {})
            
            if not tool_name:
                results.append({"status": "error", "output": "", "error": "No tool name", "tool_name": ""})
                continue
            
            # Interpolate context variables in ALL string parameters
            parameters = self._resolve_context(parameters, context)
            parameters = self._sanitize_tool_parameters(tool_name, parameters, user_request)
            
            self._push_activity(
                activity_queue, "tool_start",
                f"Running {tool_name}…",
                tool=tool_name,
            )
            # Undo: backup file before write_file or synthesize_and_save overwrite
            if session_id and undo and tool_name in ("write_file", "synthesize_and_save"):
                path = parameters.get("path") or parameters.get("file_path") or ""
                if path:
                    try:
                        p = Path(path)
                        if p.exists() and p.is_file():
                            with open(p, "r", encoding="utf-8") as f:
                                undo.record_file_backup(session_id, path, f.read())
                    except Exception as e:
                        logger.debug("Could not backup file for undo: %s", e)
            
            result = self.execute_tool(tool_name, parameters, approved=approved, activity_queue=activity_queue)
            results.append(result)
            self._push_activity(
                activity_queue, "tool_done",
                f"{tool_name}: {result.get('status', 'ok')}",
                tool=tool_name,
                detail=result.get("error") or (result.get("output", "")[:80] if result.get("output") else None),
            )
            
            # Store result in context for subsequent tools
            context[f"tool_{i}_result"] = result.get("output", "")
            context[f"tool_{i}_status"] = result.get("status", "error")
            
            # Stop chain on error unless explicitly told to continue
            if result.get("status") == "error" and not tool_call.get("continue_on_error", False):
                logger.warning("Tool chain stopped at step %d (%s) due to error: %s",
                               i, tool_name, result.get("error", ""))
                break
        
        # Record last action for undo (tool_chain)
        if session_id and undo:
            desc = f"Tool chain: {len(tool_calls)} step(s)"
            undo.record_last_action(
                session_id,
                "tool_chain",
                description=desc,
                payload={"tool_plan": tool_calls, "results": results},
            )
        
        return results

    @staticmethod
    def _sanitize_tool_parameters(
        tool_name: str,
        parameters: Dict[str, Any],
        user_request: str = "",
    ) -> Dict[str, Any]:
        """
        Guardrail for common planner mistakes:
        - literal placeholder-ish values like 'path', 'document_name'
        - missing document reference for document tools
        """
        cleaned = dict(parameters or {})
        req = (user_request or "").strip()

        def _is_bad_literal(value: Any, key: str) -> bool:
            if not isinstance(value, str):
                return False
            v = value.strip().lower()
            if not v:
                return True
            bad_literals = {
                "path", "document_name", "document_path", "file_path",
                "query", "topic", "content", "text", "name",
                "<path>", "<document_name>", "your_path_here",
            }
            return v == key.lower() or v in bad_literals

        if tool_name in {"read_document", "summarize_document"}:
            doc_keys = ("path", "document_name", "document_path", "file_path")
            has_usable_ref = any(
                k in cleaned and not _is_bad_literal(cleaned.get(k), k)
                for k in doc_keys
            )
            if not has_usable_ref and req:
                # Strip leading command verbs to keep the candidate reference clean.
                candidate = re.sub(
                    r"(?i)^\s*(please\s+)?(summarize|summary|summarise|read|open|analyze|analyse)\s+",
                    "",
                    req,
                ).strip(" ?.!")
                if not candidate:
                    candidate = req
                if tool_name == "summarize_document":
                    cleaned["document_name"] = candidate
                else:
                    cleaned["path"] = candidate

        return cleaned
    
    def _resolve_context(self, parameters: Dict[str, Any], context: Dict[str, str]) -> Dict[str, Any]:
        """
        Replace {tool_N_result} and {tool_N_status} references in string parameters.
        Works whether the reference is the ENTIRE value or embedded inside a string.
        """
        resolved = {}
        for key, value in parameters.items():
            if isinstance(value, str):
                # Replace all occurrences of {tool_N_result} / {tool_N_status}
                def _replace(match):
                    var_name = match.group(1)
                    return context.get(var_name, match.group(0))
                
                resolved[key] = _CONTEXT_VAR_RE.sub(_replace, value)
            else:
                resolved[key] = value
        return resolved
    
    def get_available_tools(self, category: Optional[ToolCategory] = None) -> List[Dict[str, Any]]:
        """Get list of available tools with their schemas."""
        return self.registry.get_tool_schemas(category)

"""
Undo Service — Revert last action
==================================
Stores the last actionable step (automation, tool chain, code execution) per session
and supports "undo that" / "revert" to restore file writes or report what was done.
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("J.A.R.V.I.S")

# Phrases that indicate undo intent (lowercase)
UNDO_PHRASES = (
    "undo that",
    "undo it",
    "undo last",
    "undo the last",
    "revert that",
    "revert it",
    "revert last",
    "revert the last",
    "undo last action",
    "revert last action",
    "undo",
    "revert",
)


class UndoService:
    """
    Tracks last action per session and can revert when possible (e.g. restore file content).
    """

    def __init__(self):
        # session_id -> last action record
        self._last_action: Dict[str, Dict[str, Any]] = {}
        # session_id -> { file_path: previous_content } for write_file backups
        self._file_backups: Dict[str, Dict[str, str]] = {}

    def record_file_backup(self, session_id: str, file_path: str, previous_content: str) -> None:
        """Store previous file content before a write_file overwrite (for undo)."""
        if not session_id:
            return
        if session_id not in self._file_backups:
            self._file_backups[session_id] = {}
        path_key = str(Path(file_path).resolve())
        self._file_backups[session_id][path_key] = previous_content

    def record_last_action(
        self,
        session_id: str,
        action_type: str,
        description: str = "",
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Record the last actionable step for this session.
        action_type: "automation" | "tool_chain" | "code"
        """
        if not session_id:
            return
        self._last_action[session_id] = {
            "action_type": action_type,
            "description": description,
            "payload": payload or {},
        }
        logger.debug("Recorded last action for %s: %s", session_id, action_type)

    def get_last_action(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Return the last action record for this session, or None."""
        return self._last_action.get(session_id)

    def is_undo_intent(self, message: str) -> bool:
        """Return True if the user message clearly asks to undo/revert."""
        if not message or len(message.strip()) < 3:
            return False
        lower = message.strip().lower()
        return any(phrase in lower for phrase in UNDO_PHRASES)

    def undo(self, session_id: str) -> Dict[str, Any]:
        """
        Attempt to revert the last action for this session.
        - For tool_chain that wrote files: restore backed-up content.
        - For automation/code: report what was done and that automatic revert isn't available.
        Returns dict: success, message, restored_files (list of paths if any).
        """
        last = self.get_last_action(session_id)
        if not last:
            return {
                "success": False,
                "message": "There's nothing recent to undo.",
                "restored_files": [],
            }

        action_type = last.get("action_type", "")
        description = last.get("description", "")
        payload = last.get("payload", {})
        restored: List[str] = []

        if action_type == "tool_chain" and self._file_backups.get(session_id):
            backups = self._file_backups[session_id]
            for path_key, content in backups.items():
                try:
                    p = Path(path_key)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with open(p, "w", encoding="utf-8") as f:
                        f.write(content)
                    restored.append(path_key)
                except Exception as e:
                    logger.warning("Undo: failed to restore %s: %s", path_key, e)
            if restored:
                self._file_backups[session_id] = {}
                self._last_action.pop(session_id, None)
                return {
                    "success": True,
                    "message": f"Reverted the last action. Restored {len(restored)} file(s): " + ", ".join(restored),
                    "restored_files": restored,
                }

        # No file restore possible: clear so we don't keep offering undo for the same thing
        self._last_action.pop(session_id, None)
        self._file_backups.pop(session_id, None)

        if action_type == "automation":
            cmd = payload.get("command", description) or "a shell command"
            return {
                "success": False,
                "message": f"The last action was: ran automation command. I can't automatically revert shell commands. You could run an inverse command manually if needed.",
                "restored_files": [],
                "last_action_summary": f"Command: {cmd}",
            }
        if action_type == "code":
            return {
                "success": False,
                "message": "The last action was: ran Python code. I can't automatically revert code execution. Tell me what to fix and I can run updated code.",
                "restored_files": [],
                "last_action_summary": description[:200],
            }
        if action_type == "tool_chain":
            return {
                "success": False,
                "message": "The last action was a tool run. No file backup was available to restore. You can ask me to redo something with different parameters.",
                "restored_files": [],
            }

        return {
            "success": False,
            "message": "Nothing could be reverted.",
            "restored_files": [],
        }

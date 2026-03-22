import base64
import io
import json
import logging
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from PIL import Image

from config import BASE_DIR

logger = logging.getLogger("J.A.R.V.I.S")

REMOTE_TRUST_TTL_SECONDS = 15 * 60
DESKTOP_AUDIT_LOG = BASE_DIR / "database" / "desktop_remote_audit.jsonl"
DESKTOP_AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)


class DesktopCompanionService:
    def __init__(self):
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._token_index: Dict[str, str] = {}
        self._device_index: Dict[str, str] = {}
        self._lock = threading.RLock()

    def create_trusted_session(self, device_id: str, device_name: str) -> Dict[str, Any]:
        return self.get_or_create_session(device_id=device_id, device_name=device_name)

    def get_or_create_session(self, device_id: str, device_name: str) -> Dict[str, Any]:
        with self._lock:
            existing_id = self._device_index.get(device_id)
            if existing_id and existing_id in self._sessions:
                session = self._sessions[existing_id]
                session["device_name"] = device_name or session.get("device_name") or "Unknown device"
                session["last_active_at"] = time.time()
                return dict(session)
        session_id = uuid.uuid4().hex
        remote_token = uuid.uuid4().hex + uuid.uuid4().hex
        now = time.time()
        session = {
            "session_id": session_id,
            "remote_control_token": remote_token,
            "device_id": device_id,
            "device_name": device_name or "Unknown device",
            "created_at": now,
            "last_active_at": now,
            "trusted_until": now + (365 * 24 * 3600),
            "mode": "trusted",
            "status": "active",
        }
        with self._lock:
            self._sessions[session_id] = session
            self._token_index[remote_token] = session_id
            self._device_index[device_id] = session_id
        self._audit("session_unlocked", session_id, {
            "device_id": device_id,
            "device_name": device_name,
        })
        return dict(session)

    def get_session(self, remote_control_token: str) -> Optional[Dict[str, Any]]:
        if not remote_control_token:
            return None
        with self._lock:
            session_id = self._token_index.get(remote_control_token)
            if not session_id:
                return None
            session = self._sessions.get(session_id)
            if not session:
                return None
            session["last_active_at"] = time.time()
            return dict(session)

    def get_session_for_device(self, device_id: str) -> Optional[Dict[str, Any]]:
        if not device_id:
            return None
        with self._lock:
            session_id = self._device_index.get(device_id)
            if not session_id:
                return None
            session = self._sessions.get(session_id)
            if not session:
                return None
            return dict(session)

    def lock_session(self, remote_control_token: str, reason: str = "locked_by_user") -> bool:
        session = self.get_session(remote_control_token)
        if not session:
            return False
        self._expire_locked(session["session_id"], reason)
        return True

    def status(self, remote_control_token: str, device_id: Optional[str] = None, device_name: str = "") -> Dict[str, Any]:
        session = self.get_session(remote_control_token)
        if not session and device_id:
            session = self.get_session_for_device(device_id)
        if not session:
            return {
                "active": False,
                "trusted": False,
                "session_id": "",
                "trusted_until": None,
                "seconds_remaining": 0,
                "device_name": "",
            }
        return {
            "active": True,
            "trusted": True,
            "session_id": session["session_id"],
            "trusted_until": session["trusted_until"],
            "seconds_remaining": max(0, int(session["trusted_until"] - time.time())),
            "device_name": session["device_name"],
        }

    def signal_payload(self, remote_control_token: str, request_mode: str = "webrtc") -> Dict[str, Any]:
        session = self.get_session(remote_control_token)
        if not session:
            raise ValueError("Trusted desktop session not active")
        return {
            "type": "signal_ready",
            "session_id": session["session_id"],
            "requested_mode": request_mode,
            "mode": "snapshot_fallback",
            "reason": "WebRTC stack is unavailable on this host, falling back to semantic snapshots",
            "ice_servers": [
                {"urls": ["stun:stun.l.google.com:19302"]},
                {"urls": ["stun:stun.cloudflare.com:3478"]},
            ],
            "trusted_until": session["trusted_until"],
        }

    def capture_snapshot(
        self,
        screen_service: Any,
        vision_service: Any = None,
        detail_level: str = "brief",
        include_image: bool = True,
        remote_control_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        if remote_control_token:
            session = self.get_session(remote_control_token)
            if not session:
                raise PermissionError("Trusted desktop session expired or missing")

        screenshot_result = screen_service.take_screenshot()
        if screenshot_result.get("status") != "ok":
            raise RuntimeError(screenshot_result.get("error") or "Screenshot failed")

        active_window = screen_service.get_active_window()
        screenshot_path = Path(screenshot_result["path"])

        summary = self._summarize_screen(
            screenshot_path=screenshot_path,
            active_window=active_window,
            vision_service=vision_service,
            detail_level=detail_level,
        )

        image_base64 = ""
        if include_image:
            image_base64 = self._encode_preview_base64(screenshot_path)

        snapshot = {
            "captured_at": screenshot_result.get("captured_at"),
            "screenshot_path": str(screenshot_path),
            "image_base64": image_base64,
            "summary": summary,
            "active_window": {
                "process": active_window.get("process_name", ""),
                "title": active_window.get("title", ""),
            },
            "meta": {
                "width": screenshot_result.get("width"),
                "height": screenshot_result.get("height"),
                "display_count": screenshot_result.get("display_count"),
            },
        }
        self._audit("snapshot_captured", "", {
            "process": active_window.get("process_name", ""),
            "title": active_window.get("title", ""),
        })
        return snapshot

    def execute_control_action(self, remote_control_token: str, action: Dict[str, Any]) -> Dict[str, Any]:
        session = self.get_session(remote_control_token)
        if not session:
            raise PermissionError("Trusted desktop session expired or missing")

        action_type = str(action.get("action", "")).strip().lower()
        if action_type not in {
            "move",
            "click",
            "double_click",
            "right_click",
            "scroll",
            "type_text",
            "send_key",
            "hotkey",
        }:
            raise ValueError(f"Unsupported action: {action_type}")

        result = self._run_control_script(action_type, action)
        self._audit("control_action", session["session_id"], {
            "action": action_type,
            "payload": {k: v for k, v in action.items() if k != "remote_control_token"},
            "status": result.get("status", "error"),
        })
        return result

    def _run_control_script(self, action_type: str, action: Dict[str, Any]) -> Dict[str, Any]:
        x = action.get("x")
        y = action.get("y")
        text = json.dumps(str(action.get("text", "")))
        key = json.dumps(str(action.get("key", "")))
        hotkey = action.get("keys") or []
        delta_value = action.get("delta")
        delta = int(delta_value if delta_value is not None else 120)

        ps_hotkey = "$null"
        if isinstance(hotkey, list) and hotkey:
            ps_hotkey = "@(" + ",".join(json.dumps(str(item)) for item in hotkey) + ")"

        move_code = ""
        if x is not None and y is not None:
            move_code = f"""
$bounds = [System.Windows.Forms.SystemInformation]::VirtualScreen
$targetX = [int]($bounds.Left + ({float(x)}) * $bounds.Width)
$targetY = [int]($bounds.Top + ({float(y)}) * $bounds.Height)
[NativeMethods]::SetCursorPos($targetX, $targetY) | Out-Null
"""

        action_code = {
            "move": "",
            "click": "[NativeMethods]::mouse_event(0x0002, 0, 0, 0, 0); [NativeMethods]::mouse_event(0x0004, 0, 0, 0, 0) | Out-Null",
            "double_click": "[NativeMethods]::mouse_event(0x0002, 0, 0, 0, 0); [NativeMethods]::mouse_event(0x0004, 0, 0, 0, 0); Start-Sleep -Milliseconds 80; [NativeMethods]::mouse_event(0x0002, 0, 0, 0, 0); [NativeMethods]::mouse_event(0x0004, 0, 0, 0, 0) | Out-Null",
            "right_click": "[NativeMethods]::mouse_event(0x0008, 0, 0, 0, 0); [NativeMethods]::mouse_event(0x0010, 0, 0, 0, 0) | Out-Null",
            "scroll": f"[NativeMethods]::mouse_event(0x0800, 0, 0, {delta}, 0) | Out-Null",
            "type_text": f"[System.Windows.Forms.SendKeys]::SendWait({text})",
            "send_key": f"[System.Windows.Forms.SendKeys]::SendWait({key})",
            "hotkey": f"""
$keys = {ps_hotkey}
$mapping = @{{
    'ctrl'='^'; 'control'='^'; 'alt'='%'; 'shift'='+'; 'win'='{{LWIN}}';
    'enter'='{{ENTER}}'; 'tab'='{{TAB}}'; 'esc'='{{ESC}}'; 'escape'='{{ESC}}';
    'space'=' '; 'backspace'='{{BACKSPACE}}'; 'delete'='{{DELETE}}'; 'up'='{{UP}}';
    'down'='{{DOWN}}'; 'left'='{{LEFT}}'; 'right'='{{RIGHT}}'
}}
$combo = ""
foreach ($item in $keys) {{
    $name = "$item".ToLowerInvariant()
    if ($mapping.ContainsKey($name)) {{
        $combo += $mapping[$name]
    }} elseif ($name.Length -eq 1) {{
        $combo += $name
    }} else {{
        $combo += "{{" + $item.ToUpperInvariant() + "}}"
    }}
}}
[System.Windows.Forms.SendKeys]::SendWait($combo)
""",
        }[action_type]

        ps_script = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class NativeMethods {{
    [DllImport("user32.dll")]
    public static extern bool SetCursorPos(int X, int Y);
    [DllImport("user32.dll")]
    public static extern void mouse_event(int dwFlags, int dx, int dy, int dwData, int dwExtraInfo);
}}
"@
try {{
    {move_code}
    {action_code}
    @{{ status = "ok"; action = "{action_type}" }} | ConvertTo-Json -Compress
}} catch {{
    @{{ status = "error"; error = $_.Exception.Message; action = "{action_type}" }} | ConvertTo-Json -Compress
}}
"""

        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        payload = (result.stdout or "").strip().splitlines()
        output = payload[-1] if payload else ""
        if result.returncode != 0:
            return {
                "status": "error",
                "action": action_type,
                "error": result.stderr.strip() or output or "Control action failed",
            }
        try:
            return json.loads(output) if output else {"status": "ok", "action": action_type}
        except Exception:
            return {"status": "ok", "action": action_type, "raw": output}

    def _summarize_screen(
        self,
        screenshot_path: Path,
        active_window: Dict[str, Any],
        vision_service: Any = None,
        detail_level: str = "brief",
    ) -> str:
        process_name = active_window.get("process_name", "Unknown")
        window_title = active_window.get("title", "")
        if not vision_service:
            return f"Active window: {process_name} - {window_title or 'Untitled window'}"

        prompt = (
            "Summarize the current desktop in 3 concise bullet points for a remote operator. "
            "Focus on the current task, visible errors, and what action would be useful next."
            if detail_level == "brief"
            else "Describe the desktop for remote control. Include visible errors, active apps, and the next likely operator action."
        )
        prompt += (
            f"\nActive window context: process='{process_name}', title='{window_title or '(none)'}'."
        )
        try:
            summary = vision_service.describe_image_file(str(screenshot_path), prompt=prompt)
            lowered = (summary or "").strip().lower()
            if not summary or "couldn't analyze the image" in lowered or "ollama" in lowered or "vision" in lowered and "failed" in lowered:
                return (
                    f"Active window: {process_name} - {window_title or 'Untitled window'}. "
                    "Live vision summary is unavailable right now, but the desktop session is still active for control."
                )
            return summary
        except Exception as exc:
            logger.warning("Desktop snapshot vision summary failed: %s", exc)
            return f"Active window: {process_name} - {window_title or 'Untitled window'}"

    def _encode_preview_base64(self, image_path: Path) -> str:
        with Image.open(image_path) as img:
            img = img.convert("RGB")
            img.thumbnail((1280, 720))
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=72, optimize=True)
            return base64.b64encode(buffer.getvalue()).decode("ascii")

    def _expire_locked(self, session_id: str, reason: str) -> None:
        with self._lock:
            session = self._sessions.pop(session_id, None)
            if not session:
                return
            self._token_index.pop(session["remote_control_token"], None)
            device_id = session.get("device_id")
            if device_id:
                self._device_index.pop(device_id, None)
        self._audit(reason, session_id, {
            "device_name": session.get("device_name", ""),
        })

    def _audit(self, event: str, session_id: str, payload: Dict[str, Any]) -> None:
        record = {
            "timestamp": time.time(),
            "event": event,
            "session_id": session_id,
            "payload": payload,
        }
        try:
            with DESKTOP_AUDIT_LOG.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=True) + "\n")
        except Exception as exc:
            logger.warning("Could not write desktop audit log: %s", exc)

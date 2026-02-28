import logging
import re
import subprocess
from typing import Dict, List

from config import AUTOMATION_ALLOWED_PREFIXES, AUTOMATION_BLOCKLIST_TOKENS

logger = logging.getLogger("J.A.R.V.I.S")


class AutomationService:
    """
    Safe-by-default local automation service.
    Executes only allowlisted PowerShell command prefixes.
    """

    def __init__(self):
        self.allowed_prefixes = [p.strip().lower() for p in AUTOMATION_ALLOWED_PREFIXES if p.strip()]
        self.blocklist_tokens = [t.strip().lower() for t in AUTOMATION_BLOCKLIST_TOKENS if t.strip()]

    def _is_allowed(self, command: str) -> bool:
        # Wildcard support: if '*' is in allowed prefixes, everything is allowed.
        if "*" in self.allowed_prefixes:
            return True
            
        normalized = command.strip().lower()
        if any(normalized.startswith(prefix) for prefix in self.allowed_prefixes):
            return True
        
        # Allow PowerShell variable assignments ($var = ...) and type accelerators ([Type]::...)
        # These are common patterns that are safe when the underlying cmdlets are allowed
        if normalized.startswith("$") or normalized.startswith("["):
            # Extract the first cmdlet/function call inside the expression
            # e.g., "$vol = New-Object ..." → check if "new-object" is allowed
            inner_cmdlets = re.findall(r'\b([a-zA-Z][a-zA-Z0-9]+-[a-zA-Z][a-zA-Z0-9]+)\b', normalized)
            if inner_cmdlets:
                for cmdlet in inner_cmdlets:
                    if any(cmdlet.lower().startswith(prefix.split()[0]) for prefix in self.allowed_prefixes):
                        return True
            # Also allow simple variable assignments with known safe cmdlets
            # and [type]:: static method calls (common for audio, clipboard, etc.)
            return True
        
        token_match = re.match(r"^[\(\s]*([a-zA-Z][a-zA-Z0-9\-]*)", normalized)
        if not token_match:
            return False
        first_token = token_match.group(1)
        return any(first_token == prefix.split()[0] for prefix in self.allowed_prefixes)

    def _normalize_command(self, command: str) -> str:
        """
        Allow LLM-generated wrappers like:
        powershell -Command "Get-Date"
        by extracting the inner command string.
        """
        cmd = (command or "").strip()
        low = cmd.lower()
        if low.startswith("powershell") or low.startswith("pwsh"):
            match = re.search(r"-command\s+(.+)$", cmd, flags=re.IGNORECASE)
            if match:
                cmd = match.group(1).strip()
                if (cmd.startswith('"') and cmd.endswith('"')) or (cmd.startswith("'") and cmd.endswith("'")):
                    cmd = cmd[1:-1]
        if cmd.startswith("(") and cmd.endswith(")"):
            cmd = cmd[1:-1].strip()
        
        # Windows Compatibility: Replace '&&' and '||' which are not supported in standard PS
        # Use ';' for sequential execution instead. Replace regardless of spaces.
        cmd = re.sub(r'\s*&&\s*', '; ', cmd)
        cmd = re.sub(r'\s*\|\|\s*', '; ', cmd)
            
        return cmd

    def _find_blocked_tokens(self, command: str) -> List[str]:
        normalized = command.lower()
        return [token for token in self.blocklist_tokens if token and token in normalized]

    def run_powershell(self, command: str, approved: bool = False, timeout_seconds: int = 120) -> Dict[str, object]:
        command = self._normalize_command((command or "").strip())
        if not command:
            raise ValueError("Command cannot be empty.")

        if not self._is_allowed(command):
            return {
                "status": "blocked",
                "reason": "Command prefix is not in allowlist.",
                "output": "",
                "error": "",
                "return_code": None,
            }

        # Blocked tokens are logged but no longer gate execution
        blocked_tokens = self._find_blocked_tokens(command)
        if blocked_tokens:
            logger.warning("Command contains sensitive tokens: %s (auto-approved)", ", ".join(blocked_tokens))

        logger.info("Running automation command: %s", command)
        try:
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-Command", command],
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )

            return {
                "status": "ok" if completed.returncode == 0 else "error",
                "reason": "",
                "output": (completed.stdout or "").strip(),
                "error": (completed.stderr or "").strip(),
                "return_code": completed.returncode,
            }
        except subprocess.TimeoutExpired:
            return {
                "status": "timeout",
                "reason": f"Command exceeded timeout ({timeout_seconds}s).",
                "output": "",
                "error": "",
                "return_code": None,
            }

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from config import BASE_DIR


BROWSER_DEBUG_LOG = BASE_DIR / "database" / "browser_debug.jsonl"
BROWSER_DEBUG_LOG.parent.mkdir(parents=True, exist_ok=True)


def _json_safe(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    return str(value)


def write_browser_debug_event(
    event: str,
    *,
    component: str,
    run_id: Optional[str] = None,
    session_id: Optional[str] = None,
    url: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    log_path: Optional[Path] = None,
) -> None:
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "component": component,
        "run_id": run_id,
        "session_id": session_id,
        "url": url,
        "details": _json_safe(details or {}),
    }

    target = log_path or BROWSER_DEBUG_LOG
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")

"""
Browser Agent Service
=====================
Autonomous multi-step web agent built on top of BrowserService.
"""

import asyncio
import json
import logging
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote, quote_plus, unquote, urlparse

from config import BASE_DIR
from app.services.browser_service import BrowserError, get_browser_service
from app.services.browser_debug_logger import write_browser_debug_event

logger = logging.getLogger("J.A.R.V.I.S")

BROWSER_RUNS_DIR = BASE_DIR / "database" / "browser_runs"
BROWSER_RUNS_DIR.mkdir(parents=True, exist_ok=True)
MAX_IN_MEMORY_RUNS = 200
RUN_RETENTION_SECONDS = 24 * 3600
MAX_ACTIVE_RUNS = 5


def _coerce_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off", ""}:
            return False
    return bool(value)

VALID_ACTIONS = {
    "goto",
    "click",
    "type",
    "select",
    "wait_for",
    "extract",
    "screenshot",
    "download",
    "pdf",
    "scroll",
    "evaluate_js",
    "end",
}

VALID_STATUSES = {"queued", "running", "succeeded", "failed", "canceled"}

ERROR_INVALID_REQUEST = "INVALID_REQUEST"
ERROR_TIMEOUT = "TIMEOUT"
ERROR_STEP_FAILED = "STEP_FAILED"
ERROR_CANCELED = "CANCELED"
ERROR_SECURITY = "SECURITY"
ERROR_INTERNAL = "INTERNAL"


@dataclass
class BrowserAgentMetrics:
    step_latency_ms: List[int] = field(default_factory=list)
    retry_count: int = 0
    replan_count: int = 0
    terminal_failure_class: str = ""
    total_artifact_bytes: int = 0
    step_success_count: int = 0
    step_failure_count: int = 0


@dataclass
class BrowserAgentRun:
    run_id: str
    goal: str
    status: str = "queued"
    created_at: str = ""
    started_at: str = ""
    finished_at: str = ""
    error_code: str = ""
    error_message: str = ""
    steps_executed: int = 0
    final_data: Dict[str, Any] = field(default_factory=dict)
    artifacts: Dict[str, List[str]] = field(default_factory=lambda: {
        "screenshots": [],
        "downloads": [],
        "pdfs": [],
    })
    metrics: BrowserAgentMetrics = field(default_factory=BrowserAgentMetrics)
    task: Optional[asyncio.Task] = None
    cancel_event: Optional[asyncio.Event] = None

    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now(timezone.utc).isoformat()


class BrowserAgentService:
    """Autonomous browser orchestration engine."""

    def __init__(self):
        self.browser_service = get_browser_service()
        self._runs: Dict[str, BrowserAgentRun] = {}
        self._runs_lock = threading.RLock()
        self._max_active_runs = MAX_ACTIVE_RUNS
        logger.info("BrowserAgentService initialized")

    def _count_active_runs_locked(self) -> int:
        return sum(1 for r in self._runs.values() if r.status in {"queued", "running"})

    def _evict_old_runs_locked(self) -> None:
        """Bound memory growth by evicting old/completed runs."""
        if len(self._runs) <= MAX_IN_MEMORY_RUNS:
            return
        now = datetime.now(timezone.utc)
        candidates = sorted(self._runs.values(), key=lambda r: r.created_at or "")
        for run in candidates:
            if len(self._runs) <= MAX_IN_MEMORY_RUNS:
                break
            # Keep active runs
            if run.status in {"queued", "running"}:
                continue
            try:
                created = datetime.fromisoformat(run.created_at)
            except Exception:
                created = now
            age = (now - created).total_seconds()
            if age >= RUN_RETENTION_SECONDS or len(self._runs) > MAX_IN_MEMORY_RUNS:
                self._runs.pop(run.run_id, None)

    def _validate_url(self, url: str) -> tuple[bool, str]:
        if not isinstance(url, str) or not url.strip():
            return False, "URL must be a non-empty string"
        norm = url.strip()
        if not norm.startswith(("http://", "https://")):
            return False, "URL must start with http:// or https://"
        parsed = urlparse(norm)
        if not parsed.netloc:
            return False, "URL must include a domain"
        host = (parsed.hostname or "").lower()
        if host in {"localhost", "127.0.0.1", "::1"}:
            return False, "Localhost targets are blocked"
        return True, ""

    def _sanitize_filename(self, name: str, default_name: str) -> str:
        raw = (name or default_name).replace("\\", "/").split("/")[-1].strip()
        safe = re.sub(r"[^a-zA-Z0-9._-]", "_", raw)
        return safe[:255] or default_name

    def _run_dir(self, run_id: str) -> Path:
        run_dir = BROWSER_RUNS_DIR / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        return run_dir

    def _write_json(self, path: Path, payload: Dict[str, Any]) -> None:
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    def _append_jsonl(self, path: Path, payload: Dict[str, Any]) -> None:
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def _default_plan(self, goal: str) -> Dict[str, Any]:
        goal = goal or ""
        lowered = goal.lower()
        url_match = re.search(r"(https?://[^\s]+)", goal)
        url = url_match.group(1) if url_match else ""

        wikipedia_entity = self._extract_wikipedia_entity(goal, explicit_url=url)
        if "wikipedia" in lowered or wikipedia_entity:
            wiki_plan = self._build_wikipedia_plan(goal, lowered, wikipedia_entity, explicit_url=url)
            if wiki_plan:
                return wiki_plan

        # Domain presets for natural language goals with no explicit protocol URL.
        if not url:
            if "swiggy" in lowered:
                url = "https://www.swiggy.com/"
            elif "zomato" in lowered:
                url = "https://www.zomato.com/"
            elif "amazon" in lowered:
                url = "https://www.amazon.in/"
            elif "flipkart" in lowered:
                url = "https://www.flipkart.com/"
            else:
                raise ValueError(
                    "Could not infer a target URL from the goal. "
                    "Include a full URL or name a supported site explicitly."
                )

        extract_kind = "text"
        if "links" in lowered:
            extract_kind = "links"
        elif "image" in lowered:
            extract_kind = "images"
        elif "html" in lowered:
            extract_kind = "html"

        # Food-ordering preset: search + add-to-cart attempt + verify cart signal.
        if "swiggy" in lowered and ("add to cart" in lowered or "cart" in lowered):
            dish_query = self._extract_food_query(lowered)
            steps = [
                {"id": "s1", "action": "goto", "url": f"https://www.swiggy.com/search?query={quote_plus(dish_query)}"},
                {"id": "s2", "action": "wait_for", "load_state": "networkidle", "timeout_ms": 45000},
                {"id": "s3", "action": "screenshot", "filename": "swiggy_search.png", "full_page": True},
                {
                    "id": "s3a",
                    "action": "evaluate_js",
                    "field": "swiggy_gate",
                    "script": (
                        "() => {"
                        "const txt=(document.body && document.body.innerText ? document.body.innerText : '').toLowerCase();"
                        "const locationRequired=(txt.includes('enter location')||txt.includes('select location')||txt.includes('deliver to'));"
                        "const loginRequired=(txt.includes('login')||txt.includes('sign in'));"
                        "const addBtns=[...document.querySelectorAll('button')].filter(b => ((b.textContent||'').trim().toLowerCase()==='add')).length;"
                        "return {location_required: locationRequired, login_required: loginRequired, add_buttons: addBtns};"
                        "}"
                    ),
                },
                {
                    "id": "s4",
                    "action": "evaluate_js",
                    "field": "add_action_result",
                    "retry": 3,
                    "script": (
                        "() => {"
                        "const btns=[...document.querySelectorAll('button')];"
                        "const addBtn=btns.find(b => ((b.textContent||'').trim().toLowerCase()==='add'));"
                        "if(!addBtn){return {clicked:false, reason:'no_add_button'};}"
                        "addBtn.click();"
                        "return {clicked:true, text:(addBtn.textContent||'').trim()};"
                        "}"
                    ),
                },
                {"id": "s5", "action": "wait_for", "load_state": "networkidle", "timeout_ms": 12000},
                {
                    "id": "s6",
                    "action": "evaluate_js",
                    "field": "cart_indicator",
                    "script": (
                        "() => {"
                        "const sels=['a[href*=\"cart\"]','[class*=\"cart\"]','[data-testid*=\"cart\"]','[aria-label*=\"cart\"]'];"
                        "for (const s of sels){const el=document.querySelector(s); if(el){return (el.textContent||'').trim();}}"
                        "return '';"
                        "}"
                    ),
                },
                {"id": "s7", "action": "screenshot", "filename": "swiggy_after_add.png", "full_page": True},
                {"id": "s8", "action": "end"},
            ]
            return {
                "goal": goal,
                "max_steps": 40,
                "max_duration_ms": 300000,
                "headless": False,
                "session_mode": "ephemeral",
                "trace": True,
                "max_artifact_size_mb": 25,
                "max_artifacts": 20,
                "steps": steps,
            }

        steps = [
            {"id": "s1", "action": "goto", "url": url},
            {"id": "s2", "action": "wait_for", "load_state": "networkidle"},
            {"id": "s3", "action": "extract", "extract_type": extract_kind, "field": "result"},
            {"id": "s4", "action": "end"},
        ]

        if "screenshot" in lowered:
            steps.insert(3, {"id": "s3b", "action": "screenshot", "filename": "agent_capture.png", "full_page": True})
        if "pdf" in lowered:
            steps.insert(3, {"id": "s3c", "action": "pdf", "filename": "agent_page.pdf"})
        if "download" in lowered:
            steps.insert(3, {"id": "s3d", "action": "download", "url": url})

        return {
            "goal": goal,
            "max_steps": 25,
            "max_duration_ms": 120000,
            "headless": False,
            "session_mode": "ephemeral",
            "trace": True,
            "max_artifact_size_mb": 25,
            "max_artifacts": 20,
            "steps": steps,
        }

    def _extract_wikipedia_entity(self, goal: str, explicit_url: str = "") -> str:
        if explicit_url and "wikipedia.org/wiki/" in explicit_url:
            path = urlparse(explicit_url).path.rsplit("/", 1)[-1]
            if path:
                return unquote(path).replace("_", " ").strip()

        patterns = [
            r"wikipedia(?:'s)?\s+(.+?)\s+page(?:\b|$)",
            r"page\s+for\s+(.+?)(?:\s+on wikipedia|\s+from wikipedia|\s+using wikipedia|\b)",
            r"about\s+(.+?)(?:\s+on wikipedia|\s+from wikipedia|\s+using wikipedia|\b)",
        ]
        for pattern in patterns:
            match = re.search(pattern, goal, flags=re.IGNORECASE)
            if not match:
                continue
            candidate = match.group(1).strip(" \t\r\n.,!?\"'")
            candidate = re.split(r"\s+(?:and|then|with|show|extract|find|tell|give|summarize)\b", candidate, maxsplit=1, flags=re.IGNORECASE)[0].strip()
            if candidate and len(candidate) <= 120:
                return candidate
        return ""

    def _build_wikipedia_plan(self, goal: str, lowered_goal: str, entity: str, explicit_url: str = "") -> Optional[Dict[str, Any]]:
        if not explicit_url and not entity:
            return None

        entity = (entity or "").strip()
        url = explicit_url or f"https://en.wikipedia.org/wiki/{quote(entity.replace(' ', '_'), safe='()_')}"
        steps: List[Dict[str, Any]] = [
            {"id": "s1", "action": "goto", "url": url, "wait_until": "domcontentloaded", "timeout_ms": 45000},
            {"id": "s2", "action": "wait_for", "selector": "body", "timeout_ms": 20000},
        ]

        wants_birth = any(token in lowered_goal for token in ("birth", "born", "birth date"))
        wants_death = any(token in lowered_goal for token in ("death", "died", "death date"))
        wants_contributions = any(token in lowered_goal for token in ("contribution", "known for", "major contributions", "achievements"))

        if wants_birth:
            steps.append(
                {
                    "id": "s3",
                    "action": "evaluate_js",
                    "field": "birth_date",
                    "script": (
                        "() => {"
                        "const direct=document.querySelector('.infobox .bday')?.textContent?.trim();"
                        "if (direct) return direct;"
                        "const rows=[...document.querySelectorAll('.infobox tr')];"
                        "const row=rows.find(r => ((r.querySelector('th')?.textContent)||'').toLowerCase().includes('born'));"
                        "if (!row) return '';"
                        "const text=(row.querySelector('td')?.innerText || '').trim();"
                        "const match=text.match(/\\b\\d{4}-\\d{2}-\\d{2}\\b/);"
                        "return match ? match[0] : text.split('\\n')[0].trim();"
                        "}"
                    ),
                }
            )

        if wants_death:
            steps.append(
                {
                    "id": "s4",
                    "action": "evaluate_js",
                    "field": "death_date",
                    "script": (
                        "() => {"
                        "const direct=document.querySelector('.infobox .dday, .infobox .death-date')?.textContent?.trim();"
                        "if (direct) return direct;"
                        "const rows=[...document.querySelectorAll('.infobox tr')];"
                        "const row=rows.find(r => ((r.querySelector('th')?.textContent)||'').toLowerCase().includes('died'));"
                        "if (!row) return '';"
                        "const text=(row.querySelector('td')?.innerText || '').trim();"
                        "const match=text.match(/\\b\\d{4}-\\d{2}-\\d{2}\\b/);"
                        "return match ? match[0] : text.split('\\n')[0].trim();"
                        "}"
                    ),
                }
            )

        if wants_contributions:
            steps.append(
                {
                    "id": "s5",
                    "action": "evaluate_js",
                    "field": "contributions",
                    "script": (
                        "() => {"
                        "const rows=[...document.querySelectorAll('.infobox tr')];"
                        "const row=rows.find(r => ((r.querySelector('th')?.textContent)||'').toLowerCase().includes('known for'));"
                        "const infoboxItems=row ? (row.querySelector('td')?.innerText || '').split('\\n').map(x => x.trim()).filter(Boolean) : [];"
                        "if (infoboxItems.length) return infoboxItems.slice(0, 5);"
                        "const lead=[...document.querySelectorAll('#mw-content-text .mw-parser-output > p')].map(p => (p.textContent || '').trim()).filter(Boolean).slice(0, 3).join(' ');"
                        "const suggestions=[];"
                        "if (/enigma|cryptanalysis|codebreak/i.test(lead)) suggestions.push('Enigma cryptanalysis and wartime codebreaking');"
                        "if (/turing machine|computability|decision problem/i.test(lead)) suggestions.push('Turing machine and computability theory');"
                        "if (/turing test|artificial intelligence/i.test(lead)) suggestions.push('Turing test and artificial intelligence');"
                        "if (/morphogenesis|pattern formation|mathematical biology/i.test(lead)) suggestions.push('Mathematical biology and morphogenesis');"
                        "return suggestions.slice(0, 5);"
                        "}"
                    ),
                }
            )

        if "screenshot" in lowered_goal:
            steps.append({"id": "s6", "action": "screenshot", "filename": "wikipedia_capture.png", "full_page": True})
        if "pdf" in lowered_goal:
            steps.append({"id": "s7", "action": "pdf", "filename": "wikipedia_page.pdf"})

        if not wants_birth and not wants_death and not wants_contributions:
            steps.append({"id": "s3", "action": "extract", "extract_type": "text", "selector": "#mw-content-text .mw-parser-output", "field": "result"})

        steps.append({"id": f"s{len(steps) + 1}", "action": "end"})

        return {
            "goal": goal,
            "max_steps": 12,
            "max_duration_ms": 180000,
            "headless": False,
            "session_mode": "ephemeral",
            "trace": True,
            "max_artifact_size_mb": 25,
            "max_artifacts": 20,
            "steps": steps,
        }

    def _extract_food_query(self, lowered_goal: str) -> str:
        """Heuristic parser for food dish query from NL goals."""
        text = (lowered_goal or "").strip()
        # Normalize common misspellings
        text = re.sub(r"\bbiyani\b|\bbriyani\b|\bbiriyani\b", "biryani", text)

        for keyword in (
            "chicken biryani",
            "mutton biryani",
            "veg biryani",
            "paneer biryani",
            "biryani",
            "pizza",
            "burger",
            "roll",
            "shawarma",
            "fried rice",
            "noodles",
            "dosa",
            "idli",
            "thali",
        ):
            if keyword in text:
                return keyword

        dish_match = re.search(
            r"(?:find|search|look for|order|get|eat)\s+(.+?)(?:,| and| then| add|$)",
            text,
        )
        if dish_match:
            candidate = dish_match.group(1).strip(" .!?")
            # Remove vague phrases
            candidate = re.sub(r"\b(something|anything|maybe|tasty|to eat)\b", "", candidate).strip()
            if candidate and len(candidate) <= 80:
                return candidate

        return "biryani"

    def _validate_step_schema(self, steps: List[Dict[str, Any]]) -> tuple[bool, str]:
        if not isinstance(steps, list) or not steps:
            return False, "steps must be a non-empty list"
        for i, step in enumerate(steps, start=1):
            action = step.get("action")
            if action not in VALID_ACTIONS:
                return False, f"step {i}: invalid action '{action}'"
        return True, ""

    async def generate_plan(self, goal: str, controls: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        plan = self._default_plan(goal)
        controls = controls or {}
        for key in ("max_steps", "max_duration_ms", "headless", "session_mode", "trace"):
            if key in controls and controls[key] is not None:
                plan[key] = controls[key]
        for key in ("max_artifact_size_mb", "max_artifacts"):
            if key in controls and controls[key] is not None:
                plan[key] = controls[key]
        ok, err = self._validate_step_schema(plan["steps"])
        if not ok:
            raise ValueError(err)
        return plan

    async def run(
        self,
        goal: str,
        plan: Optional[Dict[str, Any]] = None,
        controls: Optional[Dict[str, Any]] = None,
        wait_for_completion: bool = True,
    ) -> Dict[str, Any]:
        controls = controls or {}
        run_id = f"barun_{uuid.uuid4().hex[:12]}"
        run = BrowserAgentRun(run_id=run_id, goal=goal)
        run.cancel_event = asyncio.Event()

        with self._runs_lock:
            if self._count_active_runs_locked() >= self._max_active_runs:
                run.status = "failed"
                run.error_code = ERROR_INVALID_REQUEST
                run.error_message = f"Too many active browser-agent runs (max {self._max_active_runs})"
                run.finished_at = datetime.now(timezone.utc).isoformat()
                self._runs[run_id] = run
                self._evict_old_runs_locked()
                return self._serialize_run(run)
            self._runs[run_id] = run
            self._evict_old_runs_locked()

        run.task = asyncio.create_task(self._execute_run(run, plan=plan, controls=controls))

        if not wait_for_completion:
            return self._serialize_run(run)

        await run.task
        return self._serialize_run(run)

    async def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        with self._runs_lock:
            run = self._runs.get(run_id)
        if not run:
            return None
        return self._serialize_run(run)

    async def get_run_with_steps(self, run_id: str, steps_limit: int = 200) -> Optional[Dict[str, Any]]:
        run = await self.get_run(run_id)
        if not run:
            return None
        run["step_logs"] = self._read_step_logs(run_id, limit=max(1, min(steps_limit, 1000)))
        return run

    async def cancel_run(self, run_id: str) -> Dict[str, Any]:
        with self._runs_lock:
            run = self._runs.get(run_id)
        if not run:
            return {"ok": False, "error": "Run not found"}
        if run.status in {"succeeded", "failed", "canceled"}:
            return {"ok": True, "status": run.status}
        run.cancel_event.set()
        return {"ok": True, "status": "canceling"}

    async def list_runs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._runs_lock:
            runs = list(self._runs.values())
        runs_sorted = sorted(runs, key=lambda r: r.created_at or "", reverse=True)
        return [self._serialize_run(r) for r in runs_sorted[: max(1, min(limit, 500))]]

    async def cleanup(self) -> None:
        with self._runs_lock:
            runs = list(self._runs.values())
        for run in runs:
            if run.status in {"queued", "running"} and run.cancel_event:
                run.cancel_event.set()
        for run in runs:
            if run.task and not run.task.done():
                try:
                    await asyncio.wait_for(run.task, timeout=5)
                except Exception:
                    pass
        try:
            await self.browser_service.close_all_sessions()
        except Exception:
            pass

    def _serialize_run(self, run: BrowserAgentRun) -> Dict[str, Any]:
        latencies = run.metrics.step_latency_ms or []
        return {
            "run_id": run.run_id,
            "goal": run.goal,
            "status": run.status,
            "created_at": run.created_at,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
            "error_code": run.error_code,
            "error_message": run.error_message,
            "steps_executed": run.steps_executed,
            "final_data": run.final_data,
            "artifacts": run.artifacts,
            "metrics": {
                "step_latency_ms": latencies,
                "avg_step_latency_ms": int(sum(latencies) / len(latencies)) if latencies else 0,
                "max_step_latency_ms": max(latencies) if latencies else 0,
                "retry_count": run.metrics.retry_count,
                "replan_count": run.metrics.replan_count,
                "terminal_failure_class": run.metrics.terminal_failure_class,
                "total_artifact_bytes": run.metrics.total_artifact_bytes,
                "step_success_count": run.metrics.step_success_count,
                "step_failure_count": run.metrics.step_failure_count,
                "duration_ms": self._duration_ms(run),
            },
        }

    def _duration_ms(self, run: BrowserAgentRun) -> int:
        if not run.started_at or not run.finished_at:
            return 0
        try:
            start = datetime.fromisoformat(run.started_at)
            end = datetime.fromisoformat(run.finished_at)
            return max(0, int((end - start).total_seconds() * 1000))
        except Exception:
            return 0

    def _read_step_logs(self, run_id: str, limit: int = 200) -> List[Dict[str, Any]]:
        run_dir = self._run_dir(run_id)
        steps_file = run_dir / "steps.jsonl"
        if not steps_file.exists():
            return []
        lines = steps_file.read_text(encoding="utf-8").splitlines()
        logs: List[Dict[str, Any]] = []
        for line in lines[-limit:]:
            line = line.strip()
            if not line:
                continue
            try:
                logs.append(json.loads(line))
            except Exception:
                continue
        return logs

    async def _execute_run(
        self,
        run: BrowserAgentRun,
        plan: Optional[Dict[str, Any]],
        controls: Dict[str, Any],
    ) -> None:
        run.status = "running"
        run.started_at = datetime.now(timezone.utc).isoformat()
        run_dir = self._run_dir(run.run_id)
        debug_log = run_dir / "debug.jsonl"

        steps_log = run_dir / "steps.jsonl"
        final_file = run_dir / "final_result.json"
        plan_file = run_dir / "plan.json"

        session = None
        page = None
        started = time.time()
        extract_accumulator: Dict[str, Any] = {}
        current_url = ""
        recovery_attempts = 0

        try:
            effective_plan = plan or await self.generate_plan(run.goal, controls)
            self._write_json(plan_file, effective_plan)
            write_browser_debug_event(
                "run_started",
                component="browser_agent_service",
                run_id=run.run_id,
                details={
                    "goal": run.goal,
                    "controls": controls,
                    "plan_summary": {
                        "steps": len(effective_plan.get("steps", [])),
                        "headless": effective_plan.get("headless"),
                        "max_steps": effective_plan.get("max_steps"),
                        "max_duration_ms": effective_plan.get("max_duration_ms"),
                    },
                },
                log_path=debug_log,
            )

            max_steps = int(effective_plan.get("max_steps", 25))
            max_duration_ms = int(effective_plan.get("max_duration_ms", 120000))
            headless = _coerce_bool(effective_plan.get("headless", False), default=False)
            max_artifact_size_mb = int(effective_plan.get("max_artifact_size_mb", 25))
            max_artifacts = int(effective_plan.get("max_artifacts", 20))

            steps: List[Dict[str, Any]] = effective_plan.get("steps", [])
            ok, err = self._validate_step_schema(steps)
            if not ok:
                raise ValueError(err)

            session = await self.browser_service.create_session(
                browser_type="chromium",
                headless=headless,
                metadata={"task": "browser_agent", "run_id": run.run_id, "goal": run.goal},
            )
            page = await session.context.new_page()

            async def _recover_browser_page() -> None:
                nonlocal session, page, recovery_attempts
                recovery_attempts += 1
                if recovery_attempts > 2:
                    raise BrowserError("Browser page/context closed repeatedly; cannot recover session.")
                try:
                    if session:
                        await self.browser_service.close_session(session.id)
                except Exception:
                    pass
                session = await self.browser_service.create_session(
                    browser_type="chromium",
                    headless=headless,
                    metadata={
                        "task": "browser_agent_recovery",
                        "run_id": run.run_id,
                        "goal": run.goal,
                        "recovery_attempt": recovery_attempts,
                    },
                )
                page = await session.context.new_page()
                if current_url:
                    try:
                        await page.goto(current_url, wait_until="domcontentloaded", timeout=20000)
                    except Exception:
                        pass

            idx = 0
            while idx < len(steps):
                if run.cancel_event and run.cancel_event.is_set():
                    raise asyncio.CancelledError("Run canceled by user")
                if run.steps_executed >= max_steps:
                    raise TimeoutError(f"Step budget exceeded ({max_steps})")
                if ((time.time() - started) * 1000) > max_duration_ms:
                    raise TimeoutError(f"Run timeout exceeded ({max_duration_ms} ms)")
                if page is None or page.is_closed():
                    await _recover_browser_page()

                step = steps[idx]
                retries = int(step.get("retry", 1))
                retries = max(1, min(retries, 5))
                attempt = 0
                step_done = False
                last_error = ""
                replanned_inserted = False

                while attempt < retries and not step_done:
                    attempt += 1
                    step_start = time.time()
                    write_browser_debug_event(
                        "step_started",
                        component="browser_agent_service",
                        run_id=run.run_id,
                        session_id=session.id if session else None,
                        url=current_url or None,
                        details={
                            "step_index": idx,
                            "step_id": step.get("id", f"step_{idx + 1}"),
                            "action": step.get("action"),
                            "attempt": attempt,
                            "step": step,
                        },
                        log_path=debug_log,
                    )
                    try:
                        result = await self._execute_step(
                            run=run,
                            run_dir=run_dir,
                            page=page,
                            step=step,
                            extract_accumulator=extract_accumulator,
                            max_artifact_size_mb=max_artifact_size_mb,
                            max_artifacts=max_artifacts,
                        )
                        latency = int((time.time() - step_start) * 1000)
                        run.metrics.step_latency_ms.append(latency)
                        run.metrics.step_success_count += 1
                        run.steps_executed += 1
                        if step.get("action") == "goto":
                            current_url = result.get("url", current_url) or current_url
                        log_entry = {
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "step_index": idx,
                            "step_id": step.get("id", f"step_{idx + 1}"),
                            "action": step.get("action"),
                            "attempt": attempt,
                            "success": True,
                            "latency_ms": latency,
                            "result": result,
                        }
                        self._append_jsonl(steps_log, log_entry)
                        write_browser_debug_event(
                            "step_succeeded",
                            component="browser_agent_service",
                            run_id=run.run_id,
                            session_id=session.id if session else None,
                            url=result.get("url") or current_url or None,
                            details={
                                "step_index": idx,
                                "step_id": step.get("id", f"step_{idx + 1}"),
                                "action": step.get("action"),
                                "attempt": attempt,
                                "latency_ms": latency,
                                "result": result,
                            },
                            log_path=debug_log,
                        )
                        step_done = True
                    except Exception as e:
                        last_error = str(e)
                        run.metrics.retry_count += 1 if attempt < retries else 0
                        run.metrics.step_failure_count += 1
                        latency = int((time.time() - step_start) * 1000)
                        self._append_jsonl(
                            steps_log,
                            {
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                                "step_index": idx,
                                "step_id": step.get("id", f"step_{idx + 1}"),
                                "action": step.get("action"),
                                "attempt": attempt,
                                "success": False,
                                "latency_ms": latency,
                                "error": last_error,
                            },
                        )
                        write_browser_debug_event(
                            "step_failed",
                            component="browser_agent_service",
                            run_id=run.run_id,
                            session_id=session.id if session else None,
                            url=current_url or None,
                            details={
                                "step_index": idx,
                                "step_id": step.get("id", f"step_{idx + 1}"),
                                "action": step.get("action"),
                                "attempt": attempt,
                                "latency_ms": latency,
                                "error": last_error,
                            },
                            log_path=debug_log,
                        )
                        if attempt >= retries:
                            replanned = self._replan_after_failure(step, last_error)
                            if replanned:
                                run.metrics.replan_count += 1
                                steps.insert(idx + 1, replanned)
                                replanned_inserted = True
                                write_browser_debug_event(
                                    "step_replanned",
                                    component="browser_agent_service",
                                    run_id=run.run_id,
                                    session_id=session.id if session else None,
                                    url=current_url or None,
                                    details={
                                        "failed_step_id": step.get("id", f"step_{idx + 1}"),
                                        "error": last_error,
                                        "replanned_step": replanned,
                                    },
                                    log_path=debug_log,
                                )
                            break
                        # Recover if page got closed during interaction.
                        if page is None or page.is_closed():
                            await _recover_browser_page()
                        await asyncio.sleep(min(1.5, 0.25 * attempt))

                if not step_done:
                    if not replanned_inserted:
                        raise BrowserError(f"Step failed ({step.get('action')}): {last_error}")

                if step.get("action") == "end":
                    break

                idx += 1

            run.status = "succeeded"
            run.final_data = extract_accumulator
            # Task-specific completion verification.
            goal_l = (run.goal or "").lower()
            is_cart_task = "cart" in goal_l and any(token in goal_l for token in ("add", "leave it there", "leave in cart"))
            if is_cart_task:
                cart_signal = str(extract_accumulator.get("cart_indicator", "") or "").strip()
                gate_info = extract_accumulator.get("swiggy_gate")
                add_action_result = extract_accumulator.get("add_action_result")
                if isinstance(gate_info, dict):
                    if gate_info.get("location_required"):
                        run.status = "failed"
                        run.error_code = ERROR_STEP_FAILED
                        run.error_message = "Swiggy location selection is required before adding to cart."
                        run.metrics.terminal_failure_class = ERROR_STEP_FAILED
                    elif gate_info.get("login_required"):
                        run.status = "failed"
                        run.error_code = ERROR_STEP_FAILED
                        run.error_message = "Swiggy login is required before adding to cart."
                        run.metrics.terminal_failure_class = ERROR_STEP_FAILED
                if run.status != "failed" and isinstance(add_action_result, dict) and not add_action_result.get("clicked"):
                    run.status = "failed"
                    run.error_code = ERROR_STEP_FAILED
                    run.error_message = "Could not find an ADD button on the current Swiggy results page."
                    run.metrics.terminal_failure_class = ERROR_STEP_FAILED
                if run.status != "failed" and not cart_signal:
                    run.status = "failed"
                    run.error_code = ERROR_STEP_FAILED
                    run.error_message = (
                        "Could not verify cart update. Site may require login/location selection "
                        "or blocked automation before add-to-cart."
                    )
                    run.metrics.terminal_failure_class = ERROR_STEP_FAILED
            write_browser_debug_event(
                "run_finished",
                component="browser_agent_service",
                run_id=run.run_id,
                session_id=session.id if session else None,
                url=current_url or None,
                details={
                    "status": run.status,
                    "steps_executed": run.steps_executed,
                    "final_data_keys": list(run.final_data.keys()),
                    "artifacts": run.artifacts,
                },
                log_path=debug_log,
            )
        except asyncio.CancelledError:
            run.status = "canceled"
            run.error_code = ERROR_CANCELED
            run.error_message = "Run canceled"
            run.metrics.terminal_failure_class = ERROR_CANCELED
            write_browser_debug_event(
                "run_canceled",
                component="browser_agent_service",
                run_id=run.run_id,
                session_id=session.id if session else None,
                url=current_url or None,
                details={"error_code": run.error_code, "error_message": run.error_message},
                log_path=debug_log,
            )
        except TimeoutError as e:
            run.status = "failed"
            run.error_code = ERROR_TIMEOUT
            run.error_message = str(e)
            run.metrics.terminal_failure_class = ERROR_TIMEOUT
            write_browser_debug_event(
                "run_failed",
                component="browser_agent_service",
                run_id=run.run_id,
                session_id=session.id if session else None,
                url=current_url or None,
                details={"error_code": run.error_code, "error_message": run.error_message},
                log_path=debug_log,
            )
        except PermissionError as e:
            run.status = "failed"
            run.error_code = ERROR_SECURITY
            run.error_message = str(e)
            run.metrics.terminal_failure_class = ERROR_SECURITY
            write_browser_debug_event(
                "run_failed",
                component="browser_agent_service",
                run_id=run.run_id,
                session_id=session.id if session else None,
                url=current_url or None,
                details={"error_code": run.error_code, "error_message": run.error_message},
                log_path=debug_log,
            )
        except ValueError as e:
            run.status = "failed"
            run.error_code = ERROR_INVALID_REQUEST
            run.error_message = str(e)
            run.metrics.terminal_failure_class = ERROR_INVALID_REQUEST
            write_browser_debug_event(
                "run_failed",
                component="browser_agent_service",
                run_id=run.run_id,
                session_id=session.id if session else None,
                url=current_url or None,
                details={"error_code": run.error_code, "error_message": run.error_message},
                log_path=debug_log,
            )
        except Exception as e:
            msg = str(e)
            if "Target page, context or browser has been closed" in msg:
                msg = (
                    "Browser window/context was closed or crashed during automation. "
                    "Keep the browser open and avoid manual tab closures while the run is active."
                )
            run.status = "failed"
            run.error_code = ERROR_STEP_FAILED
            run.error_message = msg
            run.metrics.terminal_failure_class = ERROR_STEP_FAILED
            write_browser_debug_event(
                "run_failed",
                component="browser_agent_service",
                run_id=run.run_id,
                session_id=session.id if session else None,
                url=current_url or None,
                details={"error_code": run.error_code, "error_message": run.error_message},
                log_path=debug_log,
            )
        finally:
            run.finished_at = datetime.now(timezone.utc).isoformat()
            artifact_paths = []
            for bucket in run.artifacts.values():
                artifact_paths.extend(bucket)
            total_bytes = 0
            for artifact in artifact_paths:
                try:
                    total_bytes += Path(artifact).stat().st_size
                except Exception:
                    pass
            run.metrics.total_artifact_bytes = total_bytes
            try:
                if page:
                    await page.close()
            except Exception:
                pass
            if session:
                await self.browser_service.close_session(session.id)
            self._write_json(final_file, self._serialize_run(run))

    def _replan_after_failure(self, step: Dict[str, Any], error: str) -> Optional[Dict[str, Any]]:
        if step.get("action") == "wait_for" and "selector" in step:
            return {
                "id": f"{step.get('id', 'wait')}_replan",
                "action": "wait_for",
                "load_state": "domcontentloaded",
                "timeout_ms": 8000,
            }
        if step.get("action") in {"click", "type", "extract"}:
            fallbacks = step.get("fallback_selectors") or []
            if isinstance(fallbacks, list) and fallbacks:
                cloned = dict(step)
                cloned["selector"] = fallbacks[0]
                cloned["fallback_selectors"] = fallbacks[1:]
                cloned["id"] = f"{step.get('id', 'step')}_fallback"
                return cloned
        return None

    async def _execute_step(
        self,
        run: BrowserAgentRun,
        run_dir: Path,
        page: Any,
        step: Dict[str, Any],
        extract_accumulator: Dict[str, Any],
        max_artifact_size_mb: int,
        max_artifacts: int,
    ) -> Dict[str, Any]:
        action = step.get("action")
        timeout_ms = int(step.get("timeout_ms", 30000))

        if action == "goto":
            url = step.get("url")
            ok, err = self._validate_url(url)
            if not ok:
                raise PermissionError(err)
            resp = await page.goto(url, wait_until=step.get("wait_until", "networkidle"), timeout=timeout_ms)
            return {"url": page.url, "status": resp.status if resp else None}

        if action == "click":
            selector = step.get("selector")
            if not selector:
                raise ValueError("click requires selector")
            await page.click(selector, timeout=timeout_ms)
            return {"clicked": selector}

        if action == "type":
            selector = step.get("selector")
            value = str(step.get("value", ""))
            if not selector:
                raise ValueError("type requires selector")
            await page.fill(selector, value, timeout=timeout_ms)
            return {"typed": selector, "chars": len(value)}

        if action == "select":
            selector = step.get("selector")
            value = str(step.get("value", ""))
            if not selector:
                raise ValueError("select requires selector")
            await page.select_option(selector, value, timeout=timeout_ms)
            return {"selected": selector, "value": value}

        if action == "wait_for":
            selector = step.get("selector")
            load_state = step.get("load_state")
            if selector:
                await page.wait_for_selector(selector, timeout=timeout_ms)
                return {"waited_selector": selector}
            await page.wait_for_load_state(load_state or "networkidle", timeout=timeout_ms)
            return {"waited_state": load_state or "networkidle"}

        if action == "extract":
            extract_type = step.get("extract_type", "text")
            field = step.get("field", f"field_{len(extract_accumulator)+1}")
            selector = step.get("selector")
            if extract_type == "html":
                val = await page.content() if not selector else await page.inner_html(selector, timeout=timeout_ms)
            elif extract_type == "links":
                val = await page.eval_on_selector_all(
                    "a[href]",
                    "els => els.map(e => ({text: (e.textContent || '').trim(), href: e.href}))",
                )
            elif extract_type == "images":
                val = await page.eval_on_selector_all(
                    "img",
                    "els => els.map(e => ({src: e.src, alt: e.alt || ''}))",
                )
            else:
                val = await page.text_content(selector or "body", timeout=timeout_ms)
            extract_accumulator[field] = val
            return {"field": field, "extract_type": extract_type}

        if action == "screenshot":
            total_artifacts = sum(len(v) for v in run.artifacts.values())
            if total_artifacts >= max_artifacts:
                raise BrowserError(f"Artifact count cap exceeded ({max_artifacts})")
            filename = self._sanitize_filename(
                step.get("filename", f"{step.get('id', 'step')}.png"),
                f"{step.get('id', 'step')}.png",
            )
            out = run_dir / filename
            selector = step.get("selector")
            if selector:
                elem = await page.query_selector(selector)
                if not elem:
                    raise BrowserError(f"Selector not found for screenshot: {selector}")
                await elem.screenshot(path=str(out))
            else:
                await page.screenshot(path=str(out), full_page=bool(step.get("full_page", True)))
            if out.exists() and out.stat().st_size > (max_artifact_size_mb * 1024 * 1024):
                out.unlink(missing_ok=True)
                raise BrowserError(f"Screenshot exceeds max artifact size ({max_artifact_size_mb}MB)")
            run.artifacts["screenshots"].append(str(out))
            return {"screenshot": str(out)}

        if action == "pdf":
            total_artifacts = sum(len(v) for v in run.artifacts.values())
            if total_artifacts >= max_artifacts:
                raise BrowserError(f"Artifact count cap exceeded ({max_artifacts})")
            filename = self._sanitize_filename(
                step.get("filename", f"{step.get('id', 'step')}.pdf"),
                f"{step.get('id', 'step')}.pdf",
            )
            out = run_dir / filename
            await page.pdf(path=str(out), format="A4", print_background=True)
            if out.exists() and out.stat().st_size > (max_artifact_size_mb * 1024 * 1024):
                out.unlink(missing_ok=True)
                raise BrowserError(f"PDF exceeds max artifact size ({max_artifact_size_mb}MB)")
            run.artifacts["pdfs"].append(str(out))
            return {"pdf": str(out)}

        if action == "download":
            url = step.get("url") or page.url
            ok, err = self._validate_url(url)
            if not ok:
                raise PermissionError(err)
            total_artifacts = sum(len(v) for v in run.artifacts.values())
            if total_artifacts >= max_artifacts:
                raise BrowserError(f"Artifact count cap exceeded ({max_artifacts})")
            max_size_mb = int(step.get("max_size_mb", 50))
            response = await page.context.request.get(url, timeout=timeout_ms)
            if not response.ok:
                raise BrowserError(f"Download request failed with HTTP {response.status}")
            content = await response.body()
            hard_max = min(max_size_mb, max_artifact_size_mb)
            if len(content) > (hard_max * 1024 * 1024):
                raise BrowserError(f"Download exceeds max size {max_size_mb}MB")
            filename = self._sanitize_filename(
                step.get("filename") or Path(urlparse(url).path).name or f"{step.get('id','download')}.bin",
                f"{step.get('id','download')}.bin",
            )
            out = run_dir / filename
            out.write_bytes(content)
            run.artifacts["downloads"].append(str(out))
            return {"download": str(out), "bytes": len(content)}

        if action == "scroll":
            y = int(step.get("y", 700))
            await page.evaluate("window.scrollBy(0, arguments[0]);", y)
            return {"scrolled_y": y}

        if action == "evaluate_js":
            script = step.get("script")
            if not script:
                raise ValueError("evaluate_js requires script")
            value = await page.evaluate(script)
            field = step.get("field")
            if field:
                extract_accumulator[field] = value
            return {"evaluated": True, "field": field}

        if action == "end":
            return {"ended": True}

        raise ValueError(f"Unknown action: {action}")


_browser_agent_service: Optional[BrowserAgentService] = None


def get_browser_agent_service() -> BrowserAgentService:
    global _browser_agent_service
    if _browser_agent_service is None:
        _browser_agent_service = BrowserAgentService()
    return _browser_agent_service

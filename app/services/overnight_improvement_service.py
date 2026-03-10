"""
Overnight self-improvement service for repo maintenance and memory consolidation.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config import BASE_DIR
from app.services.code_review_service import CodeReviewService
from app.services.codebase_service import CodebaseService
from app.services.context_awareness_service import ContextAwarenessService
from app.services.morning_report_service import MorningReportService
from app.services.nim_service import NIMService
from app.services.self_learning_service import SelfLearningService
from app.services.telegram_service import TelegramService
from app.services.testing_service import TestingService

logger = logging.getLogger("J.A.R.V.I.S")


class OvernightImprovementService:
    """Run an adaptive quiet-hours overnight maintenance loop for the current repo."""

    RUNS_DIR = BASE_DIR / "database" / "overnight_runs"
    STATE_FILE = RUNS_DIR / "state.json"
    DEFAULT_QUIET_HOURS = {"start": 23, "end": 7, "source": "default"}
    LOOP_INTERVAL_SECONDS = 900
    MAX_ACTIONS = 2
    MAX_CHANGED_FILES = 3
    BLOCKED_PATHS = {
        ".env",
        "config.py",
        "requirements.txt",
    }
    BLOCKED_DIR_PARTS = {"database", ".git", ".venv", "__pycache__"}
    ALLOWED_EXTENSIONS = {".py", ".md", ".txt", ".json", ".yaml", ".yml"}

    def __init__(
        self,
        codebase_service: CodebaseService,
        code_review_service: CodeReviewService,
        testing_service: TestingService,
        self_learning_service: Optional[SelfLearningService] = None,
        context_awareness_service: Optional[ContextAwarenessService] = None,
        nim_service: Optional[NIMService] = None,
        groq_service: Optional[Any] = None,
        telegram_service: Optional[TelegramService] = None,
        morning_report_service: Optional[MorningReportService] = None,
        graph_service: Optional[Any] = None,
        repo_path: Optional[str] = None,
    ) -> None:
        self.codebase_service = codebase_service
        self.code_review_service = code_review_service
        self.testing_service = testing_service
        self.self_learning_service = self_learning_service
        self.context_awareness_service = context_awareness_service
        self.nim_service = nim_service
        self.groq_service = groq_service
        self.telegram_service = telegram_service
        self.morning_report_service = morning_report_service
        self.graph_service = graph_service
        self.repo_path = Path(repo_path or BASE_DIR).resolve()

        self.RUNS_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._current_run_id: Optional[str] = None
        self._current_status = "idle"
        self._state = self._load_state()

    def start(self) -> None:
        """Start the overnight scheduler daemon."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._loop,
            daemon=True,
            name="overnight-improvement",
        )
        self._thread.start()
        logger.info("OvernightImprovementService started")

    def stop(self) -> None:
        """Stop the overnight scheduler daemon."""
        self._running = False

    def trigger_now(self, reason: str = "manual") -> Dict[str, Any]:
        """Run the overnight improvement loop immediately."""
        return self._run_cycle(reason=reason, forced=True)

    def get_status(self) -> Dict[str, Any]:
        """Return scheduler state and quiet-hours details."""
        quiet_hours = self._infer_quiet_hours()
        return {
            "running": self._running,
            "repo_path": str(self.repo_path),
            "current_status": self._current_status,
            "current_run_id": self._current_run_id,
            "quiet_hours": quiet_hours,
            "last_run_id": self._state.get("last_run_id"),
            "last_run_at": self._state.get("last_run_at"),
            "last_window_key": self._state.get("last_window_key"),
        }

    def get_history(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Return prior overnight runs sorted newest first."""
        history: List[Dict[str, Any]] = []
        for path in self.RUNS_DIR.glob("*/report.json"):
            try:
                history.append(json.loads(path.read_text(encoding="utf-8")))
            except Exception as exc:
                logger.warning("Failed to read overnight run %s: %s", path, exc)
        history.sort(key=lambda item: item.get("started_at", ""), reverse=True)
        return history[:limit]

    def get_report(self, run_id: str) -> Dict[str, Any]:
        """Return one persisted overnight report."""
        report_path = self.RUNS_DIR / run_id / "report.json"
        if not report_path.exists():
            raise FileNotFoundError(f"Overnight run not found: {run_id}")
        return json.loads(report_path.read_text(encoding="utf-8"))

    def _loop(self) -> None:
        time.sleep(45)
        while self._running:
            try:
                quiet_hours = self._infer_quiet_hours()
                if self._in_quiet_hours(quiet_hours):
                    self._run_cycle(reason="scheduled", forced=False)
            except Exception as exc:
                logger.warning("Overnight improvement scheduler error: %s", exc)

            for _ in range(self.LOOP_INTERVAL_SECONDS // 15):
                if not self._running:
                    return
                time.sleep(15)

    def _run_cycle(self, reason: str, forced: bool) -> Dict[str, Any]:
        if not self._lock.acquire(blocking=False):
            return {"status": "busy", "message": "An overnight run is already in progress."}

        try:
            quiet_hours = self._infer_quiet_hours()
            window_key = self._window_key(quiet_hours)
            if not forced and self._state.get("last_window_key") == window_key:
                return {
                    "status": "skipped",
                    "message": "An overnight run already completed in this quiet-hours window.",
                    "window_key": window_key,
                }

            run_id = self._make_run_id()
            run_dir = self.RUNS_DIR / run_id
            run_dir.mkdir(parents=True, exist_ok=True)
            self._current_run_id = run_id
            self._current_status = "running"
            started_at = datetime.now(timezone.utc).isoformat()

            self._send_telegram(
                f"<b>Overnight Improvement Started</b>\nRun: <code>{run_id}</code>\nReason: {reason}\nRepo: <code>{self.repo_path}</code>"
            )

            report: Dict[str, Any] = {
                "run_id": run_id,
                "repo_path": str(self.repo_path),
                "started_at": started_at,
                "reason": reason,
                "forced": forced,
                "quiet_hours": quiet_hours,
                "repo_state": self._get_repo_state(),
            }

            report["code_index"] = self.codebase_service.index_codebase(str(self.repo_path))
            if self.graph_service and hasattr(self.graph_service, "index_codebase"):
                try:
                    self.graph_service.index_codebase(self.repo_path)
                    report["graph_indexed"] = True
                except Exception as exc:
                    report["graph_indexed"] = False
                    report["graph_error"] = str(exc)

            report["memory_consolidation"] = self._consolidate_memory()
            baseline_validation = self.testing_service.run_tests(str(self.repo_path))
            report["baseline_validation"] = baseline_validation

            review_report = self.code_review_service.review_diff(str(self.repo_path))
            report["review"] = {
                "files_reviewed": review_report.get("files_reviewed", 0),
                "overall_score": review_report.get("overall_score", 0.0),
                "security_warnings": review_report.get("security_warnings", []),
                "per_file": review_report.get("per_file", [])[:5],
            }

            plan = self._build_improvement_plan(report)
            report["plan"] = plan
            auto_apply_allowed = not report["repo_state"].get("dirty", False)
            report["auto_apply_allowed"] = auto_apply_allowed
            if not auto_apply_allowed:
                report["plan"]["actions"] = []
                report["plan"]["summary"] = (
                    report["plan"].get("summary", "") + " Auto-apply disabled because the repository is already dirty."
                ).strip()
            backups, applied_changes = self._apply_actions(plan if auto_apply_allowed else {"actions": []}, run_dir)
            report["applied_changes"] = applied_changes

            validation_after = None
            reverted = False
            if applied_changes:
                compile_validation = self._validate_python_files(applied_changes)
                report["compile_validation"] = compile_validation
                validation_after = self.testing_service.run_tests(str(self.repo_path))
                report["validation_after"] = validation_after
                if not self._validation_improved(baseline_validation, validation_after, compile_validation):
                    self._restore_backups(backups)
                    reverted = True
                    report["reverted"] = True
                    report["revert_reason"] = "Validation worsened after auto-applied changes."
                    report["validation_after_revert"] = self.testing_service.run_tests(str(self.repo_path))
                else:
                    report["reverted"] = False
                    self.codebase_service.index_codebase(str(self.repo_path))
            else:
                report["reverted"] = False

            report["summary"] = self._build_run_summary(report, reverted=reverted)
            report["completed_at"] = datetime.now(timezone.utc).isoformat()
            report["status"] = "reverted" if reverted else "completed"

            self._write_report(run_dir, report)
            self._state.update({
                "last_run_id": run_id,
                "last_run_at": report["completed_at"],
                "last_window_key": window_key,
            })
            self._save_state()
            self._current_status = "idle"
            self._current_run_id = None
            self._send_telegram(self._format_telegram_summary(report))
            return report
        except Exception as exc:
            logger.error("Overnight improvement run failed: %s", exc, exc_info=True)
            failed_report = {
                "run_id": self._current_run_id or self._make_run_id(),
                "repo_path": str(self.repo_path),
                "started_at": datetime.now(timezone.utc).isoformat(),
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "reason": reason,
                "forced": forced,
                "status": "failed",
                "error": str(exc),
            }
            failed_dir = self.RUNS_DIR / failed_report["run_id"]
            failed_dir.mkdir(parents=True, exist_ok=True)
            self._write_report(failed_dir, failed_report)
            self._send_telegram(
                f"<b>Overnight Improvement Failed</b>\nRun: <code>{failed_report['run_id']}</code>\nError: {str(exc)[:500]}"
            )
            return failed_report
        finally:
            self._current_status = "idle"
            self._current_run_id = None
            self._lock.release()

    def _consolidate_memory(self) -> Dict[str, Any]:
        summary = {
            "performed": False,
            "learning_summary": {},
            "vector_rebuilt": False,
        }
        if not self.self_learning_service:
            return summary

        summary["performed"] = True
        summary["learning_summary"] = self.self_learning_service.get_learning_summary()
        recent = self.self_learning_service.get_recent_learnings(limit=25)
        duplicates = 0
        seen = set()
        for item in recent:
            key = (item.get("category", ""), item.get("fact", "").strip().lower())
            if key in seen:
                duplicates += 1
            seen.add(key)
        summary["recent_entries"] = recent[-10:]
        summary["duplicate_candidates"] = duplicates
        summary["vector_rebuilt"] = self.self_learning_service.rebuild_vector_store_if_needed()
        return summary

    def _build_improvement_plan(self, report: Dict[str, Any]) -> Dict[str, Any]:
        baseline = report.get("baseline_validation", {})
        review = report.get("review", {})
        review_text = json.dumps(review, indent=2)[:6000]
        failures = ""
        if baseline.get("failed", 0):
            run = self.testing_service.get_test_history()
            if run:
                latest = run[0]
                failures = self._read_text(latest.get("stderr_path"))[:4000]

        prompt = (
            "Return only JSON with keys summary and actions.\n"
            "actions must be an array of at most 2 objects with keys file_path, goal, reason.\n"
            "Choose only safe, focused fixes inside the current repository. Avoid config, secrets, or dependency files.\n"
            f"Repository: {self.repo_path}\n"
            f"Baseline test status: {baseline.get('status')} failed={baseline.get('failed', 0)} passed={baseline.get('passed', 0)}\n"
            f"Code review summary:\n{review_text}\n\n"
            f"Recent failing stderr:\n{failures[:2500]}"
        )
        parsed = self._llm_json(
            [
                {"role": "system", "content": "You are a cautious overnight coding planner. Return compact JSON only."},
                {"role": "user", "content": prompt},
            ],
            use_reasoning=True,
            max_tokens=900,
        )
        if parsed.get("actions"):
            parsed["actions"] = self._normalize_actions(parsed.get("actions"))
            return parsed

        actions: List[Dict[str, str]] = []
        if baseline.get("failed", 0):
            related = self.codebase_service.query_codebase(failures or "test failure", top_k=2)
            for item in related:
                file_path = item.get("file_path")
                if file_path:
                    actions.append({
                        "file_path": file_path,
                        "goal": "Fix the behavior most likely causing the current failing tests.",
                        "reason": "Selected from semantic search on failing test output.",
                    })
                    break
        for item in review.get("per_file", []):
            file_path = item.get("file_path")
            if file_path:
                actions.append({
                    "file_path": str(self.repo_path / file_path) if not Path(file_path).is_absolute() else file_path,
                    "goal": "Apply a small safe improvement based on overnight code review findings.",
                    "reason": "; ".join(item.get("security_issues", [])[:1] + item.get("suggestions", [])[:1]) or "Code review finding",
                })
            if len(actions) >= self.MAX_ACTIONS:
                break

        normalized = self._normalize_actions(actions)
        return {
            "summary": "Fallback overnight plan generated from current test and review state.",
            "actions": normalized,
        }

    def _normalize_actions(self, actions: Any) -> List[Dict[str, str]]:
        normalized: List[Dict[str, str]] = []
        if not isinstance(actions, list):
            return normalized
        for raw in actions:
            if not isinstance(raw, dict):
                continue
            file_path = str(raw.get("file_path", "")).strip()
            goal = str(raw.get("goal", "")).strip()
            reason = str(raw.get("reason", "")).strip()
            if not file_path or not goal:
                continue
            resolved = Path(file_path)
            if not resolved.is_absolute():
                resolved = (self.repo_path / file_path).resolve()
            if not self._is_safe_target(resolved):
                continue
            normalized.append({
                "file_path": str(resolved),
                "goal": goal,
                "reason": reason or "Overnight improvement candidate",
            })
            if len(normalized) >= self.MAX_ACTIONS:
                break
        return normalized

    def _apply_actions(self, plan: Dict[str, Any], run_dir: Path) -> Tuple[Dict[Path, str], List[Dict[str, Any]]]:
        backups: Dict[Path, str] = {}
        applied: List[Dict[str, Any]] = []
        actions = plan.get("actions", [])

        for action in actions[: self.MAX_ACTIONS]:
            file_path = Path(action["file_path"]).resolve()
            if not file_path.exists() or not file_path.is_file():
                continue
            if not self._is_safe_target(file_path):
                continue

            original = file_path.read_text(encoding="utf-8", errors="replace")
            updated = self._generate_file_update(file_path, original, action, applied)
            if not updated or updated.strip() == original.strip():
                continue

            backups[file_path] = original
            file_path.write_text(updated, encoding="utf-8")
            applied.append({
                "file_path": str(file_path),
                "goal": action["goal"],
                "reason": action["reason"],
            })

            if len(applied) >= self.MAX_CHANGED_FILES:
                break

        (run_dir / "applied_changes.json").write_text(json.dumps(applied, indent=2), encoding="utf-8")
        return backups, applied

    def _generate_file_update(
        self,
        file_path: Path,
        original: str,
        action: Dict[str, str],
        applied: List[Dict[str, Any]],
    ) -> str:
        related_context = self.codebase_service.query_codebase(action["goal"], top_k=2)
        context_text = "\n\n".join(
            f"File: {item.get('file_path')}\nSnippet:\n{item.get('content', '')[:900]}"
            for item in related_context
            if item.get("file_path")
        )
        prompt = (
            f"Update this file with a safe, focused improvement.\n"
            f"Return only the full updated file contents.\n"
            f"File: {file_path}\n"
            f"Goal: {action['goal']}\n"
            f"Reason: {action['reason']}\n"
            f"Already changed in this run: {json.dumps(applied, indent=2)[:1000]}\n"
            "Constraints:\n"
            "- Keep edits minimal and localized\n"
            "- Do not touch secrets, env loading, dependency declarations, or unrelated logic\n"
            "- Preserve existing style and imports when possible\n\n"
            f"Related context:\n{context_text[:3000]}\n\n"
            f"Current file:\n{original[:16000]}"
        )
        raw = self._llm_text(
            [
                {"role": "system", "content": "You are a careful coding assistant. Return only the complete updated file contents."},
                {"role": "user", "content": prompt},
            ],
            use_reasoning=False,
            max_tokens=4000,
        )
        updated = self._extract_code(raw)
        if not updated:
            return original
        return updated

    def _validate_python_files(self, applied_changes: List[Dict[str, Any]]) -> Dict[str, Any]:
        py_files = [item["file_path"] for item in applied_changes if Path(item["file_path"]).suffix == ".py"]
        if not py_files:
            return {"ok": True, "checked_files": []}

        result = subprocess.run(
            [sys.executable, "-m", "py_compile", *py_files],
            cwd=str(self.repo_path),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return {
            "ok": result.returncode == 0,
            "checked_files": py_files,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    def _validation_improved(
        self,
        baseline: Dict[str, Any],
        candidate: Dict[str, Any],
        compile_validation: Dict[str, Any],
    ) -> bool:
        if not compile_validation.get("ok", False):
            return False
        base_failed = int(baseline.get("failed", 0))
        cand_failed = int(candidate.get("failed", 0))
        if base_failed == 0:
            return cand_failed == 0 and candidate.get("status") == "passed"
        return cand_failed <= base_failed

    def _restore_backups(self, backups: Dict[Path, str]) -> None:
        for path, content in backups.items():
            path.write_text(content, encoding="utf-8")

    def _build_run_summary(self, report: Dict[str, Any], reverted: bool) -> str:
        applied = report.get("applied_changes", [])
        baseline = report.get("baseline_validation", {})
        candidate = report.get("validation_after", {})
        if not report.get("auto_apply_allowed", True):
            return "Repository was already dirty, so overnight analysis ran in report-only mode and no code changes were applied."
        if reverted:
            return (
                f"Applied {len(applied)} overnight change(s) but reverted them because validation worsened "
                f"({baseline.get('failed', 0)} -> {candidate.get('failed', 0)} failed tests)."
            )
        if applied:
            return (
                f"Applied {len(applied)} overnight change(s) with validation stable or improved "
                f"({baseline.get('failed', 0)} -> {candidate.get('failed', 0)} failed tests)."
            )
        return "No safe overnight code changes were applied. Re-indexing and memory consolidation still completed."

    def _write_report(self, run_dir: Path, report: Dict[str, Any]) -> None:
        (run_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        markdown = self._render_markdown(report)
        (run_dir / "report.md").write_text(markdown, encoding="utf-8")

    def _render_markdown(self, report: Dict[str, Any]) -> str:
        lines = [
            f"# Overnight Improvement Run {report.get('run_id')}",
            "",
            f"- Started: {report.get('started_at')}",
            f"- Completed: {report.get('completed_at')}",
            f"- Repo: {report.get('repo_path')}",
            f"- Status: {report.get('status')}",
            "",
            "## Summary",
            "",
            report.get("summary", ""),
            "",
            "## Code Index",
            "",
            f"- Files indexed: {report.get('code_index', {}).get('files_indexed', 0)}",
            f"- Chunks created: {report.get('code_index', {}).get('chunks_created', 0)}",
            "",
            "## Memory Consolidation",
            "",
            f"- Performed: {report.get('memory_consolidation', {}).get('performed', False)}",
            f"- Vector rebuilt: {report.get('memory_consolidation', {}).get('vector_rebuilt', False)}",
            "",
            "## Validation",
            "",
            f"- Baseline failed: {report.get('baseline_validation', {}).get('failed', 0)}",
            f"- Candidate failed: {report.get('validation_after', {}).get('failed', 'n/a')}",
            "",
            "## Applied Changes",
            "",
        ]
        for item in report.get("applied_changes", []):
            lines.append(f"- {item.get('file_path')}: {item.get('goal')}")
        if not report.get("applied_changes"):
            lines.append("- None")
        return "\n".join(lines)

    def _format_telegram_summary(self, report: Dict[str, Any]) -> str:
        lines = [
            "<b>Overnight Improvement Complete</b>",
            f"Run: <code>{report.get('run_id')}</code>",
            f"Status: {report.get('status')}",
            f"Files indexed: {report.get('code_index', {}).get('files_indexed', 0)}",
            f"Applied changes: {len(report.get('applied_changes', []))}",
            f"Baseline failed: {report.get('baseline_validation', {}).get('failed', 0)}",
        ]
        if report.get("validation_after"):
            lines.append(f"Candidate failed: {report.get('validation_after', {}).get('failed', 0)}")
        lines.append("")
        lines.append(report.get("summary", ""))
        return "\n".join(lines)

    def _infer_quiet_hours(self) -> Dict[str, Any]:
        if not self.context_awareness_service:
            return dict(self.DEFAULT_QUIET_HOURS)

        state = self.context_awareness_service.get_full_state()
        interaction_times = state.get("interaction_times", [])
        if len(interaction_times) < 8:
            return dict(self.DEFAULT_QUIET_HOURS)

        hourly = [0] * 24
        for timestamp in interaction_times[-120:]:
            try:
                dt = datetime.fromisoformat(timestamp)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                local_hour = dt.astimezone().hour
                hourly[local_hour] += 1
            except Exception:
                continue

        best_start = 23
        best_score = None
        window_len = 8
        for start in range(24):
            score = 0
            for offset in range(window_len):
                score += hourly[(start + offset) % 24]
            if best_score is None or score < best_score:
                best_score = score
                best_start = start

        return {
            "start": best_start,
            "end": (best_start + window_len) % 24,
            "source": "adaptive",
            "confidence": round(1.0 - min((best_score or 0) / max(sum(hourly), 1), 1.0), 3),
        }

    def _in_quiet_hours(self, quiet_hours: Dict[str, Any]) -> bool:
        now_hour = datetime.now().hour
        start = int(quiet_hours.get("start", 23))
        end = int(quiet_hours.get("end", 7))
        if start > end:
            return now_hour >= start or now_hour < end
        return start <= now_hour < end

    def _window_key(self, quiet_hours: Dict[str, Any]) -> str:
        now = datetime.now()
        start = int(quiet_hours.get("start", 23))
        if now.hour < start:
            date_key = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        else:
            date_key = now.strftime("%Y-%m-%d")
        return f"{date_key}:{start}-{quiet_hours.get('end', 7)}"

    def _make_run_id(self) -> str:
        stamp = datetime.now(timezone.utc)
        return stamp.strftime("%Y%m%dT%H%M%S") + f"{int(stamp.microsecond / 1000):03d}Z"

    def _send_telegram(self, message: str) -> bool:
        if not self.telegram_service:
            return False
        try:
            return self.telegram_service.send_message(message)
        except Exception as exc:
            logger.warning("Overnight Telegram notification failed: %s", exc)
            return False

    def _llm_text(
        self,
        messages: List[Dict[str, str]],
        use_reasoning: bool,
        max_tokens: int,
    ) -> str:
        if self.nim_service and self.nim_service.is_configured():
            try:
                if use_reasoning:
                    return self.nim_service.get_reasoning_completion(messages, max_tokens=max_tokens)
                return self.nim_service.get_deepseek_completion(messages, max_tokens=max_tokens)
            except Exception as exc:
                logger.warning("Overnight NIM call failed, falling back: %s", exc)
        if self.groq_service:
            try:
                return self.groq_service._get_completion(messages, model_task="fast")
            except Exception as exc:
                logger.warning("Overnight Groq fallback failed: %s", exc)
        return ""

    def _llm_json(
        self,
        messages: List[Dict[str, str]],
        use_reasoning: bool,
        max_tokens: int,
    ) -> Dict[str, Any]:
        raw = self._llm_text(messages, use_reasoning=use_reasoning, max_tokens=max_tokens)
        if self.nim_service and self.nim_service.is_configured():
            parsed = self.nim_service._safe_json_parse(raw)
            if parsed:
                return parsed
        return self._safe_json_parse(raw)

    def _safe_json_parse(self, raw_text: str) -> Dict[str, Any]:
        text = (raw_text or "").strip()
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return {}
        try:
            parsed = json.loads(text[start:end + 1])
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}

    def _extract_code(self, raw_text: str) -> str:
        text = (raw_text or "").strip()
        if not text:
            return ""
        match = re.search(r"```(?:[a-zA-Z0-9_+-]+)?\s*(.*?)```", text, re.DOTALL)
        return match.group(1).strip() if match else text

    def _is_safe_target(self, file_path: Path) -> bool:
        try:
            resolved = file_path.resolve()
        except Exception:
            return False
        if not str(resolved).startswith(str(self.repo_path)):
            return False
        relative = str(resolved.relative_to(self.repo_path)).replace("\\", "/")
        if any(relative == blocked or relative.endswith("/" + blocked) for blocked in self.BLOCKED_PATHS):
            return False
        if any(part in self.BLOCKED_DIR_PARTS for part in Path(relative).parts):
            return False
        if resolved.suffix.lower() not in self.ALLOWED_EXTENSIONS:
            return False
        return True

    def _get_repo_state(self) -> Dict[str, Any]:
        try:
            status = subprocess.run(
                ["git", "status", "--short"],
                cwd=str(self.repo_path),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            return {
                "git_tracked": (self.repo_path / ".git").exists(),
                "dirty": bool(status.stdout.strip()),
                "status_short": status.stdout.strip().splitlines()[:20],
            }
        except Exception as exc:
            return {"git_tracked": False, "dirty": False, "error": str(exc)}

    def _load_state(self) -> Dict[str, Any]:
        if self.STATE_FILE.exists():
            try:
                return json.loads(self.STATE_FILE.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("Failed to load overnight state: %s", exc)
        return {}

    def _save_state(self) -> None:
        with self._state_lock:
            self.STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            self.STATE_FILE.write_text(json.dumps(self._state, indent=2), encoding="utf-8")

    def _read_text(self, path_text: Optional[str]) -> str:
        if not path_text:
            return ""
        path = Path(path_text)
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8", errors="replace")

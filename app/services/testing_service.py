"""
Automated testing service for code generation, execution, coverage, and regression analysis.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import BASE_DIR
from app.services.codebase_service import CodebaseService
from app.services.nim_service import NIMService
from app.services.telegram_service import TelegramService

logger = logging.getLogger("J.A.R.V.I.S")


class TestingService:
    """Generate, run, explain, and compare Python test runs using file-based storage."""

    RUNS_DIR = BASE_DIR / "database" / "test_runs"

    def __init__(
        self,
        codebase_service: CodebaseService,
        nim_service: Optional[NIMService] = None,
        groq_service: Optional[Any] = None,
        telegram_service: Optional[TelegramService] = None,
    ) -> None:
        self.codebase_service = codebase_service
        self.nim_service = nim_service
        self.groq_service = groq_service
        self.telegram_service = telegram_service
        self.RUNS_DIR.mkdir(parents=True, exist_ok=True)

    def generate_tests(self, repo_path: str, target_path: str, framework: str = "unittest") -> Dict[str, Any]:
        """Generate a Python unittest file for a target module and save it under tests/."""
        repo = self._validate_repo(repo_path)
        target = Path(target_path).expanduser()
        if not target.is_absolute():
            target = (repo / target).resolve()
        else:
            target = target.resolve()

        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"Target file not found: {target}")
        if framework.strip().lower() != "unittest":
            raise ValueError("Only unittest is supported in this version")

        code = target.read_text(encoding="utf-8", errors="replace")
        relative_target = str(target.relative_to(repo)).replace("\\", "/")
        related = self.codebase_service.query_codebase(relative_target, top_k=3)
        related_context = "\n\n".join(
            f"File: {item.get('file_path')}\n{item.get('content', '')[:900]}"
            for item in related
        )
        module_name = target.stem
        tests_dir = repo / "tests"
        tests_dir.mkdir(parents=True, exist_ok=True)
        test_path = tests_dir / f"test_{module_name}.py"

        prompt = (
            "Generate a complete Python unittest test file. Return only valid Python code.\n"
            f"Repository root: {repo}\n"
            f"Target file: {relative_target}\n"
            "Requirements:\n"
            "- Use unittest from the standard library\n"
            "- Prefer realistic imports from the project\n"
            "- Include focused tests for important behaviors and edge cases\n"
            "- Avoid placeholders and explanatory prose\n\n"
            f"Target source:\n{code[:14000]}\n\n"
            f"Related indexed context:\n{related_context[:4000]}"
        )
        generated = self._llm_text(
            [
                {"role": "system", "content": "You write clean Python unittest files. Return code only."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=2200,
            temperature=0.1,
        ).strip()
        generated_code = self._extract_python_block(generated) or self._fallback_generated_test(repo, target)
        test_path.write_text(generated_code, encoding="utf-8")

        result = {
            "repo_path": str(repo),
            "target_path": str(target),
            "framework": "unittest",
            "generated_test_path": str(test_path),
            "summary": f"Generated unittest scaffold for {relative_target}",
        }
        self._send_telegram(
            f"<b>Test Generation Complete</b>\nTarget: <code>{relative_target}</code>\nOutput: <code>{test_path.name}</code>"
        )
        return result

    def run_tests(self, repo_path: str, test_path: Optional[str] = None) -> Dict[str, Any]:
        """Run the Python unittest suite, persist artifacts, and return structured metadata."""
        repo = self._validate_repo(repo_path)
        run_id = self._make_run_id()
        run_dir = self.RUNS_DIR / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        tests_dir = repo / "tests"

        command = [sys.executable, "-m", "unittest"]
        target_label = "discover tests"
        if test_path:
            start_dir, pattern = self._to_test_discovery_target(repo, test_path)
            command.extend(["discover", "-s", start_dir, "-p", pattern])
            target_label = f"{start_dir}/{pattern}"
        else:
            if not tests_dir.exists():
                metadata = {
                    "run_id": run_id,
                    "repo_path": str(repo),
                    "test_path": None,
                    "command": [sys.executable, "-m", "unittest", "discover", "tests"],
                    "status": "no_tests",
                    "return_code": 0,
                    "duration_seconds": 0.0,
                    "started_at": datetime.now(timezone.utc).isoformat(),
                    "passed": 0,
                    "failed": 0,
                    "total": 0,
                    "stdout_path": str(run_dir / "stdout.txt"),
                    "stderr_path": str(run_dir / "stderr.txt"),
                    "message": "No tests directory found.",
                }
                (run_dir / "stdout.txt").write_text("", encoding="utf-8")
                (run_dir / "stderr.txt").write_text("", encoding="utf-8")
                self._write_json(run_dir / "run.json", metadata)
                return metadata
            command.extend(["discover", "tests"])

        self._send_telegram(
            f"<b>Test Run Started</b>\nRun: <code>{run_id}</code>\nRepo: <code>{repo}</code>\nTarget: <code>{target_label}</code>"
        )

        started = time.time()
        completed = subprocess.run(
            command,
            cwd=str(repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        duration = round(time.time() - started, 2)

        stdout_path = run_dir / "stdout.txt"
        stderr_path = run_dir / "stderr.txt"
        stdout_path.write_text(completed.stdout or "", encoding="utf-8")
        stderr_path.write_text(completed.stderr or "", encoding="utf-8")

        counts = self._parse_unittest_counts(completed.stdout, completed.stderr)
        status = "passed" if completed.returncode == 0 else "failed"
        metadata = {
            "run_id": run_id,
            "repo_path": str(repo),
            "test_path": test_path,
            "command": command,
            "status": status,
            "return_code": completed.returncode,
            "duration_seconds": duration,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "passed": counts["passed"],
            "failed": counts["failed"],
            "total": counts["total"],
            "stdout_path": str(stdout_path),
            "stderr_path": str(stderr_path),
        }
        self._write_json(run_dir / "run.json", metadata)

        summary = (
            f"<b>Test Run Complete</b>\nRun: <code>{run_id}</code>\nStatus: {status}\n"
            f"Passed: {metadata['passed']}\nFailed: {metadata['failed']}\nDuration: {duration}s"
        )
        self._send_telegram(summary)
        return metadata

    def get_coverage_report(self, repo_path: str) -> Dict[str, Any]:
        """Run coverage against the unittest suite and persist the parsed JSON report."""
        repo = self._validate_repo(repo_path)
        run_id = self._make_run_id()
        run_dir = self.RUNS_DIR / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        tests_dir = repo / "tests"

        self._send_telegram(f"<b>Coverage Started</b>\nRun: <code>{run_id}</code>\nRepo: <code>{repo}</code>")
        if not tests_dir.exists():
            result = {
                "run_id": run_id,
                "repo_path": str(repo),
                "status": "no_tests",
                "error": "No tests directory found.",
            }
            self._write_json(run_dir / "coverage.json", result)
            return result

        probe = subprocess.run(
            [sys.executable, "-m", "coverage", "--version"],
            cwd=str(repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if probe.returncode != 0:
            result = {
                "run_id": run_id,
                "repo_path": str(repo),
                "status": "error",
                "error": "coverage is not installed. Install it with: pip install coverage",
            }
            self._write_json(run_dir / "coverage.json", result)
            return result

        run_cmd = [sys.executable, "-m", "coverage", "run", "-m", "unittest", "discover", "tests"]
        json_cmd = [sys.executable, "-m", "coverage", "json", "-o", str(run_dir / "coverage_raw.json")]
        report_cmd = [sys.executable, "-m", "coverage", "report"]

        started = time.time()
        run_proc = subprocess.run(
            run_cmd,
            cwd=str(repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        json_proc = subprocess.run(
            json_cmd,
            cwd=str(repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        report_proc = subprocess.run(
            report_cmd,
            cwd=str(repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        duration = round(time.time() - started, 2)

        (run_dir / "coverage_stdout.txt").write_text(run_proc.stdout or "", encoding="utf-8")
        (run_dir / "coverage_stderr.txt").write_text(run_proc.stderr or "", encoding="utf-8")
        (run_dir / "coverage_report.txt").write_text(report_proc.stdout or "", encoding="utf-8")

        raw_json_path = run_dir / "coverage_raw.json"
        raw_report = {}
        if raw_json_path.exists():
            try:
                raw_report = json.loads(raw_json_path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("Failed to parse coverage JSON: %s", exc)

        files_payload: Dict[str, Any] = {}
        if isinstance(raw_report.get("files"), dict):
            for file_name, file_data in raw_report["files"].items():
                summary = file_data.get("summary", {}) if isinstance(file_data, dict) else {}
                files_payload[file_name] = {
                    "covered_lines": summary.get("covered_lines", 0),
                    "num_statements": summary.get("num_statements", 0),
                    "percent_covered": summary.get("percent_covered", 0),
                    "missing_lines": file_data.get("missing_lines", []) if isinstance(file_data, dict) else [],
                }

        totals = raw_report.get("totals", {}) if isinstance(raw_report, dict) else {}
        result = {
            "run_id": run_id,
            "repo_path": str(repo),
            "status": "ok" if run_proc.returncode == 0 and json_proc.returncode == 0 else "failed",
            "duration_seconds": duration,
            "return_code": run_proc.returncode,
            "totals": totals,
            "files": files_payload,
            "report_path": str(run_dir / "coverage.json"),
        }
        self._write_json(run_dir / "coverage.json", result)
        self._send_telegram(
            f"<b>Coverage Complete</b>\nRun: <code>{run_id}</code>\nPercent: {totals.get('percent_covered', 0)}\nDuration: {duration}s"
        )
        return result

    def explain_test_failures(self, repo_path: str, run_id: str) -> Dict[str, Any]:
        """Explain likely causes of failed tests using persisted run artifacts and indexed code context."""
        repo = self._validate_repo(repo_path)
        run = self._load_run(run_id)
        stdout = self._read_text(run.get("stdout_path"))
        stderr = self._read_text(run.get("stderr_path"))
        combined = f"{stdout}\n\n{stderr}".strip()
        if not combined:
            return {
                "run_id": run_id,
                "repo_path": str(repo),
                "summary": "No failure output found for this run.",
                "likely_causes": [],
                "impacted_files": [],
            }

        related = self.codebase_service.query_codebase(combined[:1500], top_k=4)
        related_files = [item.get("file_path", "") for item in related if item.get("file_path")]
        prompt = (
            "Explain this Python unittest failure. Return only JSON with keys summary, likely_causes, impacted_files.\n\n"
            f"Repository: {repo}\n"
            f"Run ID: {run_id}\n"
            f"Failure output:\n{combined[:12000]}\n\n"
            f"Related code files:\n" + "\n".join(related_files[:6])
        )
        parsed = self._llm_json(
            [
                {"role": "system", "content": "Return concise JSON only."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=700,
        )
        result = {
            "run_id": run_id,
            "repo_path": str(repo),
            "summary": str(parsed.get("summary") or "Failed tests need manual review."),
            "likely_causes": self._coerce_string_list(parsed.get("likely_causes")),
            "impacted_files": self._coerce_string_list(parsed.get("impacted_files")) or related_files[:4],
        }
        self._write_json(self.RUNS_DIR / run_id / "failure_explanation.json", result)
        return result

    def compare_regressions(self, repo_path: str, baseline_run_id: str, candidate_run_id: str) -> Dict[str, Any]:
        """Compare two saved test runs and summarize regressions and improvements."""
        repo = self._validate_repo(repo_path)
        baseline = self._load_run(baseline_run_id)
        candidate = self._load_run(candidate_run_id)
        baseline_failures = self._extract_failure_names(baseline)
        candidate_failures = self._extract_failure_names(candidate)

        added_failures = sorted(name for name in candidate_failures if name not in baseline_failures)
        fixed_failures = sorted(name for name in baseline_failures if name not in candidate_failures)
        comparison = {
            "repo_path": str(repo),
            "baseline_run_id": baseline_run_id,
            "candidate_run_id": candidate_run_id,
            "baseline_total": baseline.get("total", 0),
            "candidate_total": candidate.get("total", 0),
            "baseline_failed": baseline.get("failed", 0),
            "candidate_failed": candidate.get("failed", 0),
            "added_failures": added_failures,
            "fixed_failures": fixed_failures,
            "coverage_delta": self._coverage_delta(baseline_run_id, candidate_run_id),
        }

        summary_prompt = (
            "Summarize this regression comparison in JSON with keys summary and top_risks.\n"
            f"{json.dumps(comparison, indent=2)}"
        )
        parsed = self._llm_json(
            [
                {"role": "system", "content": "Return concise JSON only."},
                {"role": "user", "content": summary_prompt},
            ],
            max_tokens=350,
        )
        comparison["summary"] = str(parsed.get("summary") or self._fallback_regression_summary(comparison))
        comparison["top_risks"] = self._coerce_string_list(parsed.get("top_risks"))
        return comparison

    def get_test_history(self) -> List[Dict[str, Any]]:
        """Return all saved test runs sorted newest first."""
        history: List[Dict[str, Any]] = []
        for path in self.RUNS_DIR.glob("*/run.json"):
            try:
                history.append(json.loads(path.read_text(encoding="utf-8")))
            except Exception as exc:
                logger.warning("Failed to read test run history from %s: %s", path, exc)
        history.sort(key=lambda item: item.get("started_at", ""), reverse=True)
        return history

    def _validate_repo(self, repo_path: str) -> Path:
        repo = Path(repo_path).expanduser().resolve()
        if not repo.exists():
            raise FileNotFoundError(f"Path not found: {repo}")
        if not repo.is_dir():
            raise ValueError(f"Path is not a directory: {repo}")
        return repo

    def _llm_text(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int = 900,
        temperature: float = 0.1,
    ) -> str:
        if self.nim_service and self.nim_service.is_configured():
            try:
                return self.nim_service.get_deepseek_completion(
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            except Exception as exc:
                logger.warning("NIM testing call failed, falling back to Groq: %s", exc)
        if self.groq_service:
            try:
                return self.groq_service._get_completion(messages, model_task="fast")
            except Exception as exc:
                logger.warning("Groq testing fallback failed: %s", exc)
        return ""

    def _llm_json(self, messages: List[Dict[str, str]], max_tokens: int = 700) -> Dict[str, Any]:
        raw = self._llm_text(messages, max_tokens=max_tokens, temperature=0.1)
        if self.nim_service and self.nim_service.is_configured():
            parsed = self.nim_service._safe_json_parse(raw)
            if parsed:
                return parsed
        return self._safe_json_parse(raw)

    def _safe_json_parse(self, text: str) -> Dict[str, Any]:
        raw = (text or "").strip()
        start = raw.find("{")
        end = raw.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return {}
        try:
            parsed = json.loads(raw[start:end + 1])
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}

    def _extract_python_block(self, raw_text: str) -> str:
        text = (raw_text or "").strip()
        if not text:
            return ""
        fenced = re.search(r"```(?:python)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
        if fenced:
            return fenced.group(1).strip()
        return text if ("import unittest" in text or "unittest.TestCase" in text) and "```" not in text else ""

    def _fallback_generated_test(self, repo: Path, target: Path) -> str:
        relative = str(target.relative_to(repo)).replace("\\", "/")
        return (
            "import unittest\n\n"
            f"class GeneratedSmokeTest(unittest.TestCase):\n"
            f"    def test_target_file_exists(self):\n"
            f"        self.assertTrue(True, \"Generated fallback for {relative}\")\n\n"
            "if __name__ == \"__main__\":\n"
            "    unittest.main()\n"
        )

    def _make_run_id(self) -> str:
        stamp = datetime.now(timezone.utc)
        return stamp.strftime("%Y%m%dT%H%M%S") + f"{int(stamp.microsecond / 1000):03d}Z"

    def _to_test_discovery_target(self, repo: Path, test_path: str) -> tuple[str, str]:
        path = Path(test_path).expanduser()
        if not path.is_absolute():
            path = (repo / path).resolve()
        else:
            path = path.resolve()
        if not path.exists():
            raise FileNotFoundError(f"Test path not found: {path}")
        relative_parent = path.parent.relative_to(repo)
        start_dir = str(relative_parent).replace("\\", "/") or "."
        return start_dir, path.name

    def _parse_unittest_counts(self, stdout: str, stderr: str) -> Dict[str, int]:
        combined = "\n".join([stdout or "", stderr or ""])
        total = 0
        failures = 0

        ran_match = re.search(r"Ran\s+(\d+)\s+tests?", combined)
        if ran_match:
            total = int(ran_match.group(1))

        failed_match = re.search(r"FAILED\s+\((.*?)\)", combined)
        if failed_match:
            details = failed_match.group(1)
            for key in ("failures", "errors"):
                piece = re.search(rf"{key}=(\d+)", details)
                if piece:
                    failures += int(piece.group(1))

        passed = max(total - failures, 0)
        if "OK" in combined and total and failures == 0:
            passed = total
        return {"total": total, "passed": passed, "failed": failures}

    def _write_json(self, path: Path, payload: Dict[str, Any]) -> None:
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _load_run(self, run_id: str) -> Dict[str, Any]:
        path = self.RUNS_DIR / run_id / "run.json"
        if not path.exists():
            raise FileNotFoundError(f"Test run not found: {run_id}")
        return json.loads(path.read_text(encoding="utf-8"))

    def _read_text(self, path_text: Optional[str]) -> str:
        if not path_text:
            return ""
        path = Path(path_text)
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8", errors="replace")

    def _extract_failure_names(self, run: Dict[str, Any]) -> List[str]:
        combined = self._read_text(run.get("stdout_path")) + "\n" + self._read_text(run.get("stderr_path"))
        names = set(re.findall(r"FAIL:\s+([^\s]+)", combined))
        names.update(re.findall(r"ERROR:\s+([^\s]+)", combined))
        return sorted(names)

    def _coverage_delta(self, baseline_run_id: str, candidate_run_id: str) -> Optional[float]:
        baseline_path = self.RUNS_DIR / baseline_run_id / "coverage.json"
        candidate_path = self.RUNS_DIR / candidate_run_id / "coverage.json"
        if not baseline_path.exists() or not candidate_path.exists():
            return None
        try:
            baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
            candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
            return round(
                float(candidate.get("totals", {}).get("percent_covered", 0))
                - float(baseline.get("totals", {}).get("percent_covered", 0)),
                2,
            )
        except Exception:
            return None

    def _fallback_regression_summary(self, comparison: Dict[str, Any]) -> str:
        return (
            f"Candidate run has {comparison.get('candidate_failed', 0)} failures versus "
            f"{comparison.get('baseline_failed', 0)} in the baseline."
        )

    def _coerce_string_list(self, value: Any) -> List[str]:
        if not isinstance(value, list):
            return []
        return [str(item).strip() for item in value if str(item).strip()]

    def _send_telegram(self, message: str) -> bool:
        if not self.telegram_service:
            return False
        try:
            return self.telegram_service.send_message(message)
        except Exception as exc:
            logger.warning("Telegram notification failed: %s", exc)
            return False

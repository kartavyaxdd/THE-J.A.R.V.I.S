"""
Live code review service for git diffs.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import BASE_DIR
from app.services.codebase_service import CodebaseService
from app.services.nim_service import NIMService
from app.services.telegram_service import TelegramService

logger = logging.getLogger("J.A.R.V.I.S")


class CodeReviewService:
    """Review recent repository changes using deterministic checks plus LLM analysis."""

    REVIEW_DIR = BASE_DIR / "database" / "code_reviews"
    SECRET_PATTERN = re.compile(
        r"(?i)\b(password|secret|api[_-]?key|token)\b\s*[:=]\s*['\"][^'\"]{6,}['\"]"
    )
    SQL_PATTERN = re.compile(
        r"(?is)\b(select|insert|update|delete)\b.+(?:\+|%|\.(?:format)\()"
    )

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
        self.REVIEW_DIR.mkdir(parents=True, exist_ok=True)

    def parse_git_diff(self, repo_path: str) -> List[Dict[str, Any]]:
        """Parse the latest git diff into structured per-file change chunks."""
        repo = Path(repo_path).expanduser().resolve()
        if not repo.exists():
            raise FileNotFoundError(f"Path not found: {repo}")
        if not repo.is_dir():
            raise ValueError(f"Path is not a directory: {repo}")
        if not (repo / ".git").exists():
            raise ValueError(f"Path is not a git repository: {repo}")

        result = subprocess.run(
            ["git", "diff", "HEAD~1", "HEAD", "--no-color", "--unified=3"],
            cwd=str(repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if result.returncode != 0:
            fallback = subprocess.run(
                ["git", "diff", "HEAD", "--no-color", "--unified=3"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if fallback.returncode != 0:
                raise RuntimeError((result.stderr or fallback.stderr or "git diff failed").strip())
            diff_text = fallback.stdout
        else:
            diff_text = result.stdout

        if not diff_text.strip():
            return []

        changed_files: List[Dict[str, Any]] = []
        current: Optional[Dict[str, Any]] = None
        old_line = 0
        new_line = 0
        binary_file = False

        for raw_line in diff_text.splitlines():
            line = raw_line.rstrip("\n")
            if line.startswith("diff --git "):
                if current and not binary_file:
                    changed_files.append(current)
                current = {
                    "file_path": "",
                    "added_lines": [],
                    "removed_lines": [],
                    "hunk_context": [],
                }
                old_line = 0
                new_line = 0
                binary_file = False
                continue

            if current is None:
                continue

            if line.startswith("Binary files ") or line.startswith("GIT binary patch"):
                binary_file = True
                continue

            if line.startswith("+++ "):
                if line[4:] != "/dev/null":
                    current["file_path"] = self._normalize_diff_path(line[4:])
                continue

            if line.startswith("--- "):
                if not current["file_path"] and line[4:] != "/dev/null":
                    current["file_path"] = self._normalize_diff_path(line[4:])
                continue

            if line.startswith("@@"):
                old_line, new_line = self._parse_hunk_header(line)
                current["hunk_context"].append(line)
                continue

            if binary_file:
                continue

            if line.startswith("+") and not line.startswith("+++"):
                current["added_lines"].append({"line_no": new_line, "content": line[1:]})
                new_line += 1
                continue

            if line.startswith("-") and not line.startswith("---"):
                current["removed_lines"].append({"line_no": old_line, "content": line[1:]})
                old_line += 1
                continue

            if line.startswith(" "):
                if current["hunk_context"]:
                    current["hunk_context"].append(line[1:])
                old_line += 1
                new_line += 1

        if current and not binary_file:
            changed_files.append(current)

        return [item for item in changed_files if item.get("file_path")]

    def score_code_quality(self, code_chunk: str, language: str) -> Dict[str, Any]:
        """Score a code chunk for readability, complexity, and security."""
        fallback = {
            "readability": 5,
            "complexity": 5,
            "security": 5,
            "overall": 5.0,
            "issues": [],
        }
        messages = [
            {
                "role": "system",
                "content": (
                    "Return only JSON with keys readability, complexity, security, overall, issues. "
                    "Scores are 0-10. issues is a short string array."
                ),
            },
            {
                "role": "user",
                "content": f"Language: {language}\nReview this code:\n{code_chunk[:12000]}",
            },
        ]
        parsed = self._llm_json(messages)
        if not parsed:
            return fallback

        try:
            readability = self._clamp_score(parsed.get("readability", 5))
            complexity = self._clamp_score(parsed.get("complexity", 5))
            security = self._clamp_score(parsed.get("security", 5))
            overall = float(parsed.get("overall", round((readability + complexity + security) / 3, 2)))
            issues = parsed.get("issues", [])
            if not isinstance(issues, list):
                issues = []
            return {
                "readability": readability,
                "complexity": complexity,
                "security": security,
                "overall": round(max(0.0, min(10.0, overall)), 2),
                "issues": [str(issue).strip() for issue in issues if str(issue).strip()],
            }
        except Exception:
            return fallback

    def detect_security_patterns(self, code_chunk: str) -> List[str]:
        """Detect common risky code patterns without using an LLM."""
        warnings: List[str] = []
        checks = [
            (r"\beval\s*\(", "Use of eval() detected."),
            (r"\bexec\s*\(", "Use of exec() detected."),
            (r"\bos\.system\s*\(", "Use of os.system() detected."),
            (r"\bsubprocess\.(?:run|Popen|call|check_output|check_call)\s*\([^)]*shell\s*=\s*True", "subprocess call with shell=True detected."),
            (r"\bpickle\.loads\s*\(", "Use of pickle.loads() detected."),
        ]
        for pattern, message in checks:
            if re.search(pattern, code_chunk, re.IGNORECASE | re.DOTALL):
                warnings.append(message)

        if self.SECRET_PATTERN.search(code_chunk):
            warnings.append("Possible hardcoded secret detected.")
        if self.SQL_PATTERN.search(code_chunk):
            warnings.append("Possible SQL query built via string concatenation/interpolation.")

        return warnings

    def suggest_improvements(self, code_chunk: str, language: str) -> List[str]:
        """Return up to three concrete improvements for a code chunk."""
        messages = [
            {
                "role": "system",
                "content": "Return only a JSON array with up to 3 short, concrete code improvement suggestions.",
            },
            {
                "role": "user",
                "content": f"Language: {language}\nSuggest improvements for:\n{code_chunk[:12000]}",
            },
        ]
        raw = self._llm_text(messages)
        suggestions = self._parse_suggestion_list(raw)
        return suggestions[:3]

    def review_diff(self, repo_path: str) -> Dict[str, Any]:
        """Review the latest git diff, save the report, and return the structured result."""
        repo = Path(repo_path).expanduser().resolve()
        reviewed_at = datetime.now(timezone.utc).isoformat()
        self._send_telegram(f"<b>Code Review Started</b>\nRepo: <code>{repo}</code>")

        diffs = self.parse_git_diff(str(repo))
        if not diffs:
            report = {
                "reviewed_at": reviewed_at,
                "files_reviewed": 0,
                "overall_score": 0.0,
                "security_warnings": [],
                "per_file": [],
                "status": "no_changes",
                "message": "No code changes found between the latest revisions.",
            }
            report_path = self._save_report(report)
            report["report_path"] = str(report_path)
            report["telegram_notified"] = self._send_telegram(
                "<b>Code Review Complete</b>\nNo changes found in the latest git diff."
            )
            return report
        per_file: List[Dict[str, Any]] = []
        aggregated_warnings: List[str] = []
        overall_scores: List[float] = []

        for diff in diffs:
            file_path = diff["file_path"]
            language = self._detect_language(file_path)
            code_chunk = self._build_review_chunk(diff)
            if not code_chunk.strip():
                continue
            scores = self.score_code_quality(code_chunk, language)
            security_issues = self.detect_security_patterns(code_chunk)
            suggestions = self.suggest_improvements(code_chunk, language)
            related_results = self.codebase_service.query_codebase(code_chunk[:2000], top_k=3)
            related_code = [
                f"{item.get('file_path')} (lines {item.get('start_line')}-{item.get('end_line')})"
                for item in related_results
                if item.get("file_path")
            ]

            overall_scores.append(float(scores.get("overall", 0.0)))
            aggregated_warnings.extend([f"{file_path}: {issue}" for issue in security_issues])
            per_file.append({
                "file_path": file_path,
                "scores": scores,
                "security_issues": security_issues,
                "suggestions": suggestions,
                "related_code": related_code,
                "hunk_context": diff.get("hunk_context", []),
            })

        report = {
            "reviewed_at": reviewed_at,
            "files_reviewed": len(per_file),
            "overall_score": round(sum(overall_scores) / len(overall_scores), 2) if overall_scores else 0.0,
            "security_warnings": aggregated_warnings,
            "per_file": per_file,
            "status": "completed",
        }
        report_path = self._save_report(report)
        report["report_path"] = str(report_path)
        report["telegram_notified"] = self._send_telegram(self._format_telegram_summary(report))
        return report

    def get_review_history(self) -> List[Dict[str, Any]]:
        """Return all saved review reports sorted newest first."""
        reports: List[Dict[str, Any]] = []
        for path in self.REVIEW_DIR.glob("*.json"):
            try:
                reports.append(json.loads(path.read_text(encoding="utf-8")))
            except Exception as exc:
                logger.warning("Failed reading review history file %s: %s", path, exc)
        reports.sort(key=lambda item: item.get("reviewed_at", ""), reverse=True)
        return reports

    def _llm_json(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        raw = self._llm_text(messages)
        if self.nim_service and self.nim_service.is_configured():
            return self.nim_service._safe_json_parse(raw)
        if self.groq_service and hasattr(self.groq_service, "_safe_json_parse"):
            return self.groq_service._safe_json_parse(raw)
        return self._safe_json_parse(raw)

    def _llm_text(self, messages: List[Dict[str, str]]) -> str:
        if self.nim_service and self.nim_service.is_configured():
            try:
                return self.nim_service.get_deepseek_completion(messages, temperature=0.1, max_tokens=400)
            except Exception as exc:
                logger.warning("NIM review call failed, falling back to Groq: %s", exc)
        if self.groq_service:
            try:
                return self.groq_service._get_completion(messages, model_task="fast")
            except Exception as exc:
                logger.warning("Groq review call failed: %s", exc)
        return ""

    def _build_review_chunk(self, diff: Dict[str, Any]) -> str:
        lines: List[str] = []
        for item in diff.get("hunk_context", []):
            if isinstance(item, str) and item.startswith("@@"):
                lines.append(item)
        for item in diff.get("added_lines", []):
            lines.append(f"+ {item.get('content', '')}")
        for item in diff.get("removed_lines", []):
            lines.append(f"- {item.get('content', '')}")
        return "\n".join(lines)

    def _detect_language(self, file_path: str) -> str:
        suffix = Path(file_path).suffix.lower()
        mapping = {
            ".py": "python",
            ".js": "javascript",
            ".jsx": "javascript",
            ".ts": "typescript",
            ".tsx": "typescript",
            ".java": "java",
            ".kt": "kotlin",
            ".go": "go",
            ".rs": "rust",
            ".cs": "csharp",
            ".php": "php",
        }
        return mapping.get(suffix, "text")

    def _parse_hunk_header(self, line: str) -> tuple[int, int]:
        match = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
        if not match:
            return 0, 0
        return int(match.group(1)), int(match.group(2))

    def _normalize_diff_path(self, path_text: str) -> str:
        path = path_text.strip()
        if path.startswith("a/") or path.startswith("b/"):
            path = path[2:]
        return path.replace("\\", "/")

    def _clamp_score(self, value: Any) -> int:
        try:
            score = int(round(float(value)))
        except Exception:
            score = 5
        return max(0, min(10, score))

    def _parse_suggestion_list(self, raw_text: str) -> List[str]:
        text = (raw_text or "").strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except Exception:
            pass
        lines = []
        for line in text.splitlines():
            cleaned = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line).strip()
            if cleaned:
                lines.append(cleaned)
        return lines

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

    def _save_report(self, report: Dict[str, Any]) -> Path:
        now = datetime.now(timezone.utc)
        stamp = now.strftime("%Y%m%dT%H%M%S") + f"{int(now.microsecond / 1000):03d}Z"
        path = self.REVIEW_DIR / f"{stamp}.json"
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return path

    def _send_telegram(self, message: str) -> bool:
        service = self.telegram_service
        if not service:
            return False
        try:
            return service.send_message(message)
        except Exception as exc:
            logger.warning("Telegram notification failed: %s", exc)
            return False

    def _format_telegram_summary(self, report: Dict[str, Any]) -> str:
        top_suggestions: List[str] = []
        for item in report.get("per_file", []):
            for suggestion in item.get("suggestions", []):
                if suggestion not in top_suggestions:
                    top_suggestions.append(suggestion)
                if len(top_suggestions) >= 3:
                    break
            if len(top_suggestions) >= 3:
                break

        lines = [
            "<b>Code Review Complete</b>",
            f"Files reviewed: {report.get('files_reviewed', 0)}",
            f"Overall score: {report.get('overall_score', 0.0)} / 10",
            f"Security warnings: {len(report.get('security_warnings', []))}",
        ]
        if top_suggestions:
            lines.append("")
            lines.append("Top suggestions:")
            for suggestion in top_suggestions:
                lines.append(f"- {suggestion}")
        return "\n".join(lines)

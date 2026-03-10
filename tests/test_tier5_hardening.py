import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.services.codebase_service import CodebaseService
from app.services.code_review_service import CodeReviewService
from app.services.morning_report_service import MorningReportService
from app.services.overnight_improvement_service import OvernightImprovementService
from app.services.testing_service import TestingService


class DummyCodebase:
    def index_codebase(self, root_path):
        return {"files_indexed": 1, "chunks_created": 1, "languages_found": ["python"]}

    def query_codebase(self, query, top_k=3):
        return []


class DummyReview:
    def review_diff(self, repo_path):
        return {"files_reviewed": 0, "overall_score": 0.0, "security_warnings": [], "per_file": []}


class DummyTestingRunner:
    def __init__(self):
        self._history = []

    def run_tests(self, repo_path, test_path=None):
        result = {"status": "passed", "failed": 0, "passed": 1, "run_id": "dummy"}
        self._history.insert(0, result)
        return result

    def get_test_history(self):
        return self._history


class DummyLearning:
    def get_learning_summary(self):
        return {"total_facts": 0, "categories": {}, "recent": []}

    def get_recent_learnings(self, limit=25):
        return []

    def rebuild_vector_store_if_needed(self):
        return False


class DummyContext:
    def get_full_state(self):
        return {"interaction_times": []}


class DummyGoals:
    def list_goals(self, status="active"):
        return []

    def get_active_goals_summary(self):
        return ""


class DummyMemory:
    def get_current_mood(self):
        return "neutral"


class DummyLTM:
    _episodes = []


class DryRunOvernightService(OvernightImprovementService):
    def _llm_json(self, messages, use_reasoning, max_tokens):
        return {
            "summary": "test plan",
            "actions": [{"file_path": "app.py", "goal": "Add a trailing comment", "reason": "test"}],
        }

    def _llm_text(self, messages, use_reasoning, max_tokens):
        return "print('hello')\n# overnight change\n"


class Tier5HardeningTests(unittest.TestCase):
    def test_testing_service_returns_no_tests_when_repo_has_no_tests_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "app.py").write_text("print('hello')\n", encoding="utf-8")
            service = TestingService(codebase_service=DummyCodebase())
            result = service.run_tests(tmp)
            self.assertEqual(result["status"], "no_tests")
            self.assertEqual(result["failed"], 0)

    def test_code_review_rejects_non_git_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = CodeReviewService(codebase_service=DummyCodebase())
            with self.assertRaises(ValueError):
                service.parse_git_diff(tmp)

    def test_overnight_service_skips_auto_apply_on_dirty_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "app.py").write_text("print('hello')\n", encoding="utf-8")
            subprocess.run(["git", "init"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "add", "."], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=tmp, check=True, capture_output=True)
            (repo / "app.py").write_text("print('dirty')\n", encoding="utf-8")

            service = DryRunOvernightService(
                codebase_service=DummyCodebase(),
                code_review_service=DummyReview(),
                testing_service=DummyTestingRunner(),
                self_learning_service=DummyLearning(),
                context_awareness_service=DummyContext(),
                repo_path=tmp,
            )
            report = service.trigger_now("dirty-check")
            self.assertFalse(report["auto_apply_allowed"])
            self.assertEqual(report["applied_changes"], [])
            self.assertEqual((repo / "app.py").read_text(encoding="utf-8"), "print('dirty')\n")

    def test_morning_report_uses_extracted_at_for_learning_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            yesterday = datetime.now(timezone.utc) - timedelta(days=1)
            recent = yesterday.replace(hour=12, minute=0, second=0, microsecond=0).isoformat()
            old = (yesterday - timedelta(days=2)).isoformat()

            class LearningStub:
                _journal = [
                    {"category": "test", "fact": "recent fact", "extracted_at": recent},
                    {"category": "test", "fact": "old fact", "extracted_at": old},
                ]

            service = MorningReportService(
                goal_service=DummyGoals(),
                memory_service=DummyMemory(),
                self_learning_service=LearningStub(),
                long_term_memory=DummyLTM(),
                telegram_service=None,
                database_dir=Path(tmp),
                context_awareness_service=None,
                reminder_service=None,
            )
            report = service._analyze_learnings(yesterday)
            self.assertEqual(report["new_learnings_count"], 1)
            self.assertEqual(report["recent_learnings"][0]["fact"], "recent fact")

    def test_codebase_summary_cache_invalidates_when_source_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            file_path = repo / "sample.py"
            file_path.write_text("print('one')\n", encoding="utf-8")

            class GroqStub:
                def __init__(self):
                    self.calls = 0

                def _get_completion(self, messages, model_task="fast"):
                    self.calls += 1
                    return f"summary {self.calls}"

            service = CodebaseService(groq_service=GroqStub())
            service.index_codebase(tmp)
            first = service.get_file_summary(str(file_path))
            time.sleep(1.1)
            file_path.write_text("print('two')\n", encoding="utf-8")
            second = service.get_file_summary(str(file_path))

            self.assertEqual(first, "summary 1")
            self.assertEqual(second, "summary 2")


if __name__ == "__main__":
    unittest.main()

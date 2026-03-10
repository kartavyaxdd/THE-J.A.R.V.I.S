import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from app.services.overnight_improvement_service import OvernightImprovementService


class DummyCodebase:
    def index_codebase(self, root_path):
        return {"files_indexed": 1, "chunks_created": 1, "languages_found": ["python"]}

    def query_codebase(self, query, top_k=2):
        return []


class DummyReview:
    def review_diff(self, repo_path):
        return {"files_reviewed": 0, "overall_score": 0.0, "security_warnings": [], "per_file": []}


class DummyTesting:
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


class TestOvernightService(OvernightImprovementService):
    def _llm_json(self, messages, use_reasoning, max_tokens):
        return {
            "summary": "test plan",
            "actions": [
                {"file_path": "app.py", "goal": "Add a trailing comment", "reason": "test"},
            ],
        }

    def _llm_text(self, messages, use_reasoning, max_tokens):
        return "print('hello')\n# overnight change\n"


class OvernightImprovementServiceTests(unittest.TestCase):
    def test_trigger_now_applies_change_and_writes_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "app.py").write_text("print('hello')\n", encoding="utf-8")
            subprocess.run(["git", "init"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "add", "."], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=tmp, check=True, capture_output=True)

            service = TestOvernightService(
                codebase_service=DummyCodebase(),
                code_review_service=DummyReview(),
                testing_service=DummyTesting(),
                self_learning_service=DummyLearning(),
                context_awareness_service=DummyContext(),
                repo_path=tmp,
            )

            report = service.trigger_now("unit-test")

            self.assertEqual(report["status"], "completed")
            self.assertEqual(len(report["applied_changes"]), 1)
            self.assertTrue((service.RUNS_DIR / report["run_id"] / "report.json").exists())
            self.assertEqual((repo / "app.py").read_text(encoding="utf-8").strip().splitlines()[-1], "# overnight change")


if __name__ == "__main__":
    unittest.main()

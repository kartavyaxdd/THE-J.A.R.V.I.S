import asyncio
import unittest
import uuid
from pathlib import Path

from app.services.browser_agent_service import (
    BrowserAgentService,
    BrowserAgentRun,
    VALID_ACTIONS,
)


class BrowserAgentServiceUnitTests(unittest.TestCase):
    def setUp(self):
        self.svc = BrowserAgentService()

    def test_default_plan_contains_valid_actions(self):
        plan = self.svc._default_plan("Open https://example.com and extract links")
        self.assertIn("steps", plan)
        self.assertGreaterEqual(len(plan["steps"]), 2)
        for step in plan["steps"]:
            self.assertIn(step["action"], VALID_ACTIONS)

    def test_validate_step_schema_rejects_unknown_action(self):
        ok, err = self.svc._validate_step_schema([{"action": "unknown_action"}])
        self.assertFalse(ok)
        self.assertIn("invalid action", err.lower())

    def test_replan_click_uses_fallback_selector(self):
        step = {
            "id": "s1",
            "action": "click",
            "selector": ".primary",
            "fallback_selectors": [".secondary", ".tertiary"],
        }
        replanned = self.svc._replan_after_failure(step, "selector not found")
        self.assertIsNotNone(replanned)
        self.assertEqual(replanned["selector"], ".secondary")
        self.assertEqual(replanned["fallback_selectors"], [".tertiary"])

    def test_generate_plan_applies_guardrail_controls(self):
        plan = asyncio.run(
            self.svc.generate_plan(
                "Open https://example.com",
                controls={"max_artifact_size_mb": 10, "max_artifacts": 7},
            )
        )
        self.assertEqual(plan["max_artifact_size_mb"], 10)
        self.assertEqual(plan["max_artifacts"], 7)

    def test_default_plan_uses_swiggy_preset_for_cart_goal(self):
        plan = self.svc._default_plan(
            "Open swiggy and find biryani and add to cart and leave it there"
        )
        steps = plan.get("steps", [])
        self.assertGreaterEqual(len(steps), 6)
        self.assertEqual(steps[0]["action"], "goto")
        self.assertIn("swiggy.com", steps[0]["url"])
        self.assertTrue(any(s.get("field") == "add_action_result" for s in steps if s.get("action") == "evaluate_js"))
        self.assertTrue(any(s.get("field") == "cart_indicator" for s in steps if s.get("action") == "evaluate_js"))

    def test_swiggy_query_handles_misspelling(self):
        plan = self.svc._default_plan(
            "Open swiggy and find biyani dish and add it to cart"
        )
        first = plan.get("steps", [{}])[0]
        self.assertIn("biryani", first.get("url", ""))

    def test_swiggy_query_avoids_vague_phrase(self):
        plan = self.svc._default_plan(
            "Open swiggy and find something to eat and add to cart"
        )
        first = plan.get("steps", [{}])[0]
        self.assertIn("biryani", first.get("url", ""))

    def test_get_run_with_steps_reads_jsonl(self):
        run_id = f"testrun_{uuid.uuid4().hex[:8]}"
        run = {
            "run_id": run_id,
            "goal": "test",
            "status": "queued",
            "created_at": "x",
            "started_at": "",
            "finished_at": "",
            "error_code": "",
            "error_message": "",
            "steps_executed": 0,
            "final_data": {},
            "artifacts": {"screenshots": [], "downloads": [], "pdfs": []},
            "metrics": {},
        }
        # Seed in-memory run registry
        from app.services.browser_agent_service import BrowserAgentRun
        self.svc._runs[run_id] = BrowserAgentRun(run_id=run_id, goal="test")
        run_dir = self.svc._run_dir(run_id)
        steps_file = run_dir / "steps.jsonl"
        steps_file.write_text('{"step_id":"s1","success":true}\n{"step_id":"s2","success":false}\n', encoding="utf-8")

        out = asyncio.run(self.svc.get_run_with_steps(run_id, steps_limit=10))
        self.assertIsNotNone(out)
        self.assertIn("step_logs", out)
        self.assertEqual(len(out["step_logs"]), 2)

    def test_list_runs_returns_most_recent_first(self):
        from app.services.browser_agent_service import BrowserAgentRun

        self.svc._runs.clear()
        self.svc._runs["a"] = BrowserAgentRun(run_id="a", goal="a", created_at="2026-01-01T00:00:00+00:00")
        self.svc._runs["b"] = BrowserAgentRun(run_id="b", goal="b", created_at="2026-01-02T00:00:00+00:00")
        out = asyncio.run(self.svc.list_runs(limit=10))
        self.assertEqual(out[0]["run_id"], "b")
        self.assertEqual(out[1]["run_id"], "a")

    def test_run_rejected_when_active_limit_reached(self):
        self.svc._runs.clear()
        self.svc._max_active_runs = 1
        self.svc._runs["active"] = BrowserAgentRun(run_id="active", goal="g", status="running")
        out = asyncio.run(self.svc.run("Open https://example.com", wait_for_completion=False))
        self.assertEqual(out["status"], "failed")
        self.assertEqual(out["error_code"], "INVALID_REQUEST")


if __name__ == "__main__":
    unittest.main()

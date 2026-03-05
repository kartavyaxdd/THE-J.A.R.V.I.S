import unittest
import importlib

from app.models import BrowserAgentPlanRequest, BrowserAgentRunRequest


class _FakeBrowserAgentService:
    async def generate_plan(self, goal, controls=None):
        return {"goal": goal, "steps": [{"action": "end"}], **(controls or {})}

    async def run(self, goal, plan=None, controls=None, wait_for_completion=True):
        return {
            "run_id": "barun_test123",
            "goal": goal,
            "status": "succeeded",
            "created_at": "2026-01-01T00:00:00+00:00",
            "started_at": "2026-01-01T00:00:01+00:00",
            "finished_at": "2026-01-01T00:00:02+00:00",
            "error_code": "",
            "error_message": "",
            "steps_executed": 1,
            "final_data": {"result": "ok"},
            "artifacts": {"screenshots": [], "downloads": [], "pdfs": []},
            "metrics": {"duration_ms": 1000},
            "step_logs": [],
        }

    async def get_run(self, run_id):
        if run_id == "missing":
            return None
        return {
            "run_id": run_id,
            "goal": "g",
            "status": "running",
            "created_at": "2026-01-01T00:00:00+00:00",
            "started_at": "2026-01-01T00:00:01+00:00",
            "finished_at": "",
            "error_code": "",
            "error_message": "",
            "steps_executed": 0,
            "final_data": {},
            "artifacts": {"screenshots": [], "downloads": [], "pdfs": []},
            "metrics": {},
            "step_logs": [],
        }

    async def get_run_with_steps(self, run_id, steps_limit=200):
        data = await self.get_run(run_id)
        if not data:
            return None
        data["step_logs"] = [{"step_id": "s1", "success": True}]
        return data

    async def list_runs(self, limit=50):
        return [(await self.get_run("barun_1"))]

    async def cancel_run(self, run_id):
        if run_id == "missing":
            return {"ok": False, "error": "Run not found"}
        return {"ok": True, "status": "canceling"}


class BrowserAgentApiTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls._main_module = importlib.import_module("app.main")
        except Exception as e:
            raise unittest.SkipTest(f"app.main unavailable in test env: {e}")

    def setUp(self):
        self.main_module = self.__class__._main_module
        self._orig = self.main_module.browser_agent_service
        self.main_module.browser_agent_service = _FakeBrowserAgentService()

    def tearDown(self):
        self.main_module.browser_agent_service = self._orig

    async def test_plan_endpoint(self):
        req = BrowserAgentPlanRequest(goal="Open https://example.com")
        res = await self.main_module.browser_agent_plan(req)
        self.assertTrue(res["ok"])
        self.assertIn("plan", res)

    async def test_run_endpoint(self):
        req = BrowserAgentRunRequest(goal="Open https://example.com")
        res = await self.main_module.browser_agent_run(req)
        self.assertEqual(res.run_id, "barun_test123")
        self.assertEqual(res.status, "succeeded")

    async def test_status_endpoint_with_steps(self):
        res = await self.main_module.browser_agent_run_status("barun_1", include_steps=True, steps_limit=10)
        self.assertEqual(res.run_id, "barun_1")
        self.assertEqual(len(res.step_logs), 1)

    async def test_list_runs_endpoint(self):
        res = await self.main_module.browser_agent_runs(limit=10)
        self.assertEqual(res.total, 1)
        self.assertEqual(res.runs[0].run_id, "barun_1")

    async def test_cancel_endpoint(self):
        res = await self.main_module.browser_agent_cancel("barun_1")
        self.assertTrue(res.ok)
        self.assertEqual(res.status, "canceling")


if __name__ == "__main__":
    unittest.main()

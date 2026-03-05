import asyncio
import os
import unittest

from app.services.browser_agent_service import get_browser_agent_service


@unittest.skipUnless(os.getenv("RUN_BROWSER_E2E") == "1", "Set RUN_BROWSER_E2E=1 to run browser integration tests")
class BrowserAgentIntegrationTests(unittest.TestCase):
    def test_agent_run_extracts_and_creates_artifact(self):
        async def _run():
            svc = get_browser_agent_service()
            result = await svc.run(
                goal="Open https://example.com, extract page text, take screenshot, end.",
                wait_for_completion=True,
            )
            self.assertEqual(result.get("status"), "succeeded", msg=result.get("error_message", ""))
            self.assertGreaterEqual(result.get("steps_executed", 0), 3)
            artifacts = result.get("artifacts", {})
            self.assertGreaterEqual(len(artifacts.get("screenshots", [])), 1)
            final_data = result.get("final_data", {})
            self.assertTrue(len(final_data) >= 1)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()

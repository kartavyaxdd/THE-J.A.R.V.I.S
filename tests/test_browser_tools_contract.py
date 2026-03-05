import unittest

from app.tools.browser_tools import create_browser_tools


class BrowserToolsContractTests(unittest.TestCase):
    def test_browser_tool_registry_contains_legacy_and_agent_tools(self):
        names = [tool.schema.name for tool in create_browser_tools()]
        expected = {
            "browse_url",
            "take_web_screenshot",
            "fill_web_form",
            "generate_web_pdf",
            "scrape_web_data",
            "download_from_web",
            "run_browser_agent_task",
            "get_browser_agent_run_status",
            "cancel_browser_agent_run",
        }
        for item in expected:
            self.assertIn(item, names)

    def test_agent_tool_accepts_goal_aliases(self):
        tools = {tool.schema.name: tool for tool in create_browser_tools()}
        tool = tools["run_browser_agent_task"]
        result = tool.execute(
            task="Open https://example.com and extract text",
            wait_for_completion=False,
        )
        self.assertIn(result.get("status"), {"ok", "error"})
        # Key requirement: no Python TypeError from missing 'goal' argument.
        self.assertNotIn("missing", (result.get("error") or "").lower())


if __name__ == "__main__":
    unittest.main()

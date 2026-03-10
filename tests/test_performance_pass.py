import unittest

from langchain_core.documents import Document

from app.agents.nodes import _fast_tool_plan, _select_relevant_tools, node_reasoning
from app.services.agent_service import AgentService
from app.services.codebase_service import CodebaseService
from app.services.groq_service import GroqService
from app.services.nim_service import NIMService


class _DummyChatService:
    def __init__(self):
        self.fast_requests = []

    def get_session_device_name(self, session_id):
        return "Desktop"

    def process_message_fast(self, session_id, user_message):
        self.fast_requests.append((session_id, user_message))
        return "fast reply"

    def get_chat_history(self, session_id):
        return []


class _DummyNotificationService:
    def send(self, title, message):
        return {"channels": []}


class _DummySkillService:
    def find_relevant_skills(self, user_request, limit=5):
        return []


class _DummyAutomationService:
    pass


class _DummyCodeExecutionService:
    pass


class _DummyGroqService:
    def _get_completion(self, messages):
        raise AssertionError("LLM synthesis should have been bypassed")


class _ExplodingGraphService:
    def search_entities(self, user_req):
        raise AssertionError("Graph search should have been skipped")


class _FakeStore:
    def __init__(self):
        self.calls = 0

    def similarity_search_with_score(self, query, k=5):
        self.calls += 1
        return [(
            Document(
                page_content="def cached():\n    return True\n",
                metadata={
                    "file_path": "sample.py",
                    "language": "python",
                    "start_line": 1,
                    "end_line": 2,
                    "function_name": "cached",
                },
            ),
            0.25,
        )]


class _InspectableNIMService(NIMService):
    def __init__(self):
        self.last_call = None
        self._kimi_model = "kimi"
        self._deepseek_model = "deepseek"

    def get_completion(self, messages, model=None, temperature=0.2, max_tokens=None, extra_body=None):
        self.last_call = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "extra_body": extra_body,
        }
        return ""


class _InspectableGroqService(GroqService):
    def __init__(self):
        self.last_call = None

    def _get_client(self, model):
        return object()

    async def _make_request_with_retry(self, client, messages, model, temperature=0.7, max_tokens=None):
        self.last_call = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        class _Response:
            content = ""

        return _Response()


class PerformancePassTests(unittest.TestCase):
    def test_agent_service_short_circuits_simple_chat_requests(self):
        chat_service = _DummyChatService()
        agent = AgentService(
            groq_service=_DummyGroqService(),
            chat_service=chat_service,
            automation_service=_DummyAutomationService(),
            notification_service=_DummyNotificationService(),
            skill_service=_DummySkillService(),
            graph_service=object(),
            realtime_service=None,
            research_service=None,
            nim_service=None,
            code_execution_service=_DummyCodeExecutionService(),
            tool_executor=None,
            nlp_service=None,
            undo_service=None,
        )

        result = agent.execute(session_id="s1", user_request="hello")

        self.assertEqual(result["response"], "fast reply")
        self.assertEqual(result["execution"]["reason"], "fast_chat")
        self.assertEqual(chat_service.fast_requests, [("s1", "hello")])

    def test_reasoning_node_skips_graph_work_for_fast_path_requests(self):
        state = {
            "user_request": "hello",
            "graph_context": "",
            "skip_graph_reasoning": True,
        }

        result = node_reasoning(state, groq_service=None, graph_service=_ExplodingGraphService())

        self.assertEqual(result["graph_context"], "")

    def test_codebase_query_results_are_cached_in_memory(self):
        service = CodebaseService(groq_service=None)
        store = _FakeStore()
        service._load_vector_store = lambda: store

        first = service.query_codebase("cached function", top_k=3)
        second = service.query_codebase("cached function", top_k=3)

        self.assertEqual(store.calls, 1)
        self.assertEqual(first, second)

    def test_fast_tool_plan_shortcuts_codebase_search(self):
        plan = _fast_tool_plan(
            "search codebase for vision service",
            [{"name": "search_codebase"}],
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["tool_plan"][0]["tool"], "search_codebase")
        self.assertEqual(plan["tool_plan"][0]["parameters"]["query"], "vision service")

    def test_fast_tool_plan_shortcuts_file_summary(self):
        plan = _fast_tool_plan(
            "summarize app/services/testing_service.py",
            [{"name": "get_file_summary"}],
        )

        self.assertIsNotNone(plan)
        self.assertEqual(plan["tool_plan"][0]["tool"], "get_file_summary")
        self.assertEqual(
            plan["tool_plan"][0]["parameters"]["file_path"],
            "app/services/testing_service.py",
        )

    def test_tool_prompt_selection_prefers_relevant_tools(self):
        selected = _select_relevant_tools(
            "search codebase for vision service",
            [
                {"name": "search_codebase", "description": "Search indexed repository code", "category": "developer"},
                {"name": "get_file_summary", "description": "Summarize one source file", "category": "developer"},
                {"name": "calendar_create_event", "description": "Create a calendar event", "category": "calendar"},
            ],
        )

        names = [tool["name"] for tool in selected]
        self.assertIn("search_codebase", names)
        self.assertNotIn("calendar_create_event", names)

    def test_simple_success_result_can_bypass_synthesis(self):
        agent = AgentService(
            groq_service=_DummyGroqService(),
            chat_service=_DummyChatService(),
            automation_service=_DummyAutomationService(),
            notification_service=_DummyNotificationService(),
            skill_service=_DummySkillService(),
            graph_service=object(),
            realtime_service=None,
            research_service=None,
            nim_service=None,
            code_execution_service=_DummyCodeExecutionService(),
            tool_executor=None,
            nlp_service=None,
            undo_service=None,
        )

        direct = agent._maybe_bypass_synthesis(
            planned_response="",
            tool_results=[{
                "tool_name": "read_file",
                "status": "ok",
                "output": "done",
                "error": "",
            }],
        )

        self.assertEqual(direct, "Done.\nResult: done")

    def test_nim_compatibility_wrappers_use_bounded_token_budgets(self):
        nim = _InspectableNIMService()

        nim._get_completion([{"role": "user", "content": "plan"}], model_task="reasoning")
        self.assertEqual(nim.last_call["max_tokens"], 900)

        nim._get_completion([{"role": "user", "content": "code"}], model_task="deepseek")
        self.assertEqual(nim.last_call["max_tokens"], 1200)

    def test_groq_helper_completions_use_bounded_token_budgets(self):
        groq = _InspectableGroqService()

        groq._get_completion([{"role": "user", "content": "fast"}], model_task="fast")
        self.assertEqual(groq.last_call["max_tokens"], 300)

        groq._get_completion([{"role": "user", "content": "main"}], model_task="main")
        self.assertEqual(groq.last_call["max_tokens"], 900)


if __name__ == "__main__":
    unittest.main()

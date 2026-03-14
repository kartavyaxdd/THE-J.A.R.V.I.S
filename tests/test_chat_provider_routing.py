import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.chat_service import ChatService


class _FakeGroqService:
    def __init__(self, response_prefix: str = "groq", stream_chunks=None):
        self.response_prefix = response_prefix
        self.stream_chunks = stream_chunks if stream_chunks is not None else ["groq-1", "groq-2"]
        self.calls = []
        self.stream_calls = []

    def get_response(self, question, chat_history=None, soul_context="", model_task="main"):
        self.calls.append((question, model_task))
        return f"{self.response_prefix}:{question}"

    def get_response_stream(self, question, chat_history=None, soul_context="", model_task="main", skip_retrieval=False):
        self.stream_calls.append((question, model_task, skip_retrieval))
        for chunk in self.stream_chunks:
            yield chunk


class _FakeGeminiService:
    def __init__(self, configured: bool = True, response_prefix: str = "gemini", stream_chunks=None):
        self.configured = configured
        self.response_prefix = response_prefix
        self.stream_chunks = stream_chunks if stream_chunks is not None else ["gemini-1", "gemini-2"]
        self.calls = []
        self.stream_calls = []

    def is_configured(self):
        return self.configured

    def get_response(self, question, chat_history=None, soul_context="", model_task="main"):
        self.calls.append((question, model_task))
        return f"{self.response_prefix}:{question}" if self.response_prefix else ""

    def get_response_stream(self, question, chat_history=None, soul_context="", model_task="main", skip_retrieval=False):
        self.stream_calls.append((question, model_task, skip_retrieval))
        for chunk in self.stream_chunks:
            yield chunk


class ChatProviderRoutingTests(unittest.TestCase):
    def _make_service(self, groq=None, gemini=None):
        service = ChatService(
            groq_service=groq or _FakeGroqService(),
            gemini_service=gemini or _FakeGeminiService(),
            realtime_service=None,
            memory_service=None,
            personality_engine=None,
            self_learning_service=None,
            context_awareness_service=None,
            introspection_service=None,
            graph_service=None,
        )
        service._schedule_chat_session_save = lambda *_args, **_kwargs: None
        service._trigger_soul_updates = lambda *_args, **_kwargs: {}
        return service

    def test_chatbot_fast_chat_prefers_gemini_when_allowed(self):
        groq = _FakeGroqService()
        gemini = _FakeGeminiService()
        service = self._make_service(groq=groq, gemini=gemini)
        session_id = service.get_or_create_session("gemini-fast")

        response = service.process_message_fast_chat(session_id, "hello", allow_gemini=True)

        self.assertEqual(response, "gemini:hello")
        self.assertEqual(gemini.calls, [("hello", "fast")])
        self.assertEqual(groq.calls, [])
        self.assertEqual(service._session_meta[session_id]["chat_provider"], "gemini")

    def test_non_chatbot_flow_stays_on_groq(self):
        groq = _FakeGroqService()
        gemini = _FakeGeminiService()
        service = self._make_service(groq=groq, gemini=gemini)
        session_id = service.get_or_create_session("groq-only")

        response = service.process_message_fast_chat(session_id, "hello", allow_gemini=False)

        self.assertEqual(response, "groq:hello")
        self.assertEqual(groq.calls, [("hello", "fast")])
        self.assertEqual(gemini.calls, [])
        self.assertEqual(service._session_meta[session_id]["chat_provider"], "groq")

    def test_empty_gemini_response_falls_back_to_groq(self):
        groq = _FakeGroqService()
        gemini = _FakeGeminiService(response_prefix="")
        service = self._make_service(groq=groq, gemini=gemini)
        session_id = service.get_or_create_session("fallback")

        response = service.process_message(session_id, "need fallback", allow_gemini=True)

        self.assertEqual(response, "groq:need fallback")
        self.assertEqual(service._session_meta[session_id]["chat_provider"], "groq")
        self.assertEqual(len(gemini.calls), 1)
        self.assertEqual(len(groq.calls), 1)

    def test_fast_chat_stream_uses_gemini_when_allowed(self):
        groq = _FakeGroqService(stream_chunks=["g1"])
        gemini = _FakeGeminiService(stream_chunks=["m1", "m2"])
        service = self._make_service(groq=groq, gemini=gemini)
        session_id = service.get_or_create_session("stream-gemini")

        chunks = list(service.process_message_stream_fast_chat(session_id, "stream it", allow_gemini=True))

        self.assertEqual(chunks, ["m1", "m2"])
        self.assertEqual(gemini.stream_calls, [("stream it", "fast", True)])
        self.assertEqual(groq.stream_calls, [])

    def test_empty_gemini_stream_falls_back_to_groq(self):
        groq = _FakeGroqService(stream_chunks=["groq-stream"])
        gemini = _FakeGeminiService(stream_chunks=[])
        service = self._make_service(groq=groq, gemini=gemini)
        session_id = service.get_or_create_session("stream-fallback")

        chunks = list(service.process_message_stream_fast_chat(session_id, "stream fallback", allow_gemini=True))

        self.assertEqual(chunks, ["groq-stream"])
        self.assertEqual(service._session_meta[session_id]["chat_provider"], "groq")
        self.assertEqual(len(gemini.stream_calls), 1)
        self.assertEqual(len(groq.stream_calls), 1)


if __name__ == "__main__":
    unittest.main()

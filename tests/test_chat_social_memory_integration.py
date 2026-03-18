import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.chat_service import ChatService


class _FakeGroq:
    def get_response(self, question, chat_history, soul_context, model_task="main", **_kwargs):
        return f"Echo: {question}"

    def get_response_stream(self, question, chat_history, soul_context, model_task="main", **_kwargs):
        yield f"Echo: {question}"


class _SpySocialMemory:
    def __init__(self):
        self.calls = []

    def record_chat_turn(self, *, session_id, user_message, assistant_response, background=True):
        self.calls.append(
            {
                "session_id": session_id,
                "user_message": user_message,
                "assistant_response": assistant_response,
                "background": background,
            }
        )


class ChatSocialMemoryIntegrationTests(unittest.TestCase):
    def test_fast_chat_triggers_background_social_ingestion(self):
        spy = _SpySocialMemory()
        service = ChatService(
            groq_service=_FakeGroq(),
            social_memory_service=spy,
        )

        session_id = service.get_or_create_session("sess_social")
        response = service.process_message_fast_chat(session_id, "I need to reply to Aman tonight.")

        self.assertIn("Echo:", response)

        for _ in range(20):
            if spy.calls:
                break
            time.sleep(0.05)

        self.assertEqual(len(spy.calls), 1)
        self.assertEqual(spy.calls[0]["session_id"], session_id)
        self.assertIn("Aman", spy.calls[0]["user_message"])
        self.assertIn("Echo:", spy.calls[0]["assistant_response"])
        self.assertFalse(spy.calls[0]["background"])


if __name__ == "__main__":
    unittest.main()

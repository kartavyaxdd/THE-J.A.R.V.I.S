import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.conversation_routing import should_use_fast_conversation, should_use_full_agent


class ConversationRoutingTests(unittest.TestCase):
    def test_short_small_talk_uses_fast_path(self):
        self.assertTrue(should_use_fast_conversation("hey jarvis how are you doing today"))
        self.assertFalse(should_use_full_agent("hey jarvis how are you doing today"))

    def test_tool_intent_uses_full_agent(self):
        self.assertTrue(should_use_full_agent("open youtube and search for iron man jarvis clips"))
        self.assertFalse(should_use_fast_conversation("open youtube and search for iron man jarvis clips"))

    def test_longer_plain_conversation_stays_fast(self):
        message = (
            "I have been feeling a bit scattered today and I just want to talk through "
            "how to reset my focus for the evening without doing anything complicated."
        )
        self.assertTrue(should_use_fast_conversation(message))
        self.assertFalse(should_use_full_agent(message))

    def test_long_prompt_escalates(self):
        message = (
            "I want you to analyze this idea deeply, compare tradeoffs, think through constraints, "
            "and give me a more complete answer than a quick conversational reply."
        )
        self.assertTrue(should_use_full_agent(message))


if __name__ == "__main__":
    unittest.main()

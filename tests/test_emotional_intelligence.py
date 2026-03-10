import tempfile
import unittest
from pathlib import Path

from app.services.emotional_intelligence_service import EmotionalIntelligenceService
from app.services.memory_service import MemoryService


class _ExplodingGroq:
    def background_completion(self, **kwargs):
        raise RuntimeError("offline")


class _StubEmotionalIntelligence:
    def analyze_interaction(self, user_message, assistant_response="", current_mood="neutral", relationship_depth=0.0):
        return {
            "primary_emotion": "distressed",
            "secondary_emotion": "strained",
            "sentiment": "stressed",
            "intensity": 0.82,
            "empathy_level": "high",
            "support_needed": True,
            "preferred_tone": "reassuring",
            "response_style": "supportive",
            "suggested_mood": "concerned",
            "confidence": 0.91,
            "reason": "User sounds overwhelmed and needs reassurance.",
        }


class EmotionalIntelligenceTests(unittest.TestCase):
    def test_emotional_intelligence_fallback_detects_stress(self):
        service = EmotionalIntelligenceService(groq_service=_ExplodingGroq())
        analysis = service.analyze_interaction("I'm stressed and overwhelmed and I can't handle this today.")
        self.assertEqual(analysis["sentiment"], "stressed")
        self.assertTrue(analysis["support_needed"])
        self.assertEqual(analysis["suggested_mood"], "concerned")
        self.assertEqual(analysis["preferred_tone"], "reassuring")

    def test_memory_service_uses_emotional_intelligence_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            memory = MemoryService(Path(tmp))
            memory.set_emotional_intelligence_service(_StubEmotionalIntelligence())

            updated = memory.update_mood("I'm overwhelmed and need help.")
            self.assertEqual(updated["mood"], "concerned")

            stored = memory.get_last_emotional_analysis()
            self.assertEqual(stored["preferred_tone"], "reassuring")
            self.assertTrue(stored["support_needed"])

            context = memory.get_mood_context_for_prompt()
            self.assertIn("reassuring tone", context)
            self.assertIn("high empathy", context)

    def test_memory_service_heuristic_fallback_still_works_without_ei_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            memory = MemoryService(Path(tmp))
            analysis = memory.analyze_sentiment("haha that joke was funny")
            self.assertEqual(analysis["detected_mood"], "playful")
            self.assertEqual(analysis["emotional_analysis"]["preferred_tone"], "playful")


if __name__ == "__main__":
    unittest.main()

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.person_intelligence_service import PersonIntelligenceService


class PersonIntelligenceServiceTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.service = PersonIntelligenceService(base_dir=Path(self.tempdir.name))

    def tearDown(self):
        self.tempdir.cleanup()

    def test_ingest_interaction_creates_person_interaction_and_task(self):
        result = self.service.ingest_interaction(
            {
                "source": "chat",
                "session_id": "sess_1",
                "timestamp": "2026-03-14T10:00:00Z",
                "transcript_or_summary": "Aman asked for the draft by tonight.",
                "tone_or_emotion": "focused, direct",
                "participants": [
                    {
                        "name": "Aman",
                        "relationship": "friend",
                        "confidence": 0.8,
                        "observed_facts": [{"kind": "works_at", "value": "OpenAI", "confidence": 0.84, "source": "chat"}],
                    }
                ],
                "promises_or_followups": ["send the draft tonight"],
            }
        )

        self.assertEqual(len(result["person_ids"]), 1)
        people = self.service.list_people()
        self.assertEqual(len(people), 1)
        self.assertEqual(people[0]["canonical_name"], "Aman")
        self.assertEqual(people[0]["relationship_to_user"], "friend")

        detail = self.service.get_person(people[0]["person_id"])
        self.assertEqual(detail["interaction_count"], 1)
        self.assertIn("OpenAI", json.dumps(detail["observed_facts"]))

        brief = self.service.get_social_brief(person_id=people[0]["person_id"])
        self.assertIn("Aman", brief["brief"])
        self.assertEqual(len(brief["open_loops"]), 1)

        interactions = self.service.get_person_interactions(people[0]["person_id"])
        self.assertEqual(len(interactions), 1)
        self.assertEqual(interactions[0]["source"], "chat")

    def test_merge_suppress_and_delete_person(self):
        first = self.service.ingest_interaction(
            {
                "source": "chat",
                "session_id": "sess_a",
                "participants": [{"name": "Rahul", "email": "rahul@example.com"}],
                "transcript_or_summary": "Rahul said hello.",
            }
        )
        second = self.service.ingest_interaction(
            {
                "source": "email_draft",
                "session_id": "sess_b",
                "participants": [{"name": "Rahul Sharma", "email": "rahul.sharma@example.com"}],
                "transcript_or_summary": "Drafted a follow-up to Rahul Sharma.",
            }
        )

        merged = self.service.merge_people(first["person_ids"][0], second["person_ids"][0])
        self.assertIn("Rahul Sharma", merged["aliases"])

        suppressed = self.service.suppress_person(first["person_ids"][0], suppressed=True)
        self.assertTrue(suppressed["suppressed"])

        self.service.delete_person(first["person_ids"][0])
        self.assertEqual(self.service.list_people(include_suppressed=True), [])

    def test_name_collision_goes_to_review_queue_and_export_contains_audit(self):
        exact = self.service.ingest_interaction(
            {
                "source": "email_draft",
                "session_id": "sess_email",
                "participants": [{"name": "Priya", "email": "priya@example.com"}],
                "transcript_or_summary": "Drafted a message to Priya.",
            }
        )
        ambiguous = self.service.ingest_interaction(
            {
                "source": "chat",
                "session_id": "sess_chat",
                "participants": [{"name": "Priya"}],
                "transcript_or_summary": "Priya asked for the investor notes.",
                "promises_or_followups": ["send investor notes"],
            }
        )

        self.assertEqual(len(exact["person_ids"]), 1)
        self.assertEqual(len(ambiguous["person_ids"]), 1)
        self.assertNotEqual(exact["person_ids"][0], ambiguous["person_ids"][0])

        reviews = self.service.list_review_queue()
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["candidate_person_id"], ambiguous["person_ids"][0])

        resolved = self.service.resolve_review_candidate(
            reviews[0]["review_id"],
            action="merge",
            target_person_id=exact["person_ids"][0],
            reason="confirmed same Priya",
        )
        self.assertEqual(resolved["review"]["resolution"], "merge")

        exported = self.service.export_person(exact["person_ids"][0])
        self.assertEqual(exported["person"]["person_id"], exact["person_ids"][0])
        self.assertGreaterEqual(len(exported["audit"]), 3)
        self.assertTrue(any(entry["action"] == "merge" for entry in exported["audit"]))
        self.assertTrue(any(task["title"] == "send investor notes" for task in exported["tasks"]))

    def test_replay_protection_and_review_gated_context(self):
        initial = self.service.ingest_interaction(
            {
                "source": "chat",
                "session_id": "sess_dupe",
                "participants": [{"name": "Karan", "email": "karan@example.com"}],
                "transcript_or_summary": "Karan asked for the deck.",
                "idempotency_key": "idem_same",
            }
        )
        duplicate = self.service.ingest_interaction(
            {
                "source": "chat",
                "session_id": "sess_dupe",
                "participants": [{"name": "Karan", "email": "karan@example.com"}],
                "transcript_or_summary": "Karan asked for the deck.",
                "idempotency_key": "idem_same",
            }
        )
        self.assertFalse(initial.get("duplicate", False))
        self.assertTrue(duplicate.get("duplicate", False))
        self.assertEqual(len(self.service.get_person_interactions(initial["person_ids"][0])), 1)

        self.service.ingest_interaction(
            {
                "source": "chat",
                "session_id": "sess_review",
                "participants": [{"name": "Karan"}],
                "transcript_or_summary": "Karan wants to catch up tomorrow.",
            }
        )
        context = self.service.build_person_context_for_text("Need to reply to Karan tonight")
        self.assertEqual(context, "")

        health = self.service.get_store_health()
        self.assertEqual(health["review_backlog_count"], 1)
        self.assertGreaterEqual(health["blocked_people_count"], 1)


if __name__ == "__main__":
    unittest.main()

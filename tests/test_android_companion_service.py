import json
import sys
import tempfile
import time
import asyncio
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.android_companion_service import AndroidCompanionService


class _FakeAgentService:
    def __init__(self):
        self.calls = []

    def execute(
        self,
        session_id,
        user_request,
        approved=True,
        notify_on_complete=False,
        timeout_seconds=180,
        activity_queue=None,
    ):
        self.calls.append(user_request)
        if "Give exactly three short" in user_request:
            return {"response": "- Ask what outcome they need today.\n- Repeat deadlines back clearly.\n- Confirm the next follow-up owner."}
        return {"response": "Summary: Kartavya confirmed next steps.\n- Send the draft tonight.\n- Follow up tomorrow afternoon."}


class _FakeGoalService:
    def get_active_goals_summary(self):
        return "Ship Jarvis companion and keep daily workflow stable."


class _FakeReminderService:
    def get_all(self):
        return [
            {"title": "Math class", "when": "5 PM"},
            {"title": "Call Rahul", "when": "7 PM"},
        ]


class _FakeSelfLearningService:
    def __init__(self):
        self.entries = []

    def add_fact_explicit(self, fact_text, category="user_remembered"):
        self.entries.append((fact_text, category))
        return {"stored": True}


class AndroidCompanionServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.service = AndroidCompanionService(
            agent_service=_FakeAgentService(),
            goal_service=_FakeGoalService(),
            reminder_service=_FakeReminderService(),
            self_learning_service=_FakeSelfLearningService(),
        )
        self.service._sessions = {}
        self.service._sessions_path = Path(self.tempdir.name) / "sessions.json"

    def tearDown(self):
        self.tempdir.cleanup()

    def test_create_or_update_session_reuses_call_id_and_builds_context(self):
        created = self.service.create_or_update_session(
            device_id="pixel-9",
            device_name="Pixel 9",
            call_id="call_1",
            provider="whatsapp",
            native_state="ringing",
            caller_label="Rahul",
            caller_number="+919999999999",
            capabilities={"canDetectCalls": True},
        )
        updated = self.service.create_or_update_session(
            device_id="pixel-9",
            device_name="Pixel 9",
            call_id="call_1",
            provider="whatsapp",
            native_state="offhook",
            caller_label="Rahul",
            caller_number="+919999999999",
            capabilities={"canDetectCalls": True, "canCaptureMicDuringCall": True},
        )

        self.assertEqual(created["session_id"], updated["session_id"])
        self.assertEqual(updated["provider"], "whatsapp")
        self.assertEqual(updated["native_state"], "offhook")
        self.assertEqual(updated["transcription_mode"], "partial")
        self.assertIn("Call provider: WhatsApp.", updated["caller_context"])
        self.assertIn("notification-based", updated["caller_context"])
        self.assertIn("Active goals context", updated["caller_context"])
        self.assertIn("Upcoming reminders", updated["caller_context"])

    def test_create_or_update_session_refreshes_context_when_caller_changes(self):
        created = self.service.create_or_update_session(
            device_id="pixel-9",
            device_name="Pixel 9",
            call_id="call_refresh",
            provider="cellular",
            native_state="ringing",
            caller_label="Old Caller",
            caller_number="+911111111111",
            capabilities={"canDetectCalls": True},
        )

        updated = self.service.create_or_update_session(
            device_id="pixel-9",
            device_name="Pixel 9",
            call_id="call_refresh",
            provider="whatsapp",
            native_state="offhook",
            caller_label="New Caller",
            caller_number="+922222222222",
            capabilities={"canDetectCalls": True, "canCaptureMicDuringCall": True},
        )

        self.assertEqual(created["session_id"], updated["session_id"])
        self.assertIn("Call provider: WhatsApp.", updated["caller_context"])
        self.assertIn("Current caller: New Caller.", updated["caller_context"])
        self.assertNotIn("Old Caller", updated["caller_context"])
        self.assertIn("notification-based", updated["caller_context"])

    def test_get_active_session_returns_latest_non_terminal(self):
        self.service.create_or_update_session(
            device_id="pixel-9",
            device_name="Pixel 9",
            call_id="call_1",
            native_state="ringing",
        )
        created = self.service.create_or_update_session(
            device_id="pixel-9",
            device_name="Pixel 9",
            call_id="call_2",
            native_state="offhook",
        )
        active = self.service.get_active_session("pixel-9")
        self.assertEqual(active["session_id"], created["session_id"])

    def test_get_active_session_ignores_stale_disconnected_session(self):
        created = self.service.create_or_update_session(
            device_id="pixel-9",
            device_name="Pixel 9",
            call_id="call_stale",
            provider="whatsapp",
            native_state="offhook",
            caller_label="Stale WA",
        )
        record = self.service._sessions[created["session_id"]]
        record.connected = False
        record.websocket_attached = False
        record.updated_at_ts = time.time() - (self.service.STALE_LIVE_RETENTION_SEC + 5)

        active = self.service.get_active_session("pixel-9")

        self.assertIsNone(active)
        self.assertEqual(self.service._sessions[created["session_id"]].status, "expired")

    async def test_notes_transcript_suggestions_and_summary_flow(self):
        created = self.service.create_or_update_session(
            device_id="pixel-9",
            device_name="Pixel 9",
            call_id="call_3",
            provider="whatsapp",
            native_state="offhook",
            caller_label="Aman",
        )
        session_id = created["session_id"]

        notes = self.service.update_notes(session_id, "Need to confirm deadline and owner.")
        self.assertIn("deadline", notes["notes_draft"])

        transcript = self.service.add_transcript_entry(
            session_id,
            text="Can you send the draft tonight?",
            speaker="caller",
            final=True,
        )
        self.assertIn("send the draft", transcript["live_transcript"])

        with_suggestions = await self.service.refresh_suggestions(session_id)
        self.assertEqual(len(with_suggestions["live_suggestions"]), 3)
        self.assertIn(with_suggestions["suggestions_status"], {"ready", "starter"})

        ended = await self.service.end_session(session_id, final_notes="Agreed to send the draft tonight.")
        self.assertEqual(ended["status"], "ended")
        self.assertEqual(ended["summary_status"], "processing")
        for _ in range(20):
            await asyncio.sleep(0.05)
            ended = self.service.get_session(session_id)
            if ended["summary_status"] == "ready":
                break
        self.assertEqual(ended["summary_status"], "ready")
        self.assertTrue(ended["summary_text"])
        self.assertGreaterEqual(len(ended["action_items"]), 1)
        self.assertEqual(len(self.service._self_learning_service.entries), 1)

    def test_load_resets_persisted_socket_flags_and_expires_stale_live_sessions(self):
        old_ts = time.time() - (self.service.STALE_LIVE_RETENTION_SEC + 60.0)
        fresh_ts = time.time()
        self.service._sessions_path.write_text(
            json.dumps(
                [
                    {
                        "session_id": "comp_fresh",
                        "call_id": "fresh-call",
                        "device_id": "pixel-9",
                        "device_name": "Pixel 9",
                        "provider": "whatsapp",
                        "native_state": "offhook",
                        "status": "active",
                        "caller_label": "Fresh Caller",
                        "connected": True,
                        "websocket_attached": True,
                        "created_at_ts": fresh_ts,
                        "updated_at_ts": fresh_ts,
                    },
                    {
                        "session_id": "comp_stale",
                        "call_id": "stale-call",
                        "device_id": "pixel-9",
                        "device_name": "Pixel 9",
                        "provider": "whatsapp",
                        "native_state": "offhook",
                        "status": "active",
                        "caller_label": "Stale Caller",
                        "connected": False,
                        "websocket_attached": False,
                        "created_at_ts": old_ts,
                        "updated_at_ts": old_ts,
                    },
                ],
                indent=2,
            ),
            encoding="utf-8",
        )

        reloaded = AndroidCompanionService(agent_service=_FakeAgentService())
        reloaded._sessions = {}
        reloaded._sessions_path = self.service._sessions_path
        reloaded._load()

        fresh = reloaded.get_active_session("pixel-9", "fresh-call")
        stale = reloaded.get_active_session("pixel-9", "stale-call")

        self.assertIsNotNone(fresh)
        self.assertFalse(fresh["connected"])
        self.assertFalse(fresh["websocket_attached"])
        self.assertIsNone(stale)


if __name__ == "__main__":
    unittest.main()

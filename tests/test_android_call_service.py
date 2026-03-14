import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.android_call_service import AndroidCallService


class _FakeTelegramService:
    def __init__(self):
        self.messages = []

    def send_message(self, text, parse_mode=None):
        self.messages.append((text, parse_mode))
        return True


class AndroidCallServiceTests(unittest.TestCase):
    def setUp(self):
        self.telegram = _FakeTelegramService()
        self.service = AndroidCallService(
            agent_service=object(),
            chat_service=object(),
            stt_service=object(),
            voice_service=object(),
            telegram_service=self.telegram,
        )

    def test_create_outbound_session_marks_active_connecting(self):
        result = self.service.create_outbound_session(
            device_id="pixel-9",
            device_name="Pixel 9",
            question="Call me back",
        )
        self.assertEqual(result["direction"], "outbound")
        self.assertEqual(result["status"], "connecting")
        self.assertTrue(result["accepted"])
        self.assertEqual(result["question"], "Call me back")

    def test_create_inbound_session_is_ringing_and_notifies(self):
        result = self.service.create_inbound_session(
            device_id="pixel-9",
            device_name="Pixel 9",
            caller_label="Jarvis",
            question="Nightly summary ready",
        )
        self.assertEqual(result["direction"], "inbound")
        self.assertEqual(result["status"], "ringing")
        self.assertEqual(result["state"], "ringing")
        self.assertFalse(result["accepted"])
        self.assertEqual(len(self.telegram.messages), 1)

    def test_accept_reject_and_hangup_update_session_state(self):
        inbound = self.service.create_inbound_session(
            device_id="pixel-9",
            device_name="Pixel 9",
        )
        accepted = self.service.accept_session(inbound["session_id"])
        self.assertTrue(accepted["accepted"])
        self.assertEqual(accepted["status"], "connecting")

        ended = self.service.hangup_session(inbound["session_id"])
        self.assertEqual(ended["status"], "ended")
        self.assertEqual(ended["state"], "ended")

    def test_list_incoming_sessions_filters_by_device(self):
        first = self.service.create_inbound_session(device_id="pixel-9", device_name="Pixel 9")
        self.service.create_inbound_session(device_id="pixel-8", device_name="Pixel 8")
        sessions = self.service.list_incoming_sessions("pixel-9")
        self.assertEqual([item["session_id"] for item in sessions], [first["session_id"]])

    def test_new_inbound_supersedes_existing_ringing_for_same_device(self):
        first = self.service.create_inbound_session(device_id="pixel-9", device_name="Pixel 9")
        second = self.service.create_inbound_session(device_id="pixel-9", device_name="Pixel 9")
        sessions = self.service.list_incoming_sessions("pixel-9")
        self.assertEqual([item["session_id"] for item in sessions], [second["session_id"]])
        first_status = self.service.get_session(first["session_id"])
        self.assertEqual(first_status["status"], "expired")

    def test_accepting_outbound_session_is_rejected(self):
        outbound = self.service.create_outbound_session(device_id="pixel-9", device_name="Pixel 9")
        with self.assertRaises(ValueError):
            self.service.accept_session(outbound["session_id"])

    def test_invalid_device_id_is_rejected(self):
        with self.assertRaises(ValueError):
            self.service.create_inbound_session(device_id="bad device id!", device_name="Pixel 9")

    def test_stale_ringing_session_expires_on_access(self):
        inbound = self.service.create_inbound_session(device_id="pixel-9", device_name="Pixel 9")
        record = self.service._sessions[inbound["session_id"]]
        record.created_at_ts -= (self.service.RINGING_TIMEOUT_SEC + 1)
        sessions = self.service.list_incoming_sessions("pixel-9")
        self.assertEqual(sessions, [])
        expired = self.service.get_session(inbound["session_id"])
        self.assertEqual(expired["status"], "expired")

    def test_missing_session_raises_file_not_found(self):
        with self.assertRaises(FileNotFoundError):
            self.service.get_session("missing")


if __name__ == "__main__":
    unittest.main()

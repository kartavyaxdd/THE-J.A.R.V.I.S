import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.desktop_companion_service import DesktopCompanionService


class DesktopCompanionServiceTests(unittest.TestCase):
    def test_status_is_read_only_for_unknown_device(self):
        service = DesktopCompanionService()

        status = service.status("", device_id="pixel-9", device_name="Pixel 9")

        self.assertFalse(status["active"])
        self.assertFalse(status["trusted"])
        self.assertEqual(service.get_session_for_device("pixel-9"), None)

    def test_status_uses_existing_device_session_without_creating_new_one(self):
        service = DesktopCompanionService()
        created = service.create_trusted_session("pixel-9", "Pixel 9")

        status = service.status("", device_id="pixel-9", device_name="Pixel 9")

        self.assertTrue(status["active"])
        self.assertTrue(status["trusted"])
        self.assertEqual(status["session_id"], created["session_id"])
        self.assertEqual(service.get_session_for_device("pixel-9")["session_id"], created["session_id"])

    def test_execute_control_action_tolerates_null_optional_fields(self):
        service = DesktopCompanionService()
        session = service.create_trusted_session("pixel-9", "Pixel 9")

        with patch.object(service, "_run_control_script", return_value={"status": "ok", "action": "click"}) as mocked:
            result = service.execute_control_action(
                session["remote_control_token"],
                {
                    "action": "click",
                    "x": 0.5,
                    "y": 0.5,
                    "delta": None,
                    "text": None,
                    "key": None,
                    "keys": [],
                },
            )

        self.assertEqual(result["status"], "ok")
        mocked.assert_called_once()


if __name__ == "__main__":
    unittest.main()

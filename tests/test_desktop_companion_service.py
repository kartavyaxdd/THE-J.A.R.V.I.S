import sys
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()

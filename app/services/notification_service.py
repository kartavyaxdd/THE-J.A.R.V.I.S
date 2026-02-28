import logging
import platform
import subprocess
from typing import Dict, List

import requests

from config import NOTIFY_WEBHOOK_URL, NOTIFY_NTFY_TOPIC

logger = logging.getLogger("J.A.R.V.I.S")


class NotificationService:
    """
    Notification fan-out:
    1) ntfy.sh topic (free push)
    2) custom webhook
    3) local fallback (Windows beep)
    """

    def __init__(self):
        self.ntfy_topic = (NOTIFY_NTFY_TOPIC or "").strip()
        self.webhook_url = (NOTIFY_WEBHOOK_URL or "").strip()
        from app.services.telegram_service import TelegramService
        self.telegram = TelegramService()

    def _send_ntfy(self, title: str, message: str) -> bool:
        if not self.ntfy_topic:
            return False

        url = f"https://ntfy.sh/{self.ntfy_topic}"
        headers = {"Title": title, "Priority": "default"}
        try:
            response = requests.post(url, data=message.encode("utf-8"), headers=headers, timeout=10)
            response.raise_for_status()
            return True
        except Exception as e:
            logger.warning("ntfy notification failed: %s", e)
            return False

    def _send_webhook(self, title: str, message: str) -> bool:
        if not self.webhook_url:
            return False
        try:
            response = requests.post(
                self.webhook_url,
                json={"title": title, "message": message},
                timeout=10,
            )
            response.raise_for_status()
            return True
        except Exception as e:
            logger.warning("Webhook notification failed: %s", e)
            return False

    def _send_telegram(self, title: str, message: str) -> bool:
        if not self.telegram:
            return False
        return self.telegram.send_message(f"<b>{title}</b>\n{message}")

    def _local_fallback(self) -> bool:
        if platform.system().lower() != "windows":
            return False
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", "[console]::beep(880,450)"],
                capture_output=True,
                text=True,
                check=False,
                timeout=5,
            )
            return True
        except Exception:
            return False

    def send(self, title: str, message: str) -> Dict[str, object]:
        channels_used: List[str] = []

        if self._send_ntfy(title, message):
            channels_used.append("ntfy")

        if self._send_webhook(title, message):
            channels_used.append("webhook")

        if self._send_telegram(title, message):
            channels_used.append("telegram")

        if not channels_used and self._local_fallback():
            channels_used.append("local_beep")

        if not channels_used:
            channels_used.append("none")

        return {"title": title, "message": message, "channels": channels_used}

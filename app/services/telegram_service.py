import logging
import os
import time
import json
import io
from typing import Dict, Optional

import requests

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

logger = logging.getLogger("J.A.R.V.I.S")

_TELEGRAM_MAX_MESSAGE_LEN = 4096
_TELEGRAM_SAFE_MESSAGE_LEN = 3900
_RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504}


class TelegramPollingConflictError(RuntimeError):
    """Raised when another Telegram poller already owns getUpdates."""
    pass


class TelegramService:
    """
    Service to send notifications via Telegram Bot API.
    """

    def __init__(self):
        self.bot_token = TELEGRAM_BOT_TOKEN.strip()
        self.chat_id = TELEGRAM_CHAT_ID.strip()
        self._api_base = f"https://api.telegram.org/bot{self.bot_token}" if self.bot_token else ""

    def _resolve_chat_id(self, chat_id: Optional[str] = None) -> str:
        return (chat_id or self.chat_id or "").strip()

    def _api_post(
        self,
        endpoint: str,
        payload: Optional[Dict] = None,
        files: Optional[Dict] = None,
        timeout: int = 10,
        retries: int = 1,
    ) -> Dict:
        if not self.bot_token:
            return {"ok": False, "description": "Telegram bot token missing"}

        url = f"{self._api_base}/{endpoint}"
        payload = payload or {}
        last_error = "Unknown error"

        for attempt in range(retries + 1):
            try:
                if files:
                    response = requests.post(url, data=payload, files=files, timeout=timeout)
                else:
                    response = requests.post(url, json=payload, timeout=timeout)

                try:
                    data = response.json()
                except Exception:
                    data = {"ok": False, "description": response.text or f"HTTP {response.status_code}"}

                if response.status_code == 200 and data.get("ok"):
                    return data

                last_error = data.get("description") or response.text or f"HTTP {response.status_code}"
                if response.status_code == 429 and attempt < retries:
                    retry_after = int(data.get("parameters", {}).get("retry_after", 1))
                    time.sleep(max(1, retry_after))
                    continue
                if response.status_code in _RETRYABLE_HTTP_CODES and attempt < retries:
                    time.sleep(1 + attempt)
                    continue
                return {"ok": False, "description": last_error}
            except Exception as e:
                last_error = str(e)
                if attempt < retries:
                    time.sleep(1 + attempt)
                    continue
                break

        return {"ok": False, "description": last_error}

    @staticmethod
    def _split_message(text: str, max_len: int = _TELEGRAM_SAFE_MESSAGE_LEN) -> list:
        raw = (text or "").strip()
        if not raw:
            return []
        if len(raw) <= _TELEGRAM_MAX_MESSAGE_LEN:
            return [raw]

        chunks = []
        remaining = raw
        while remaining:
            if len(remaining) <= max_len:
                chunks.append(remaining)
                break

            split_idx = remaining.rfind("\n\n", 0, max_len)
            if split_idx < 1:
                split_idx = remaining.rfind("\n", 0, max_len)
            if split_idx < 1:
                split_idx = max_len

            chunk = remaining[:split_idx].strip()
            if not chunk:
                chunk = remaining[:max_len].strip()
                split_idx = max_len

            chunks.append(chunk)
            remaining = remaining[split_idx:].strip()
        return chunks

    @staticmethod
    def _is_parse_mode_error(description: str) -> bool:
        d = (description or "").lower()
        return "can't parse entities" in d or "parse entities" in d or "bad request: can't parse" in d

    def send_message(self, text: str, chat_id: str = None, parse_mode: Optional[str] = "HTML") -> bool:
        """
        Sends a message to a chat. Defaults to the configured chat_id.
        Auto-chunks long responses and falls back to plain text if parse_mode fails.
        """
        target_chat = self._resolve_chat_id(chat_id)
        if not target_chat or not self.bot_token:
            return False

        chunks = self._split_message(text)
        if not chunks:
            return False

        all_ok = True
        for chunk in chunks:
            payload = {
                "chat_id": target_chat,
                "text": chunk,
                "disable_web_page_preview": True,
            }
            if parse_mode:
                payload["parse_mode"] = parse_mode

            result = self._api_post("sendMessage", payload=payload, timeout=15, retries=1)
            if result.get("ok"):
                continue

            description = result.get("description", "")
            if parse_mode and self._is_parse_mode_error(description):
                payload.pop("parse_mode", None)
                fallback = self._api_post("sendMessage", payload=payload, timeout=15, retries=1)
                if fallback.get("ok"):
                    continue
                description = fallback.get("description", description)

            logger.warning("Telegram send_message failed: %s", description)
            all_ok = False

        return all_ok

    def send_chat_action(self, action: str = "typing", chat_id: str = None) -> bool:
        """
        Tells the user Jarvis is 'typing...' or another action.
        """
        target_chat = self._resolve_chat_id(chat_id)
        if not target_chat or not self.bot_token:
            return False

        payload = {"chat_id": target_chat, "action": action}
        result = self._api_post("sendChatAction", payload=payload, timeout=5, retries=0)
        return bool(result.get("ok"))

    def get_updates(self, offset: int = None, timeout: int = 30, allowed_updates: Optional[list] = None) -> list:
        """
        Polls for new messages.
        """
        if not self.bot_token:
            return []

        url = f"{self._api_base}/getUpdates"
        params = {"timeout": timeout}
        if offset is not None:
            params["offset"] = offset
        params["allowed_updates"] = json.dumps(allowed_updates or ["message", "edited_message"])

        try:
            response = requests.get(url, params=params, timeout=timeout + 5)
            data = response.json()
            if response.status_code == 409:
                description = data.get("description", "Telegram polling conflict")
                raise TelegramPollingConflictError(description)
            response.raise_for_status()
            if not data.get("ok"):
                logger.warning("Telegram get_updates failed: %s", data.get("description", "Unknown error"))
                return []
            return data.get("result", [])
        except TelegramPollingConflictError:
            raise
        except Exception as e:
            logger.warning("Telegram get_updates failed: %s", e)
            return []

    def get_me(self) -> Dict:
        """Return bot identity info from Telegram (getMe)."""
        if not self.bot_token:
            return {"ok": False, "error": "bot token missing"}
        try:
            resp = requests.get(f"{self._api_base}/getMe", timeout=10)
            data = resp.json()
            if resp.status_code != 200 or not data.get("ok"):
                return {"ok": False, "error": data.get("description", f"HTTP {resp.status_code}")}
            return {"ok": True, "result": data.get("result", {})}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def check_status(self) -> Dict:
        """Operational status summary for diagnostics / health endpoints."""
        target_chat = self._resolve_chat_id()
        me = self.get_me()
        return {
            "configured": bool(self.bot_token and target_chat),
            "bot_token_set": bool(self.bot_token),
            "chat_id_set": bool(target_chat),
            "bot_reachable": bool(me.get("ok")),
            "bot_info": me.get("result", {}) if me.get("ok") else {},
            "error": me.get("error", "") if not me.get("ok") else "",
        }

    def get_file_path(self, file_id: str) -> str:
        """
        Gets the file path on Telegram's servers from a file_id.
        """
        if not file_id:
            return None
        result = self._api_post("getFile", payload={"file_id": file_id}, timeout=10, retries=1)
        if not result.get("ok"):
            logger.error("Failed to get Telegram file path: %s", result.get("description", "Unknown error"))
            return None
        return result.get("result", {}).get("file_path")

    def download_file(self, file_path: str, local_path: str) -> bool:
        """
        Downloads a file from Telegram given its Telegram-server path.
        """
        if not self.bot_token or not file_path or not local_path:
            return False
        url = f"https://api.telegram.org/file/bot{self.bot_token}/{file_path}"
        try:
            local_dir = os.path.dirname(local_path)
            if local_dir:
                os.makedirs(local_dir, exist_ok=True)

            with requests.get(url, stream=True, timeout=30) as r:
                r.raise_for_status()
                with open(local_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
            return True
        except Exception as e:
            logger.error("Failed to download Telegram file: %s", e)
            return False

    def send_photo(self, photo_path: str, caption: str = None, chat_id: str = None) -> bool:
        """
        Sends a photo to a chat. Defaults to the configured chat_id.
        """
        target_chat = self._resolve_chat_id(chat_id)
        if not self.bot_token or not target_chat:
            logger.warning("Telegram send_photo: missing bot token or chat ID")
            return False

        if not os.path.exists(photo_path):
            logger.warning("Telegram send_photo: file not found: %s", photo_path)
            return False

        payload = {"chat_id": target_chat}
        if caption:
            payload["caption"] = caption[:1024]
            payload["parse_mode"] = "HTML"

        try:
            with open(photo_path, "rb") as photo:
                result = self._api_post(
                    "sendPhoto",
                    payload=payload,
                    files={"photo": photo},
                    timeout=30,
                    retries=1,
                )
                if result.get("ok"):
                    logger.info("Photo sent successfully to %s", target_chat)
                    return True
                logger.warning("Telegram send_photo failed: %s", result.get("description", "Unknown error"))
                return False
        except Exception as e:
            logger.warning("Telegram send_photo failed: %s", e)
            return False

    def send_document(self, document_path: str, caption: str = None, chat_id: str = None) -> bool:
        """
        Sends a document (any file) to a chat. Defaults to the configured chat_id.
        """
        target_chat = self._resolve_chat_id(chat_id)
        if not self.bot_token or not target_chat:
            logger.warning("Telegram send_document: missing bot token or chat ID")
            return False

        if not os.path.exists(document_path):
            logger.warning("Telegram send_document: file not found: %s", document_path)
            return False

        payload = {"chat_id": target_chat}
        if caption:
            payload["caption"] = caption[:1024]
            payload["parse_mode"] = "HTML"

        try:
            with open(document_path, "rb") as document:
                result = self._api_post(
                    "sendDocument",
                    payload=payload,
                    files={"document": document},
                    timeout=60,
                    retries=1,
                )
                if result.get("ok"):
                    logger.info("Document sent successfully to %s", target_chat)
                    return True
                logger.warning("Telegram send_document failed: %s", result.get("description", "Unknown error"))
                return False
        except Exception as e:
            logger.warning("Telegram send_document failed: %s", e)
            return False

    def send_audio_bytes(
        self,
        audio_bytes: bytes,
        filename: str = "reply.mp3",
        caption: str = None,
        chat_id: str = None,
        title: str = None,
        performer: str = None,
    ) -> bool:
        """
        Send audio bytes as an audio message (MP3).
        Note: This uses sendAudio (not sendVoice), so it appears as an audio file.
        """
        target_chat = self._resolve_chat_id(chat_id)
        if not self.bot_token or not target_chat:
            logger.warning("Telegram send_audio_bytes: missing bot token or chat ID")
            return False

        if not audio_bytes:
            logger.warning("Telegram send_audio_bytes: empty audio payload")
            return False

        payload = {"chat_id": target_chat}
        if caption:
            payload["caption"] = caption[:1024]
            payload["parse_mode"] = "HTML"
        if title:
            payload["title"] = title[:256]
        if performer:
            payload["performer"] = performer[:256]

        try:
            bio = io.BytesIO(audio_bytes)
            files = {"audio": (filename, bio, "audio/mpeg")}
            result = self._api_post(
                "sendAudio",
                payload=payload,
                files=files,
                timeout=60,
                retries=1,
            )
            if result.get("ok"):
                logger.info("Audio sent successfully to %s", target_chat)
                return True
            logger.warning("Telegram send_audio_bytes failed: %s", result.get("description", "Unknown error"))
            return False
        except Exception as e:
            logger.warning("Telegram send_audio_bytes failed: %s", e)
            return False

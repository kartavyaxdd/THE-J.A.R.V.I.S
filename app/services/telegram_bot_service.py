import os
import logging
import threading
import time
import traceback
from typing import Optional

from app.services.agent_service import AgentService
from app.services.settings_service import SettingsService
from app.services.telegram_service import TelegramPollingConflictError, TelegramService
from app.services.vision_service import VisionService
from app.services.screen_service import ScreenService

logger = logging.getLogger("J.A.R.V.I.S")


class TelegramBotService:
    """
    Background service that polls Telegram for new messages and routes them to AgentService.
    Supports text, voice notes, photos, and command shortcuts (/start, /help, /screen).
    """

    def __init__(
        self,
        agent_service: AgentService,
        telegram_service: TelegramService,
        vision_service: Optional[VisionService] = None,
        stt_service: Optional[object] = None,
        tts_service: Optional[object] = None,
        screen_service: Optional[ScreenService] = None,
    ):
        self.agent_service = agent_service
        self.telegram_service = telegram_service
        self.vision_service = vision_service
        self.stt_service = stt_service
        self.tts_service = tts_service
        self.screen_service = screen_service

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_update_id = 0
        self._conflict_backoff_until = 0.0
        self._last_conflict_log_at = 0.0

        # Temp dir for downloads
        self._temp_dir = os.path.join(os.getcwd(), "tmp", "telegram")
        os.makedirs(self._temp_dir, exist_ok=True)

        # Local log for debugging
        self._log_file = os.path.join(os.getcwd(), "tg_bot.log")

    def _log(self, msg: str):
        with open(self._log_file, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {msg}\n")
        logger.info(msg)

    def start(self):
        """Start the background polling thread."""
        if self._thread and self._thread.is_alive():
            return

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="telegram-bot", daemon=True)
        self._thread.start()
        self._log("Telegram Bot Service started.")

    def stop(self):
        """Stop the background polling thread."""
        self._stop_event.set()
        self._log("Telegram Bot Service stopping...")
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)
        self._thread = None

    def _run_loop(self):
        """Main polling loop."""
        self._log("Telegram Bot polling loop entered.")

        while not self._stop_event.is_set():
            try:
                if self._conflict_backoff_until > time.time():
                    time.sleep(1)
                    continue
                updates = self.telegram_service.get_updates(offset=self._last_update_id + 1, timeout=20)
                if updates:
                    self._log(f"Received {len(updates)} updates")
                for update in updates:
                    self._last_update_id = max(self._last_update_id, update.get("update_id", 0))
                    self._handle_update(update)
            except TelegramPollingConflictError as e:
                now = time.time()
                self._conflict_backoff_until = now + 60
                if now - self._last_conflict_log_at >= 60:
                    self._log(f"Telegram polling conflict detected; backing off for 60s: {e}")
                    self._last_conflict_log_at = now
                time.sleep(1)
            except Exception as e:
                self._log(f"Error in Telegram Bot loop: {e}")
                time.sleep(5)

            time.sleep(0.5)

    def _handle_update(self, update: dict):
        """Process one Telegram update."""
        message = update.get("message") or update.get("edited_message")
        if not message:
            return

        sender = message.get("from", {}) or {}
        if sender.get("is_bot"):
            return

        chat = message.get("chat", {})
        chat_id = str(chat.get("id"))
        text = message.get("text")
        voice = message.get("voice")
        photo = message.get("photo")
        document = message.get("document")
        caption = message.get("caption", "")
        voice_input = bool(voice)

        self._log(
            f"Update from {chat_id}: text={bool(text)}, voice={bool(voice)}, photo={bool(photo)}, document={bool(document)}"
        )

        # Command shortcuts
        if text and text.strip().startswith("/"):
            if self._handle_command(chat_id, text.strip()):
                return

        user_request = ""

        # 1. Handle Voice (Whisper STT)
        if voice:
            if not getattr(self, "stt_service", None):
                self.telegram_service.send_message("Voice notes are currently disabled (STT service not loaded).", chat_id)
                return

            file_id = voice.get("file_id")
            user_request = self._process_voice(file_id, chat_id)
            if not user_request:
                return  # Error handled in _process_voice

        # 2. Handle Photo (Vision Llama/Llava)
        elif photo:
            if not getattr(self, "vision_service", None):
                self.telegram_service.send_message("Image analysis is currently disabled (Vision service not loaded).", chat_id)
                return

            # Use the highest resolution photo (last in the list)
            file_id = photo[-1].get("file_id")
            description = self._process_photo(file_id, chat_id, caption or "")
            if not description:
                return

            # Combine vision description with any user caption
            user_request = f"[USER SENT AN IMAGE]\nVision Analysis: {description}"
            if caption:
                user_request += f"\nUser's question/caption: {caption}"

        # 3. Handle image document (sent as file)
        elif document and (document.get("mime_type", "").startswith("image/")):
            if not getattr(self, "vision_service", None):
                self.telegram_service.send_message("Image analysis is currently disabled (Vision service not loaded).", chat_id)
                return
            file_id = document.get("file_id")
            description = self._process_photo(file_id, chat_id, caption or "")
            if not description:
                return
            filename = document.get("file_name", "image")
            user_request = f"[USER SENT IMAGE DOCUMENT: {filename}]\nVision Analysis: {description}"
            if caption:
                user_request += f"\nUser's question/caption: {caption}"

        # 4. Handle regular text
        elif text:
            user_request = text

        # 5. Non-image documents
        elif document:
            filename = document.get("file_name", "document")
            mime = document.get("mime_type", "unknown")
            size = document.get("file_size", 0)
            user_request = (
                f"[USER SENT A DOCUMENT]\n"
                f"Name: {filename}\n"
                f"MIME: {mime}\n"
                f"Size bytes: {size}\n"
                f"Caption: {caption or '(none)'}"
            )

        if not user_request:
            return

        logger.info("Telegram request from %s: %s", chat_id, user_request[:100] + "..." if len(user_request) > 100 else user_request)

        # Show 'typing' action while processing
        self.telegram_service.send_chat_action("typing", chat_id)

        try:
            session_id = f"tg_{chat_id}"
            result = self.agent_service.execute(
                session_id=session_id,
                user_request=user_request,
                approved=True,
            )

            response_text = result.get("response", "I'm sorry, I couldn't process that.")

            # Format code blocks for Telegram (use ``` properly)
            response_text = self._format_for_telegram(response_text)

            # If the user sent a voice note, optionally reply with TTS audio.
            if voice_input and self._telegram_voice_replies_enabled() and self.tts_service:
                if self._send_voice_reply(response_text, chat_id):
                    return

            # Send response with intelligent chunking (Telegram limit: 4096 chars)
            self._send_chunked_message(response_text, chat_id)

        except Exception as e:
            logger.error("Failed to process Telegram message: %s\n%s", e, traceback.format_exc())
            self.telegram_service.send_message("I encountered an error processing your request.", chat_id)

    def _format_for_telegram(self, text: str) -> str:
        """Format response for Telegram - clean, mobile-optimized."""
        if not text:
            return text
        # Ensure code blocks use triple backticks
        text = text.replace("```python", "```").replace("```js", "```")
        return text

    def _send_chunked_message(self, text: str, chat_id: str, max_length: int = 4000):
        """Send long messages in chunks without splitting mid-thought."""
        if not text:
            return
        
        if len(text) <= max_length:
            self.telegram_service.send_message(text, chat_id)
            return
        
        # Split intelligently at paragraph or sentence boundaries
        chunks = []
        current = ""
        
        for paragraph in text.split("\n\n"):
            if len(current) + len(paragraph) + 2 <= max_length:
                current += paragraph + "\n\n"
            else:
                if current:
                    chunks.append(current.strip())
                # If single paragraph is too long, split by sentences
                if len(paragraph) > max_length:
                    sentences = paragraph.split(". ")
                    for sentence in sentences:
                        if len(current) + len(sentence) + 2 <= max_length:
                            current += sentence + ". "
                        else:
                            if current:
                                chunks.append(current.strip())
                            current = sentence + ". "
                else:
                    current = paragraph + "\n\n"
        
        if current:
            chunks.append(current.strip())
        
        # Send chunks
        for i, chunk in enumerate(chunks):
            if len(chunks) > 1:
                footer = f"\n\n[{i+1}/{len(chunks)}]" if i < len(chunks)-1 else "\n\n[continued]"
                self.telegram_service.send_message(chunk + footer, chat_id)
            else:
                self.telegram_service.send_message(chunk, chat_id)

    def _telegram_voice_replies_enabled(self) -> bool:
        try:
            return bool(SettingsService.get().get_value("telegram_voice_replies", False))
        except Exception:
            return False

    @staticmethod
    def _truncate_for_voice(text: str, max_chars: int = 800) -> str:
        """Keep voice replies short to avoid long TTS runs."""
        raw = (text or "").strip()
        if len(raw) <= max_chars:
            return raw
        # Try to cut at a sentence boundary.
        for sep in [". ", "? ", "! "]:
            idx = raw.find(sep)
            if 0 < idx < max_chars:
                return raw[: idx + 1].strip()
        return raw[:max_chars].rstrip() + "..."

    def _send_voice_reply(self, response_text: str, chat_id: str) -> bool:
        """Generate TTS audio and send to Telegram as an audio message."""
        try:
            trimmed = self._truncate_for_voice(response_text)
            if not trimmed:
                return False
            self.telegram_service.send_chat_action("upload_audio", chat_id)

            # Synthesize MP3 via TTS service (async).
            import asyncio
            mp3 = asyncio.run(self.tts_service.synthesize(trimmed))
            if not mp3:
                return False

            return self.telegram_service.send_audio_bytes(
                mp3,
                filename="jarvis_reply.mp3",
                chat_id=chat_id,
                title="Jarvis Reply",
            )
        except Exception as e:
            logger.warning("Failed to send voice reply: %s", e)
            return False

    def _handle_command(self, chat_id: str, text: str) -> bool:
        """
        Handle bot commands.
        Returns True if this was a command and was handled.
        """
        parts = text.split(maxsplit=1)
        command = parts[0].split("@")[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if command == "/start":
            self.telegram_service.send_message(
                "Jarvis is online.\n"
                "Commands:\n"
                "/help - show command list\n"
                "/screen [question] - analyze your current PC screen\n\n"
                "You can also send text, voice notes, images, or image documents.",
                chat_id,
            )
            return True

        if command == "/help":
            self.telegram_service.send_message(
                "Available commands:\n"
                "/start - quick intro\n"
                "/help - this help message\n"
                "/screen [question] - capture and analyze current desktop screen\n\n"
                "You can also send normal chat messages, voice notes, and images.",
                chat_id,
            )
            return True

        if command == "/screen":
            question = arg or "What is on this screen? Summarize key windows, text, and actionable items."
            self._analyze_current_screen(chat_id, question)
            return True

        self.telegram_service.send_message("Unknown command. Use /help for available commands.", chat_id)
        return True

    def _process_voice(self, file_id: str, chat_id: str) -> Optional[str]:
        """Downloads and transcribes a voice note."""
        self.telegram_service.send_chat_action("record_voice", chat_id)

        file_path = self.telegram_service.get_file_path(file_id)
        if not file_path:
            self.telegram_service.send_message("Failed to retrieve voice file details.", chat_id)
            return None

        local_path = os.path.join(self._temp_dir, f"voice_{file_id}.oga")
        if self.telegram_service.download_file(file_path, local_path):
            try:
                text = self.transcribe_file(local_path)
                if os.path.exists(local_path):
                    os.remove(local_path)
                if not text or not text.strip():
                    self.telegram_service.send_message("I couldn't hear enough speech in that voice note. Please try again.", chat_id)
                    return None
                return text
            except Exception as e:
                logger.error("STT transcription failed: %s", e)
                self.telegram_service.send_message("Failed to transcribe your voice note.", chat_id)
                if os.path.exists(local_path):
                    os.remove(local_path)
                return None
        else:
            self.telegram_service.send_message("Failed to download voice note.", chat_id)
            return None

    def transcribe_file(self, file_path: str) -> str:
        """
        Transcribe an audio file using STT service.
        Prefers file-native transcription (Groq direct upload), with legacy fallbacks.
        """
        try:
            if hasattr(self.stt_service, "transcribe_file"):
                text, _, _ = self.stt_service.transcribe_file(file_path)
                return (text or "").strip()

            import numpy as np

            # Legacy fallback path for STT implementations that only expose numpy/raw PCM methods.
            try:
                import torchaudio
                waveform, sample_rate = torchaudio.load(file_path)
                audio_data = waveform.mean(dim=0).numpy().astype(np.float32) if waveform.shape[0] > 1 else waveform.squeeze().numpy().astype(np.float32)
                text, _, _ = self.stt_service.transcribe_numpy(audio_data, sample_rate)
                return text
            except ImportError:
                import soundfile as sf
                audio_data, sample_rate = sf.read(file_path)
                if len(audio_data.shape) > 1:
                    audio_data = audio_data.mean(axis=1)
                if hasattr(self.stt_service, "transcribe_numpy"):
                    text, _, _ = self.stt_service.transcribe_numpy(audio_data.astype(np.float32), sample_rate)
                else:
                    audio_int16 = (audio_data * 32767).astype(np.int16).tobytes()
                    text, _, _ = self.stt_service.transcribe(audio_int16, sample_rate)
                return text
        except Exception as e:
            logger.error("Error transcribing file %s: %s", file_path, e)
            return None

    def _process_photo(self, file_id: str, chat_id: str, user_prompt: str = "") -> Optional[str]:
        """Downloads and analyzes a photo."""
        self.telegram_service.send_chat_action("upload_photo", chat_id)

        file_path = self.telegram_service.get_file_path(file_id)
        if not file_path:
            self.telegram_service.send_message("Failed to retrieve photo details.", chat_id)
            return None

        local_path = os.path.join(self._temp_dir, f"photo_{file_id}.jpg")
        if self.telegram_service.download_file(file_path, local_path):
            try:
                prompt = user_prompt.strip() or "Describe this image clearly. Include visible text, key objects, and likely context."
                description = self.vision_service.describe_image_file(local_path, prompt=prompt)
                # Cleanup temp file
                os.remove(local_path)
                return description
            except Exception as e:
                logger.error("Vision analysis failed: %s", e)
                self.telegram_service.send_message("Failed to analyze the photo.", chat_id)
                if os.path.exists(local_path):
                    os.remove(local_path)
                return None
        else:
            self.telegram_service.send_message("Failed to download photo.", chat_id)
            return None

    def _analyze_current_screen(self, chat_id: str, question: str) -> None:
        """Capture and analyze the current PC screen, then send result to Telegram."""
        if not self.screen_service:
            self.telegram_service.send_message("Screen awareness is not available right now (screen service not loaded).", chat_id)
            return
        if not self.vision_service:
            self.telegram_service.send_message("Screen awareness is not available right now (vision service not loaded).", chat_id)
            return

        self.telegram_service.send_chat_action("typing", chat_id)
        screenshot = self.screen_service.take_screenshot()
        if screenshot.get("status") != "ok":
            self.telegram_service.send_message(
                f"Couldn't capture the screen: {screenshot.get('error', 'unknown error')}",
                chat_id,
            )
            return

        screenshot_path = screenshot.get("path", "")
        window = self.screen_service.get_active_window()
        process = window.get("process_name", "Unknown")
        title = window.get("title", "")
        context = f"Active window process: {process}. Active window title: {title or '(none)'}."

        prompt = (
            f"{question.strip()}\n\n"
            "This image is a live desktop screenshot. "
            "Prioritize visible text, open apps/windows, user intent, and the next 1-3 useful actions.\n"
            f"{context}"
        )

        description = self.vision_service.describe_image_file(screenshot_path, prompt=prompt)
        caption = f"Screen capture | {process}" + (f" | {title[:80]}" if title else "")
        self.telegram_service.send_photo(screenshot_path, caption=caption, chat_id=chat_id)
        self.telegram_service.send_message(description, chat_id=chat_id)

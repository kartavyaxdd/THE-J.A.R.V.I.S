"""
Browser Voice Call Session
==========================
WebSocket voice session handler for browser-mic always-listening mode.

Protocol (JSON):
- client -> server: start, stop, audio_chunk, interrupt
- server -> client: state, wake_word, partial_transcript, final_transcript, response_text, audio_chunk, error, ping
"""

from __future__ import annotations

import asyncio
import base64
import math
import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

import numpy as np

from config import VOICE_SAMPLE_RATE, VOICE_WAKE_WORD
from app.services.conversation_routing import should_use_full_agent
from app.services.vad_service import VADService, VADEvent

logger = logging.getLogger("J.A.R.V.I.S")


SendEvent = Callable[[dict], Awaitable[None]]


@dataclass
class BrowserVoiceSettings:
    wake_word: str = VOICE_WAKE_WORD
    silence_ms: int = 700
    continuous_mode: bool = True


class BrowserVoiceCallSession:
    """
    Per-websocket voice session.
    Uses VAD + STT wake detection, and runs agent + TTS for spoken responses.
    """

    FRAME_SAMPLES = 512  # 32ms @ 16kHz
    MIN_UTTERANCE_SEC = 0.30
    WAKE_COOLDOWN_SEC = 1.8
    FINAL_DEDUPE_WINDOW_SEC = 2.5
    FINAL_DEDUPE_MIN_CHARS = 4
    STOP_LISTENING_PHRASES = (
        "stop listening",
        "stop listening jarvis",
        "jarvis stop listening",
        "stop hearing",
        "stop voice",
        "disable voice",
        "go offline",
        "stop wake word",
        "turn off listening",
        "dont listen",
        "don't listen",
        "be quiet",
    )
    STOP_SPEAKING_PHRASES = (
        "shut up",
        "stop talking",
        "stop speaking",
        "be quiet",
        "quiet",
        "enough",
    )

    def __init__(
        self,
        send_event: SendEvent,
        *,
        agent_service: Any,
        chat_service: Any,
        stt_service: Any,
        voice_service: Any,
        settings: BrowserVoiceSettings,
        session_id: str,
    ):
        self._send_event_raw = send_event
        self._agent = agent_service
        self._chat = chat_service
        self._stt = stt_service
        self._voice = voice_service
        self._settings = settings
        self._session_id = session_id

        self._vad = VADService()
        self._active = False
        self._state = "off"

        self._speech_buffer: list[np.ndarray] = []
        self._speech_started = False
        frame_ms = (self.FRAME_SAMPLES / VOICE_SAMPLE_RATE) * 1000.0
        self._silence_frames_needed = max(1, int(math.ceil(self._settings.silence_ms / frame_ms)))
        self._silence_frames = 0

        self._last_wake_at = 0.0
        self._ignore_wake_until = 0.0
        self._last_final_text = ""
        self._last_final_at = 0.0

        self._speak_task: Optional[asyncio.Task] = None
        self._transport_closed = False

    async def start(self):
        self._active = True
        await self._set_state("idle")

    async def stop(self):
        self._active = False
        await self._cancel_speaking()
        self._clear_buffers()
        self._vad.reset()
        await self._set_state("off")

    async def interrupt(self):
        await self._cancel_speaking()
        self._clear_buffers()
        self._vad.reset()
        if self._active:
            await self._set_state("listening")

    async def handle_audio_chunk(self, pcm_bytes: bytes):
        if not self._active or not pcm_bytes:
            return

        # Ignore capture while processing model response.
        if self._state == "processing":
            return

        pcm = np.frombuffer(pcm_bytes, dtype=np.int16)
        if pcm.size == 0:
            return
        audio = pcm.astype(np.float32) / 32768.0

        # Process in VAD frame size windows.
        idx = 0
        total = audio.size
        while idx + self.FRAME_SAMPLES <= total:
            frame = audio[idx : idx + self.FRAME_SAMPLES]
            idx += self.FRAME_SAMPLES
            await self._handle_frame(frame)

    async def _handle_frame(self, frame: np.ndarray):
        vad_event = self._vad.process_frame(frame)
        is_speech = vad_event in (VADEvent.SPEECH_START, VADEvent.SPEECH_CONTINUE)

        if self._state == "speaking" and is_speech:
            # Barge-in support.
            await self._send_event({"type": "interrupted"})
            await self.interrupt()
            return

        if self._state in ("idle", "wake"):
            await self._handle_idle_frame(frame, vad_event)
            return

        if self._state == "listening":
            await self._handle_listening_frame(frame, vad_event)
            return

    async def _handle_idle_frame(self, frame: np.ndarray, vad_event: VADEvent):
        if vad_event in (VADEvent.SPEECH_START, VADEvent.SPEECH_CONTINUE):
            self._speech_started = True
            self._silence_frames = 0
            self._speech_buffer.append(frame.copy())
            return

        if self._speech_started:
            self._silence_frames += 1
            self._speech_buffer.append(frame.copy())
        if self._speech_started and self._silence_frames >= self._silence_frames_needed:
            audio = self._pop_buffer_audio()
            self._speech_started = False
            self._silence_frames = 0
            if audio is None:
                return
            await self._detect_wake(audio)

    async def _handle_listening_frame(self, frame: np.ndarray, vad_event: VADEvent):
        if vad_event in (VADEvent.SPEECH_START, VADEvent.SPEECH_CONTINUE):
            self._speech_started = True
            self._silence_frames = 0
            self._speech_buffer.append(frame.copy())
            return

        if self._speech_started:
            self._silence_frames += 1
            self._speech_buffer.append(frame.copy())
        if self._speech_started and self._silence_frames >= self._silence_frames_needed:
            audio = self._pop_buffer_audio()
            self._speech_started = False
            self._silence_frames = 0
            if audio is None:
                return
            await self._process_utterance(audio)

    def _pop_buffer_audio(self) -> Optional[np.ndarray]:
        if not self._speech_buffer:
            return None
        audio = np.concatenate(self._speech_buffer)
        self._speech_buffer.clear()
        min_samples = int(VOICE_SAMPLE_RATE * self.MIN_UTTERANCE_SEC)
        if audio.size < min_samples:
            return None
        return audio

    def _clear_buffers(self):
        self._speech_buffer.clear()
        self._speech_started = False
        self._silence_frames = 0

    async def _detect_wake(self, audio: np.ndarray):
        now = time.time()
        if now < self._ignore_wake_until:
            return
        if (now - self._last_wake_at) < self.WAKE_COOLDOWN_SEC:
            return

        try:
            text, lang = await asyncio.to_thread(
                self._stt.auto_transcribe,
                audio,
                VOICE_SAMPLE_RATE,
                "en",
                "jarvis, hey jarvis",
            )
            text_norm = (text or "").strip().lower()
            if not text_norm:
                return

            if self._wake_matches(text_norm):
                self._last_wake_at = now
                await self._set_state("wake")
                await self._send_event({"type": "wake_word", "transcript": text_norm, "language": lang or "en"})
                await self._set_state("listening")

                # If user already said a command with the wake phrase, execute it immediately.
                inline_command = self._extract_inline_command(text_norm)
                if inline_command:
                    await self._handle_final_text(inline_command, lang or "en")
        except Exception as e:
            logger.warning("Wake detection failed: %s", e)
            await self._send_event({"type": "error", "message": f"Wake detection failed: {e}"})

    def _wake_matches(self, text: str) -> bool:
        wake = (self._settings.wake_word or VOICE_WAKE_WORD).strip().lower()
        if not wake:
            wake = "jarvis"
        if wake in text:
            return True
        # common close variants to reduce misses
        aliases = {"jarvis", "jarviss", "jarv", "jervis", "hey jarvis"}
        return any(a in text for a in aliases)

    async def _process_utterance(self, audio: np.ndarray):
        await self._set_state("processing")

        try:
            text, lang = await asyncio.to_thread(self._stt.auto_transcribe, audio, VOICE_SAMPLE_RATE)
            final_text = (text or "").strip()
        except Exception as e:
            await self._send_event({"type": "error", "message": f"STT timeout/failure: {e}"})
            await self._set_state("listening")
            return

        if not final_text:
            await self._set_state("listening")
            return

        await self._handle_final_text(final_text, lang or "en")

    async def _handle_final_text(self, final_text: str, language: str):
        final_text = (final_text or "").strip()
        if not final_text:
            await self._set_state("listening")
            return

        now = time.time()
        if (
            len(final_text) >= self.FINAL_DEDUPE_MIN_CHARS
            and final_text.lower() == self._last_final_text.lower()
            and (now - self._last_final_at) <= self.FINAL_DEDUPE_WINDOW_SEC
        ):
            await self._send_event({"type": "partial_transcript", "text": final_text, "language": language})
            await self._send_event({"type": "final_transcript", "text": final_text, "language": language, "deduped": True})
            await self._set_state("listening")
            return

        self._last_final_text = final_text
        self._last_final_at = now

        await self._send_event({"type": "partial_transcript", "text": final_text, "language": language})
        await self._send_event({"type": "final_transcript", "text": final_text, "language": language})

        if self._is_stop_listening_command(final_text):
            await self._send_event({"type": "response_text", "text": "Okay. Stopping voice listening."})
            await self.stop()
            return
        if self._is_stop_speaking_command(final_text):
            await self._send_event({"type": "response_text", "text": "Okay. I will be quiet."})
            await self.interrupt()
            return

        use_full_agent = should_use_full_agent(final_text)
        try:
            if use_full_agent:
                await self._set_state("using_full_jarvis")
                result = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._agent.execute,
                        session_id=self._session_id,
                        user_request=final_text,
                        approved=True,
                        notify_on_complete=False,
                    ),
                    timeout=30.0,
                )
                response_text = (result or {}).get("response", "") or "I couldn't process that."
            else:
                await self._set_state("thinking_fast")
                response_text = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._chat.process_message_fast_chat,
                        self._session_id,
                        final_text,
                    ),
                    timeout=12.0,
                )
                response_text = response_text or "I couldn't process that."
        except asyncio.TimeoutError:
            response_text = "I took too long to process that. Please try again."
            await self._send_event({"type": "error", "message": "Conversation processing timeout"})
        except Exception as e:
            response_text = "I encountered an error while processing your request."
            await self._send_event({"type": "error", "message": f"Conversation processing failed: {e}"})

        await self._send_event({"type": "response_text", "text": response_text})
        await self._speak_response(response_text)

    def _is_stop_listening_command(self, text: str) -> bool:
        normalized = (text or "").strip().lower()
        if not normalized:
            return False
        # High precision intent check for disabling always-listening.
        return any(phrase in normalized for phrase in self.STOP_LISTENING_PHRASES)

    def _is_stop_speaking_command(self, text: str) -> bool:
        normalized = (text or "").strip().lower()
        if not normalized:
            return False
        return any(phrase in normalized for phrase in self.STOP_SPEAKING_PHRASES)

    def _extract_inline_command(self, text: str) -> str:
        """
        Extract command spoken in the same utterance as wake word.
        Example: "jarvis what's the weather" -> "what's the weather"
        """
        normalized = (text or "").strip().lower()
        if not normalized:
            return ""

        candidates = ("hey jarvis", "jarvis", "jervis", "jarviss", "jarv")
        # Remove first matching wake token and common separators.
        for token in candidates:
            idx = normalized.find(token)
            if idx == -1:
                continue
            after = normalized[idx + len(token):].strip(" ,.!?;:-")
            if after and len(after) >= 2:
                return after
        return ""

    async def _speak_response(self, text: str):
        await self._cancel_speaking()
        await self._set_state("speaking")

        async def _run():
            try:
                mp3 = await self._voice.get_tts_audio(text)
                if not mp3:
                    await self._send_event({"type": "error", "message": "TTS failure: empty audio"})
                else:
                    b64 = base64.b64encode(mp3).decode("ascii")
                    await self._send_event({"type": "audio_chunk", "audio": b64, "done": True})
            except asyncio.CancelledError:
                return
            except Exception as e:
                await self._send_event({"type": "error", "message": f"TTS failure: {e}"})
            finally:
                # Brief wake suppression prevents self-trigger from speaker leakage.
                self._ignore_wake_until = time.time() + self.WAKE_COOLDOWN_SEC
                if self._active:
                    if self._settings.continuous_mode:
                        await self._set_state("listening")
                    else:
                        await self._set_state("idle")

        self._speak_task = asyncio.create_task(_run())
        await self._speak_task

    async def _cancel_speaking(self):
        if self._speak_task and not self._speak_task.done():
            self._speak_task.cancel()
            try:
                await self._speak_task
            except asyncio.CancelledError:
                pass
        self._speak_task = None

    async def _set_state(self, state: str):
        if self._state == state:
            return
        self._state = state
        await self._send_event({"type": "state", "state": state})

    async def _send_event(self, payload: dict):
        if self._transport_closed:
            return
        try:
            await self._send_event_raw(payload)
        except asyncio.CancelledError:
            raise
        except RuntimeError as exc:
            message = str(exc)
            if "websocket.send" in message or "websocket.close" in message or "response already completed" in message:
                self._transport_closed = True
                logger.debug("Voice websocket already closed while sending event: %s", payload.get("type"))
                return
            raise
        except Exception as exc:
            message = str(exc).lower()
            if any(token in message for token in ("closed", "disconnect", "going away", "broken pipe", "reset by peer")):
                self._transport_closed = True
                logger.debug("Voice websocket transport closed while sending event: %s", payload.get("type"))
                return
            raise

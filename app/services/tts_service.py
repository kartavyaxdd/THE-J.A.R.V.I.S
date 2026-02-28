"""
Text-to-Speech Service — edge-tts + pygame
============================================
Generates speech audio using Microsoft Edge's neural TTS voices,
then plays it through the speakers via pygame.mixer.
Supports instant interruption (stop mid-sentence).

Text preprocessing cleans markdown/code artifacts so spoken output
sounds natural and conversational.
"""

import asyncio
import io
import logging
import re
import threading
from typing import Optional

from config import VOICE_TTS_VOICE

logger = logging.getLogger("J.A.R.V.I.S")

# Voices ranked by conversational naturalness (fallback chain)
_NATURAL_VOICES = [
    "en-US-AndrewMultilingualNeural",
    "en-US-BrianMultilingualNeural",
    "en-GB-RyanNeural",
]


def _clean_for_speech(text: str) -> str:
    """Strip markdown/code artifacts so TTS reads naturally."""
    t = text.strip()
    t = re.sub(r"```[\s\S]*?```", "", t)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    t = re.sub(r"\*{1,3}(.+?)\*{1,3}", r"\1", t)
    t = re.sub(r"_{1,3}(.+?)_{1,3}", r"\1", t)
    t = re.sub(r"^#{1,6}\s+", "", t, flags=re.MULTILINE)
    t = re.sub(r"^\s*[-*]\s+", "", t, flags=re.MULTILINE)
    t = re.sub(r"^\s*\d+\.\s+", "", t, flags=re.MULTILINE)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"https?://\S+", "a link", t)
    t = re.sub(r"\n{2,}", ". ", t)
    t = re.sub(r"\n", ", ", t)
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip()


class TTSService:
    """Generate and play speech using edge-tts with natural prosody."""

    def __init__(self, voice: Optional[str] = None):
        self._voice = voice or VOICE_TTS_VOICE
        self._mixer_ready = False
        self._lock = threading.Lock()
        self._current_file: Optional[str] = None
        self._rate = "+0%"
        self._pitch = "+0Hz"

    def set_voice(self, voice: str) -> None:
        """Hot-swap the TTS voice without restarting the service."""
        if voice and voice != self._voice:
            self._voice = voice
            logger.info("TTS voice changed to: %s", voice)

    def set_prosody(self, rate: str = "+0%", pitch: str = "+0Hz") -> None:
        """Adjust speech rate and pitch (e.g. rate='+5%', pitch='-2Hz')."""
        self._rate = rate
        self._pitch = pitch

    @staticmethod
    def list_natural_voices() -> list[str]:
        """Return ranked list of recommended conversational voices."""
        return list(_NATURAL_VOICES)

    # ------------------------------------------------------------------
    # Lazy init pygame.mixer (avoids import-time side-effects)
    # ------------------------------------------------------------------
    def _ensure_mixer(self):
        if self._mixer_ready:
            return
        try:
            import pygame
            pygame.mixer.init(frequency=24000, size=-16, channels=1, buffer=2048)
            self._mixer_ready = True
            logger.info("pygame.mixer initialized for TTS playback.")
        except Exception as e:
            logger.error("Failed to init pygame.mixer: %s", e)
            raise

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def synthesize(self, text: str, clean: bool = True) -> bytes:
        """Generate MP3 audio bytes from text using edge-tts (with retries).
        
        Args:
            text: Raw text (may contain markdown).
            clean: If True, strip markdown/code for natural spoken output.
        """
        import edge_tts

        if clean:
            text = _clean_for_speech(text)
        if not text.strip():
            return b""

        last_err: Exception | None = None
        for attempt in range(3):
            try:
                communicate = edge_tts.Communicate(
                    text,
                    self._voice,
                    rate=self._rate,
                    pitch=self._pitch,
                )
                audio_chunks: list[bytes] = []
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        audio_chunks.append(chunk["data"])
                result = b"".join(audio_chunks)
                if result:
                    return result
                raise RuntimeError("edge-tts returned empty audio")
            except Exception as e:
                last_err = e
                logger.warning("TTS attempt %d/3 failed: %s", attempt + 1, e)
                await asyncio.sleep(0.5 * (attempt + 1))

        logger.error("TTS synthesis failed after 3 attempts: %s", last_err)
        return b""

    def play_bytes(self, mp3_bytes: bytes) -> None:
        """Play MP3 audio bytes through speakers. Blocks until finished or stopped."""
        import pygame

        self._ensure_mixer()
        with self._lock:
            buf = io.BytesIO(mp3_bytes)
            pygame.mixer.music.load(buf, "mp3")
            pygame.mixer.music.play()

        while pygame.mixer.music.get_busy():
            pygame.time.wait(50)

    async def speak(self, text: str) -> None:
        """Synthesize text and play it. Runs playback in a thread so async callers aren't blocked."""
        mp3 = await self.synthesize(text)
        if not mp3:
            return
        await asyncio.to_thread(self.play_bytes, mp3)

    def stop(self) -> None:
        """Immediately stop any ongoing playback (for interruption)."""
        if not self._mixer_ready:
            return
        try:
            import pygame
            with self._lock:
                pygame.mixer.music.stop()
        except Exception:
            pass

    def is_playing(self) -> bool:
        """Return True if audio is currently playing."""
        if not self._mixer_ready:
            return False
        try:
            import pygame
            return pygame.mixer.music.get_busy()
        except Exception:
            return False

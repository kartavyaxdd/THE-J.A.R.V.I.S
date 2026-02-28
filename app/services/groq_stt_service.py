"""
Groq STT Service — Whisper-large-v3-turbo with rotating API keys.
===================================================================
Uses the Groq Whisper API for speech-to-text transcription.
Supports rotating through multiple API keys to handle rate limits.

Usage:
    from app.services.groq_stt_service import GroqSTTService
    stt = GroqSTTService()
    text = stt.transcribe(audio_bytes)
"""

import io
import logging
import mimetypes
import time
from pathlib import Path
from typing import Optional, Tuple
import tempfile
import subprocess
import shutil

import numpy as np

from config import GROQ_API_KEYS, VOICE_STT_MODEL, VOICE_SAMPLE_RATE

logger = logging.getLogger("J.A.R.V.I.S")


class GroqSTTService:
    """
    Groq Whisper STT with automatic key rotation.
    
    Supports:
    - Rotating through multiple API keys on rate limit (429)
    - Multiple audio formats (WAV, MP3, OGG, M4A, WEBM)
    - Language detection and specification
    """

    def __init__(
        self,
        model: Optional[str] = None,
        language: Optional[str] = None,
        temperature: float = 0.0,
    ):
        if not GROQ_API_KEYS:
            raise ValueError("No Groq API keys configured. Set GROQ_API_KEY (and optionally GROQ_API_KEY_2, ...) in .env")
        
        self._model = model or VOICE_STT_MODEL
        self._language = language
        self._temperature = temperature
        self._key_index = 0
        self._num_keys = len(GROQ_API_KEYS)
        
        logger.info(f"Initialized GroqSTTService with {self._num_keys} key(s) | model={self._model}")

    def _get_client(self):
        """Get Groq client with current key."""
        from groq import Groq
        return Groq(api_key=GROQ_API_KEYS[self._key_index])

    def _rotate_key(self):
        """Rotate to next API key."""
        self._key_index = (self._key_index + 1) % self._num_keys
        logger.info(f"Rotating to API key #{self._key_index + 1}/{self._num_keys}")

    def _mask_key(self, key: str) -> str:
        """Mask API key for logging."""
        if len(key) <= 8:
            return "****"
        return f"{key[:4]}...{key[-4:]}"

    def transcribe(self, audio_data: bytes, sample_rate: int = VOICE_SAMPLE_RATE) -> Tuple[str, str, float]:
        """
        Transcribe audio bytes to text.
        
        Args:
            audio_data: Raw PCM audio bytes (16-bit, mono)
            sample_rate: Audio sample rate (default: 16000)
            
        Returns:
            Tuple of (transcribed_text, detected_language, inference_time_ms)
        """
        wav_bytes = self._pcm_to_wav(audio_data, sample_rate)
        return self._transcribe_upload(("audio.wav", wav_bytes, "audio/wav"))

    def transcribe_file(self, file_path: str) -> Tuple[str, str, float]:
        """
        Transcribe an audio file directly (OGG/MP3/WAV/M4A/WEBM etc.) without local decode.
        Ideal for Telegram voice notes and uploaded audio files.
        """
        path = Path(file_path)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Audio file not found: {file_path}")

        # Telegram voice notes often arrive as .oga (Ogg/Opus). Convert to .ogg or .wav if needed.
        if path.suffix.lower() == ".oga":
            converted = self._convert_oga(path)
            if converted:
                conv_path, conv_mime = converted
                return self._transcribe_upload((conv_path.name, conv_path.read_bytes(), conv_mime))

        mime_type, _ = mimetypes.guess_type(str(path))
        mime_type = mime_type or "application/octet-stream"
        return self._transcribe_upload((path.name, path.read_bytes(), mime_type))

    def _convert_oga(self, path: Path) -> Optional[Tuple[Path, str]]:
        """
        Convert .oga (Ogg/Opus) to .ogg or .wav for API compatibility.
        Returns (converted_path, mime_type) or None on failure.
        """
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            # Common Windows install path for winget (Gyan.FFmpeg)
            candidate = Path("C:/Program Files/ffmpeg/bin/ffmpeg.exe")
            if candidate.exists():
                ffmpeg = str(candidate)
        if not ffmpeg:
            # Winget cache install path (no PATH update yet)
            candidate = Path(r"C:\Users\karta\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin\ffmpeg.exe")
            if candidate.exists():
                ffmpeg = str(candidate)
        if not ffmpeg:
            logger.warning("ffmpeg not found; cannot convert .oga for STT")
            return None

        tmp_dir = Path(tempfile.gettempdir())
        ogg_out = tmp_dir / f"{path.stem}_{int(time.time())}.ogg"
        wav_out = tmp_dir / f"{path.stem}_{int(time.time())}.wav"

        # Try OGG (Opus) first to keep size small
        try:
            subprocess.run(
                [ffmpeg, "-y", "-i", str(path), "-c:a", "libopus", str(ogg_out)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if ogg_out.exists() and ogg_out.stat().st_size > 0:
                return ogg_out, "audio/ogg"
        except Exception:
            pass

        # Fallback to WAV PCM
        try:
            subprocess.run(
                [ffmpeg, "-y", "-i", str(path), "-ac", "1", "-ar", "16000", str(wav_out)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if wav_out.exists() and wav_out.stat().st_size > 0:
                return wav_out, "audio/wav"
        except Exception as e:
            logger.warning("ffmpeg conversion failed for %s: %s", path, e)

        return None

    def transcribe_numpy(self, audio: np.ndarray, sample_rate: int = VOICE_SAMPLE_RATE) -> Tuple[str, str, float]:
        """
        Transcribe numpy array audio to text.
        
        Args:
            audio: numpy array of float32 audio samples (-1 to 1)
            sample_rate: Audio sample rate
            
        Returns:
            Tuple of (transcribed_text, detected_language, inference_time_ms)
        """
        # Convert float32 to int16
        pcm_data = (audio * 32767).astype(np.int16).tobytes()
        return self.transcribe(pcm_data, sample_rate)

    def _transcribe_upload(self, upload_tuple) -> Tuple[str, str, float]:
        """
        Internal transcription routine with API-key rotation.
        upload_tuple: (filename, bytes, mime_type)
        """
        t0 = time.time()
        keys_tried = set()
        last_error = None

        for _ in range(self._num_keys):
            key_idx = self._key_index
            keys_tried.add(key_idx)

            try:
                client = self._get_client()
                response = client.audio.transcriptions.create(
                    file=upload_tuple,
                    model=self._model,
                    language=self._language,
                    temperature=self._temperature,
                    response_format="verbose_json",
                )

                elapsed_ms = (time.time() - t0) * 1000
                text = response.text.strip() if response.text else ""
                language = response.language if hasattr(response, "language") else "en"
                logger.info("STT transcription: %.0fms | lang=%s | chars=%d", elapsed_ms, language, len(text))
                return text, language, elapsed_ms
            except Exception as e:
                last_error = e
                error_str = str(e).lower()
                if "429" in error_str or "rate limit" in error_str:
                    logger.warning("Rate limit on key %s: %s", self._mask_key(GROQ_API_KEYS[key_idx]), e)
                else:
                    logger.warning("STT error on key %s: %s", self._mask_key(GROQ_API_KEYS[key_idx]), e)
                self._rotate_key()

        elapsed_ms = (time.time() - t0) * 1000
        masked_tried = ", ".join([self._mask_key(GROQ_API_KEYS[i]) for i in keys_tried])
        logger.error("STT failed after %.0fms trying keys: %s | last error: %s", elapsed_ms, masked_tried, last_error)
        raise last_error or Exception("All Groq API keys failed")

    def _pcm_to_wav(self, pcm_data: bytes, sample_rate: int) -> bytes:
        """Convert raw PCM bytes to WAV format."""
        import wave
        
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wf:
            wf.setnchannels(1)  # Mono
            wf.setsampwidth(2)   # 16-bit
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_data)
        
        return wav_buffer.getvalue()

    def auto_transcribe(self, audio: np.ndarray, sample_rate: int = VOICE_SAMPLE_RATE) -> Tuple[str, str]:
        """
        Legacy compatibility method - transcribe numpy audio array.
        Returns tuple of (text, language_code).
        """
        text, language, _ = self.transcribe_numpy(audio, sample_rate)
        return text, language

    @property
    def is_ready(self) -> bool:
        """Check if service is ready."""
        return bool(GROQ_API_KEYS)

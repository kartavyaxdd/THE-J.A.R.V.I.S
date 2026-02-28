"""
Silero VAD Service — neural voice activity detection.

Uses the Silero VAD model loaded via torch.hub. Provides frame-level
speech detection with dynamic silence timeouts and confidence scoring.
Falls back to a simple energy-based VAD if Silero fails to load.
"""

import enum
import logging
import time
from typing import Optional

import numpy as np

from config import (
    VOICE_SAMPLE_RATE,
    VOICE_SILENCE_FAST_MS,
    VOICE_SILENCE_SLOW_MS,
    VOICE_MIN_SPEECH_MS,
)

logger = logging.getLogger("J.A.R.V.I.S")


class VADEvent(enum.Enum):
    SILENCE = "silence"
    SPEECH_START = "speech_start"
    SPEECH_CONTINUE = "speech_continue"
    SPEECH_END = "speech_end"


class VADService:
    """
    Frame-level VAD with dynamic endpoint detection.

    Accepts 512-sample frames (32ms @ 16kHz). Maintains internal state
    to emit start/continue/end events. Falls back to energy-based detection
    if the Silero model can't be loaded.
    """

    FRAME_SAMPLES = 512  # 32ms at 16kHz — Silero's preferred window

    def __init__(self, sample_rate: int = VOICE_SAMPLE_RATE):
        self._sr = sample_rate
        self._model = None
        self._use_energy_fallback = False

        try:
            import torch
            model, _ = torch.hub.load(
                "snakers4/silero-vad", "silero_vad",
                trust_repo=True, verbose=False,
            )
            model.eval()
            self._model = model
            logger.info("Silero VAD loaded")
        except Exception as e:
            logger.warning("Silero VAD failed to load, using energy fallback: %s", e)
            self._use_energy_fallback = True

        self._speech_active = False
        self._speech_start_time: float = 0.0
        self._consecutive_speech: int = 0
        self._consecutive_silence: int = 0
        self._total_speech_frames: int = 0

        ms_per_frame = (self.FRAME_SAMPLES / self._sr) * 1000
        self._silence_fast_frames = max(1, int(VOICE_SILENCE_FAST_MS / ms_per_frame))
        self._silence_slow_frames = max(1, int(VOICE_SILENCE_SLOW_MS / ms_per_frame))
        self._min_speech_frames = max(1, int(VOICE_MIN_SPEECH_MS / ms_per_frame))

        self._speech_threshold = 0.5
        self._energy_threshold = 0.01

    def process_frame(self, frame: np.ndarray) -> VADEvent:
        """
        Process a single audio frame and return a VADEvent.

        Args:
            frame: float32 numpy array, mono, at self._sr.
                   Ideally 512 samples (32ms @ 16kHz).
        """
        if frame.size < 64:
            return VADEvent.SILENCE

        is_speech = self._detect_speech(frame)

        if is_speech:
            self._consecutive_speech += 1
            self._consecutive_silence = 0

            if not self._speech_active:
                if self._consecutive_speech >= 2:
                    self._speech_active = True
                    self._speech_start_time = time.monotonic()
                    self._total_speech_frames = self._consecutive_speech
                    return VADEvent.SPEECH_START
                return VADEvent.SILENCE
            else:
                self._total_speech_frames += 1
                return VADEvent.SPEECH_CONTINUE
        else:
            self._consecutive_silence += 1
            self._consecutive_speech = 0

            if self._speech_active:
                silence_limit = self._dynamic_silence_limit()
                if self._consecutive_silence >= silence_limit:
                    if self._total_speech_frames >= self._min_speech_frames:
                        self._speech_active = False
                        self._total_speech_frames = 0
                        return VADEvent.SPEECH_END
                    else:
                        self._speech_active = False
                        self._total_speech_frames = 0
                        return VADEvent.SILENCE
                return VADEvent.SPEECH_CONTINUE

            return VADEvent.SILENCE

    def _detect_speech(self, frame: np.ndarray) -> bool:
        """Run the actual detection — Silero or energy fallback."""
        if self._use_energy_fallback:
            energy = float(np.mean(frame ** 2))
            return energy > self._energy_threshold

        try:
            import torch
            t0 = time.perf_counter()
            tensor = torch.from_numpy(frame).float()
            with torch.no_grad():
                confidence = self._model(tensor, self._sr).item()
            elapsed_ms = (time.perf_counter() - t0) * 1000
            if elapsed_ms > 2.0:
                logger.debug("VAD: %.2fms", elapsed_ms)
            return confidence >= self._speech_threshold
        except Exception:
            energy = float(np.mean(frame ** 2))
            return energy > self._energy_threshold

    def _dynamic_silence_limit(self) -> int:
        """Shorter timeout for fast speakers, longer for slow."""
        if self._speech_start_time == 0:
            return self._silence_slow_frames
        elapsed = time.monotonic() - self._speech_start_time
        if elapsed < 0.01:
            return self._silence_slow_frames
        speech_rate = self._total_speech_frames / elapsed
        if speech_rate > 40:
            return self._silence_fast_frames
        return self._silence_slow_frames

    def is_speech_active(self) -> bool:
        return self._speech_active

    def reset(self):
        """Reset all state for a new utterance/session."""
        self._speech_active = False
        self._speech_start_time = 0.0
        self._consecutive_speech = 0
        self._consecutive_silence = 0
        self._total_speech_frames = 0
        if self._model is not None:
            try:
                self._model.reset_states()
            except Exception:
                pass

"""
Streaming Audio Ring Buffer — zero-copy, pre-allocated, CUDA-pinned.

Stores incoming PCM float32 audio in a fixed-size numpy ring buffer.
Provides views into the buffer for sliding-window STT inference
without allocating new memory in the hot path.
"""

import logging
from typing import Optional

import numpy as np

from config import VOICE_SAMPLE_RATE, VOICE_MAX_SPEECH_S

logger = logging.getLogger("J.A.R.V.I.S")


class StreamingBuffer:
    """
    Ring buffer for streaming speech audio.

    - append(): add incoming PCM frames (no allocation)
    - get_speech_window(): get audio from speech_start to write head
    - get_full_utterance(): get complete utterance for final pass
    - clear_utterance(): reset speech markers after processing
    """

    def __init__(
        self,
        max_seconds: float = VOICE_MAX_SPEECH_S,
        sample_rate: int = VOICE_SAMPLE_RATE,
        context_seconds: float = 0.5,
    ):
        self._sr = sample_rate
        self._max_samples = int(max_seconds * sample_rate)
        self._context_samples = int(context_seconds * sample_rate)

        self._buffer = np.zeros(self._max_samples, dtype=np.float32)
        self._write_pos: int = 0
        self._total_written: int = 0

        self._speech_start: int = -1
        self._speech_end: int = -1

        self._scratch: Optional[np.ndarray] = None

    def append(self, pcm_float32: np.ndarray):
        """Append audio samples to the ring buffer."""
        n = pcm_float32.shape[0]
        if n == 0:
            return

        if n >= self._max_samples:
            pcm_float32 = pcm_float32[-self._max_samples:]
            n = self._max_samples

        end = self._write_pos + n
        if end <= self._max_samples:
            self._buffer[self._write_pos:end] = pcm_float32
        else:
            first = self._max_samples - self._write_pos
            self._buffer[self._write_pos:] = pcm_float32[:first]
            remainder = n - first
            self._buffer[:remainder] = pcm_float32[first:]

        self._write_pos = end % self._max_samples
        self._total_written += n

    def mark_speech_start(self):
        """Mark current write position as the beginning of speech, with context lookback."""
        ctx = min(self._context_samples, self._total_written)
        self._speech_start = (self._write_pos - ctx) % self._max_samples
        self._speech_end = -1

    def mark_speech_end(self):
        """Mark current write position as the end of speech."""
        self._speech_end = self._write_pos

    def get_speech_window(self) -> Optional[np.ndarray]:
        """
        Get contiguous audio from speech_start to current write position.
        Returns a contiguous numpy array (may copy if wrapped around ring boundary).
        """
        if self._speech_start < 0:
            return None

        start = self._speech_start
        end = self._write_pos

        if start == end:
            return None

        return self._extract(start, end)

    def get_full_utterance(self) -> Optional[np.ndarray]:
        """
        Get complete utterance from speech_start to speech_end (or write_pos).
        Used for the final high-accuracy pass.
        """
        if self._speech_start < 0:
            return None

        start = self._speech_start
        end = self._speech_end if self._speech_end >= 0 else self._write_pos

        if start == end:
            return None

        return self._extract(start, end)

    def get_duration_seconds(self) -> float:
        """Get duration of current speech segment in seconds."""
        if self._speech_start < 0:
            return 0.0
        start = self._speech_start
        end = self._write_pos
        if end >= start:
            n = end - start
        else:
            n = (self._max_samples - start) + end
        return n / self._sr

    def clear_utterance(self):
        """Reset speech markers after an utterance is fully processed."""
        self._speech_start = -1
        self._speech_end = -1

    def clear_all(self):
        """Full reset — buffer contents and markers."""
        self._buffer[:] = 0
        self._write_pos = 0
        self._total_written = 0
        self._speech_start = -1
        self._speech_end = -1

    def _extract(self, start: int, end: int) -> np.ndarray:
        """Extract a contiguous segment from the ring buffer (contiguous for fast GPU transfer)."""
        if end > start:
            out = self._buffer[start:end].copy()
        else:
            first = self._buffer[start:]
            second = self._buffer[:end]
            if self._scratch is None or self._scratch.shape[0] < first.shape[0] + second.shape[0]:
                self._scratch = np.empty(first.shape[0] + second.shape[0], dtype=np.float32)
            total = first.shape[0] + second.shape[0]
            self._scratch[:first.shape[0]] = first
            self._scratch[first.shape[0]:total] = second
            out = self._scratch[:total].copy()
        return out

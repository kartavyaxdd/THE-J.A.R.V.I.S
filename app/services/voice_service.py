"""
Voice Service — Orchestrator
==============================
State-machine that ties together mic capture (sounddevice), VAD (Silero),
wake-word detection (Groq Whisper), clap detection, STT, the agent, and TTS.

States: OFF -> IDLE -> LISTENING -> PROCESSING -> SPEAKING -> IDLE …

Runs entirely server-side: captures mic, plays audio through speakers.
Sends real-time events via a callback so the API layer can push them over WebSocket.
"""

import asyncio
import enum
import logging
import threading
import time
from collections import deque
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from config import (
    VOICE_CLAP_ENABLED,
    VOICE_SAMPLE_RATE,
    VOICE_WAKE_WORD,
)
from app.services.tts_service import TTSService

logger = logging.getLogger("J.A.R.V.I.S")

# Audio parameters
FRAME_DURATION_MS = 32  # Silero VAD prefers 512 samples (32ms @ 16kHz)
FRAME_SAMPLES = int(VOICE_SAMPLE_RATE * FRAME_DURATION_MS / 1000)
SILENCE_TIMEOUT_FRAMES = int(1200 / FRAME_DURATION_MS)  # 1.2 s of silence => end of utterance
WAKE_MAX_FRAMES = int(3000 / FRAME_DURATION_MS)  # max 3 s for wake-word segment
IDLE_TIMEOUT_S = 15  # go back to IDLE after this many seconds of no speech while LISTENING

# Clap detection thresholds
CLAP_ENERGY_MULTIPLIER = 6.0
CLAP_MIN_FREQ = 200
CLAP_MAX_FREQ = 3200
CLAP_COOLDOWN_S = 1.0


class VoiceState(enum.Enum):
    OFF = "off"
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"


EventCallback = Callable[[Dict[str, Any]], None]


class VoiceService:
    """
    Main voice-mode orchestrator.
    Call start() to begin, stop() to end.
    Provide an event_callback to receive real-time events (for WebSocket).
    """

    def __init__(
        self,
        agent_service,
        stt_service=None,
        tts_service: Optional[TTSService] = None,
    ):
        self._agent = agent_service
        self._stt = stt_service  # GroqSTTService or any STT with transcribe() method
        self._tts = tts_service or TTSService()

        self._state = VoiceState.OFF
        self._lock = threading.Lock()
        self._stop_event = threading.Event()

        self._event_callbacks: List[EventCallback] = []

        # Audio stream handle
        self._stream = None

        # Ring-buffer for energy baseline (clap detection)
        self._energy_history: deque = deque(maxlen=50)

        # Accumulated audio frames for current utterance
        self._audio_buffer: List[np.ndarray] = []
        self._silence_counter = 0
        self._speech_detected = False

        # Timestamp of last clap (cooldown)
        self._last_clap_time = 0.0

        # Timestamp when we entered LISTENING (for idle timeout)
        self._listening_since = 0.0

        # Background loop
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def state(self) -> VoiceState:
        return self._state

    @property
    def is_active(self) -> bool:
        return self._state != VoiceState.OFF

    # ------------------------------------------------------------------
    # Event system
    # ------------------------------------------------------------------

    def add_event_callback(self, cb: EventCallback):
        self._event_callbacks.append(cb)

    def remove_event_callback(self, cb: EventCallback):
        try:
            self._event_callbacks.remove(cb)
        except ValueError:
            pass

    # ------------------------------------------------------------------
    # Browser-mic: transcribe uploaded audio, synthesize to bytes (no server mic/speakers)
    # ------------------------------------------------------------------

    def transcribe_audio_bytes(
        self,
        audio_bytes: bytes,
        sample_rate: int = VOICE_SAMPLE_RATE,
    ) -> Dict[str, Any]:
        """
        Run STT on raw PCM 16-bit LE mono audio (e.g. from browser).
        Accepts any sample rate; resamples to VOICE_SAMPLE_RATE if needed.
        Returns {"text": str, "language": str}.
        """
        if not audio_bytes or len(audio_bytes) < 1024:
            return {"text": "", "language": "en"}
        try:
            pcm = np.frombuffer(audio_bytes, dtype=np.int16)
            audio = pcm.astype(np.float32) / 32768.0
            if sample_rate != VOICE_SAMPLE_RATE:
                from scipy.signal import resample
                num_samples_16k = int(len(audio) * VOICE_SAMPLE_RATE / sample_rate)
                audio = resample(audio, num_samples_16k).astype(np.float32)
            text, lang = self._stt.auto_transcribe(audio, VOICE_SAMPLE_RATE)
            return {"text": (text or "").strip(), "language": lang or "en"}
        except Exception as e:
            logger.exception("transcribe_audio_bytes failed: %s", e)
            return {"text": "", "language": "en", "error": str(e)}

    async def get_tts_audio(self, text: str) -> bytes:
        """Synthesize text to MP3 bytes (for browser playback). No server playback."""
        if not text or not text.strip():
            return b""
        return await self._tts.synthesize(text.strip())

    def _emit(self, event: Dict[str, Any]):
        for cb in self._event_callbacks:
            try:
                cb(event)
            except Exception:
                pass

    def _set_state(self, new_state: VoiceState):
        old = self._state
        self._state = new_state
        if old != new_state:
            logger.info("Voice state: %s -> %s", old.value, new_state.value)
            self._emit({"type": "state", "state": new_state.value})

    # ------------------------------------------------------------------
    # Start / Stop
    # ------------------------------------------------------------------

    def start(self):
        """Start voice mode: begin capturing mic, enter IDLE state."""
        if self._state != VoiceState.OFF:
            return

        self._stop_event.clear()

        # Ensure STT model is loaded (may take a few seconds first time)
        try:
            self._stt._ensure_model()
        except Exception as e:
            logger.error("Cannot start voice: STT model failed: %s", e)
            return

        self._set_state(VoiceState.IDLE)
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="voice-loop")
        self._thread.start()
        logger.info("Voice mode started.")

    def stop(self):
        """Stop voice mode completely."""
        if self._state == VoiceState.OFF:
            return

        self._stop_event.set()
        self._tts.stop()
        self._close_stream()
        self._set_state(VoiceState.OFF)
        self._audio_buffer.clear()

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
        self._thread = None
        logger.info("Voice mode stopped.")

    # ------------------------------------------------------------------
    # Main loop (runs in background thread)
    # ------------------------------------------------------------------

    def _run_loop(self):
        """Background thread: opens mic stream, processes frames."""
        import sounddevice as sd
        from app.services.vad_service import VADService, VADEvent

        vad = VADService()

        self._open_stream(sd)

        try:
            while not self._stop_event.is_set():
                frame_np = self._read_frame()
                if frame_np is None:
                    time.sleep(0.01)
                    continue

                event = vad.process_frame(frame_np)
                is_speech = event in (VADEvent.SPEECH_START, VADEvent.SPEECH_CONTINUE)

                # Clap detection (runs in all states except OFF)
                if VOICE_CLAP_ENABLED:
                    self._check_clap(frame_np)

                # State-specific logic
                if self._state == VoiceState.IDLE:
                    self._handle_idle(frame_np, is_speech)
                elif self._state == VoiceState.LISTENING:
                    self._handle_listening(frame_np, is_speech)
                elif self._state == VoiceState.SPEAKING:
                    self._handle_speaking(frame_np, is_speech)
                # PROCESSING: just wait, nothing to do with audio

        except Exception as e:
            logger.error("Voice loop error: %s", e, exc_info=True)
        finally:
            self._close_stream()

    # ------------------------------------------------------------------
    # Audio stream helpers
    # ------------------------------------------------------------------

    def _open_stream(self, sd):
        try:
            self._stream = sd.InputStream(
                samplerate=VOICE_SAMPLE_RATE,
                channels=1,
                dtype="float32",
                blocksize=FRAME_SAMPLES,
            )
            self._stream.start()
            logger.info("Microphone stream opened")
        except Exception as e:
            err_msg = str(e)
            logger.error("Failed to open mic: %s", e)
            self._emit({"type": "error", "message": f"Microphone error: {err_msg}"})
            self._set_state(VoiceState.OFF)

    def _close_stream(self):
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def _read_frame(self) -> Optional[np.ndarray]:
        if self._stream is None:
            return None
        try:
            data, overflowed = self._stream.read(FRAME_SAMPLES)
            return data[:, 0]  # mono
        except Exception:
            return None

    # ------------------------------------------------------------------
    # State handlers
    # ------------------------------------------------------------------

    def _handle_idle(self, frame: np.ndarray, is_speech: bool):
        """In IDLE: listen for wake word. Accumulate speech, transcribe short segment."""
        if is_speech:
            self._audio_buffer.append(frame.copy())
            self._speech_detected = True
            self._silence_counter = 0
        elif self._speech_detected:
            self._silence_counter += 1
            self._audio_buffer.append(frame.copy())
            if self._silence_counter >= SILENCE_TIMEOUT_FRAMES:
                audio = np.concatenate(self._audio_buffer)
                self._audio_buffer.clear()
                self._speech_detected = False
                self._silence_counter = 0

                if len(audio) > VOICE_SAMPLE_RATE * 0.3:
                    text = self._stt.transcribe(audio, VOICE_SAMPLE_RATE).lower().strip()
                    if VOICE_WAKE_WORD in text:
                        logger.info("Wake word detected: '%s'", text)
                        self._emit({"type": "wake_word", "transcript": text})
                        self._transition_to_listening()
        else:
            # Trim buffer if too long without speech
            if len(self._audio_buffer) > WAKE_MAX_FRAMES:
                self._audio_buffer.clear()
                self._speech_detected = False

    def _handle_listening(self, frame: np.ndarray, is_speech: bool):
        """In LISTENING: record user's full utterance until silence."""
        # Idle timeout
        if time.time() - self._listening_since > IDLE_TIMEOUT_S and not self._speech_detected:
            logger.info("Listening timed out, returning to IDLE.")
            self._audio_buffer.clear()
            self._set_state(VoiceState.IDLE)
            return

        if is_speech:
            self._audio_buffer.append(frame.copy())
            self._speech_detected = True
            self._silence_counter = 0
        else:
            self._audio_buffer.append(frame.copy())
            if self._speech_detected:
                self._silence_counter += 1
                if self._silence_counter >= SILENCE_TIMEOUT_FRAMES:
                    audio = np.concatenate(self._audio_buffer)
                    self._audio_buffer.clear()
                    self._speech_detected = False
                    self._silence_counter = 0

                    if len(audio) > VOICE_SAMPLE_RATE * 0.3:
                        self._process_utterance(audio)

    def _handle_speaking(self, frame: np.ndarray, is_speech: bool):
        """In SPEAKING: detect interruption (user talks over Jarvis)."""
        if is_speech:
            self._silence_counter += 1
            # Require a few consecutive speech frames to avoid false positives
            if self._silence_counter >= 5:
                logger.info("User interrupted TTS.")
                self._tts.stop()
                self._emit({"type": "interrupted"})
                self._transition_to_listening()
        else:
            self._silence_counter = 0

        # If TTS finished playing naturally
        if not self._tts.is_playing() and self._state == VoiceState.SPEAKING:
            self._transition_to_listening()

    # ------------------------------------------------------------------
    # Transitions
    # ------------------------------------------------------------------

    def _transition_to_listening(self):
        self._audio_buffer.clear()
        self._speech_detected = False
        self._silence_counter = 0
        self._listening_since = time.time()
        self._set_state(VoiceState.LISTENING)

    # ------------------------------------------------------------------
    # Process a complete utterance
    # ------------------------------------------------------------------

    def _process_utterance(self, audio: np.ndarray):
        """Transcribe, send to agent, speak response. Runs heavy work in threads."""
        self._set_state(VoiceState.PROCESSING)

        # Transcribe
        text, lang = self._stt.auto_transcribe(audio, VOICE_SAMPLE_RATE)
        if not text or len(text.strip()) < 2:
            logger.info("Empty transcription, back to listening.")
            self._transition_to_listening()
            return

        logger.info("Transcribed (%s): %s", lang, text)
        self._emit({"type": "transcript", "text": text, "language": lang, "is_final": True})

        # Call agent (blocking)
        try:
            result = self._agent.execute(
                session_id="voice",
                user_request=text,
                approved=True,
                notify_on_complete=False,
            )
            response = result.get("response", "I'm sorry, I couldn't process that.")
        except Exception as e:
            logger.error("Agent call failed: %s", e)
            response = "I encountered an error processing your request."

        if self._stop_event.is_set():
            return

        logger.info("Agent response: %s", response[:120])
        self._emit({"type": "response", "text": response})

        # Speak response in a background thread so the voice loop keeps running
        # and can detect user interruption (tts.stop()) while Jarvis is speaking.
        self._set_state(VoiceState.SPEAKING)
        self._silence_counter = 0
        self._emit({"type": "speaking", "text": response})

        def _run_tts():
            try:
                loop = asyncio.new_event_loop()
                loop.run_until_complete(self._tts.speak(response))
                loop.close()
            except Exception as e:
                logger.error("TTS speak failed: %s", e)

        t = threading.Thread(target=_run_tts, daemon=True, name="voice-tts")
        t.start()
        # Transition back to LISTENING is done in _handle_speaking when is_playing() becomes False

    # ------------------------------------------------------------------
    # Clap detection
    # ------------------------------------------------------------------

    def _check_clap(self, frame: np.ndarray):
        energy = float(np.sqrt(np.mean(frame ** 2)))
        self._energy_history.append(energy)

        if len(self._energy_history) < 10:
            return

        baseline = float(np.median(list(self._energy_history)))
        if baseline < 1e-6:
            return

        now = time.time()
        if now - self._last_clap_time < CLAP_COOLDOWN_S:
            return

        if energy > baseline * CLAP_ENERGY_MULTIPLIER and energy > 0.02:
            try:
                from scipy.signal import butter, sosfilt
                sos = butter(4, [CLAP_MIN_FREQ, CLAP_MAX_FREQ], btype="band", fs=VOICE_SAMPLE_RATE, output="sos")
                filtered = sosfilt(sos, frame)
                band_energy = float(np.sqrt(np.mean(filtered ** 2)))
                if band_energy > baseline * (CLAP_ENERGY_MULTIPLIER * 0.6):
                    self._last_clap_time = now
                    logger.info("Clap detected! (energy=%.4f, baseline=%.4f)", energy, baseline)
                    self._emit({"type": "clap"})
                    if self._state == VoiceState.IDLE:
                        self._transition_to_listening()
            except ImportError:
                # scipy not available: fall back to simple energy check
                self._last_clap_time = now
                logger.info("Clap detected (simple)! (energy=%.4f, baseline=%.4f)", energy, baseline)
                self._emit({"type": "clap"})
                if self._state == VoiceState.IDLE:
                    self._transition_to_listening()

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def get_status(self) -> Dict[str, Any]:
        return {
            "active": self.is_active,
            "state": self._state.value,
        }

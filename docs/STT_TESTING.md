# Wispr-Level STT Testing Guide

## Prerequisites

- GPU: RTX 3050 (or any CUDA-capable GPU)
- Backend running: `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Frontend: Open `http://localhost:8000`, go to Call mode

## Success Criteria (from plan)

- [x] Run fully offline (no remote STT calls)
- [x] Use GPU (check logs for "device=cuda")
- [x] Achieve near real-time performance
- [x] Stream partial transcripts live (every ~500ms during speech)
- [x] Correct final transcript automatically (beam=5 refinement)
- [x] Avoid blocking or freezing

## Manual Tests

### 1. Partial transcript streaming

1. Start a live call.
2. Speak continuously for 2–3 seconds (e.g. "Hello Jarvis, what's the weather like today").
3. **Expect**: Gray/italic live text appearing while you speak.
4. **Check logs**: `STT partial: XXXms (audio=Y.Ys, beam=2)` every ~500ms.

### 2. Final transcript replacement

1. After speaking, stay silent for ~300–600ms.
2. **Expect**: Partial text replaced by the final, cleaned transcript.
3. **Check logs**: `STT final: XXXms (audio=Y.Ys, beam=5, lang=XX)`.
4. **Target**: Sub-400ms perceived latency for partials; final pass ~400–600ms.

### 3. Metrics in debug mode

1. During a call, watch the small latency display below the orb (e.g. `312ms`).
2. **Expect**: Latency updates on partial and final events.
3. **WebSocket**: Events `type: "partial"`, `type: "final"`, `type: "metrics"` with `latency_ms`.

### 4. Wake word + server mic mode

1. Ensure voice mode is started (server-side mic).
2. Say the wake word (e.g. "Jarvis") clearly.
3. **Expect**: Transition to listening, then your utterance is transcribed.

### 5. Interrupt detection

1. While Jarvis is speaking TTS, start talking.
2. **Expect**: TTS stops, call returns to listening.

### 6. Text cleanup

1. Say something with fillers: "Um, like, you know, what time is it?"
2. **Expect**: Final transcript with fillers removed, proper capitalization and punctuation.

## Regression Checklist

- [ ] Chat (General mode) still works.
- [ ] Realtime mode (browser STT) still works.
- [ ] Voice websocket (`/voice/ws`) for server mic still works.
- [ ] No `webrtcvad` imports left (replaced by Silero).

## Profiling Logs

Example expected log output:

```
STT partial: 247ms (audio=1.2s, beam=2)
STT partial: 312ms (audio=1.7s, beam=2)
STT final: 512ms (audio=3.4s, beam=5, lang=en)
```

If VAD is slow (>2ms per frame):

```
VAD: 2.5ms
```

## Troubleshooting

| Issue | Check |
|------|-------|
| No partial transcripts | VAD may not detect speech; try speaking louder or check energy threshold. |
| Final never arrives | Silence timeout may be too long; reduce `VOICE_SILENCE_SLOW_MS`. |
| High latency | Ensure GPU is used (`VOICE_STT_DEVICE=cuda`); check CUDA drivers. |
| Model loads on CPU | CUDA not available; set `VOICE_STT_DEVICE=cuda` and install PyTorch CUDA build. |

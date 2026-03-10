export type VoiceClientState =
  | "idle"
  | "connecting"
  | "listening"
  | "processing"
  | "speaking"
  | "interrupted"
  | "error";

export interface VoiceTelemetry {
  queueDepth: number;
  lastPlaybackStartedAt: string;
  lastPlaybackEndedAt: string;
  lastError: string;
}

export interface VoiceRuntimeSnapshot {
  connected: boolean;
  state: VoiceClientState;
  partialTranscript: string;
  finalTranscript: string;
  responseText: string;
  wakeWord: string;
  telemetry: VoiceTelemetry;
}

export interface VoiceRuntimeCallbacks {
  onSnapshot: (snapshot: VoiceRuntimeSnapshot) => void;
  onError?: (message: string) => void;
}

interface VoiceSocketEvent {
  type: string;
  state?: string;
  text?: string;
  message?: string;
  audio?: string;
  done?: boolean;
  wake_word?: string;
}

function toBase64(bytes: Uint8Array) {
  let binary = "";
  for (let index = 0; index < bytes.byteLength; index += 1) {
    binary += String.fromCharCode(bytes[index]);
  }
  return btoa(binary);
}

function fromBase64(value: string) {
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return bytes;
}

function downsampleBuffer(buffer: Float32Array, inputSampleRate: number, outputSampleRate: number) {
  if (outputSampleRate >= inputSampleRate) {
    return buffer;
  }

  const sampleRateRatio = inputSampleRate / outputSampleRate;
  const newLength = Math.round(buffer.length / sampleRateRatio);
  const result = new Float32Array(newLength);
  let offsetResult = 0;
  let offsetBuffer = 0;

  while (offsetResult < result.length) {
    const nextOffsetBuffer = Math.round((offsetResult + 1) * sampleRateRatio);
    let accum = 0;
    let count = 0;

    for (let index = offsetBuffer; index < nextOffsetBuffer && index < buffer.length; index += 1) {
      accum += buffer[index];
      count += 1;
    }

    result[offsetResult] = count > 0 ? accum / count : 0;
    offsetResult += 1;
    offsetBuffer = nextOffsetBuffer;
  }

  return result;
}

function floatTo16BitPCM(floatBuffer: Float32Array) {
  const result = new Uint8Array(floatBuffer.length * 2);
  const view = new DataView(result.buffer);

  for (let index = 0; index < floatBuffer.length; index += 1) {
    const sample = Math.max(-1, Math.min(1, floatBuffer[index]));
    view.setInt16(index * 2, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
  }

  return result;
}

function rmsLevel(buffer: Float32Array) {
  if (!buffer.length) {
    return 0;
  }
  let sum = 0;
  for (let index = 0; index < buffer.length; index += 1) {
    sum += buffer[index] * buffer[index];
  }
  return Math.sqrt(sum / buffer.length);
}

function buildVoiceSocketUrl(apiBaseUrl: string) {
  const normalized = apiBaseUrl.replace(/^http/i, "ws").replace(/\/+$/, "");
  return `${normalized}/voice/call`;
}

class VoicePlaybackManager {
  private queue: string[] = [];
  private currentAudio: HTMLAudioElement | null = null;
  private currentUrl = "";
  private readonly onQueueChanged: (depth: number) => void;
  private readonly onPlaybackStarted: () => void;
  private readonly onPlaybackEnded: () => void;
  private readonly onPlaybackError: (message: string) => void;

  constructor(options: {
    onQueueChanged: (depth: number) => void;
    onPlaybackStarted: () => void;
    onPlaybackEnded: () => void;
    onPlaybackError: (message: string) => void;
  }) {
    this.onQueueChanged = options.onQueueChanged;
    this.onPlaybackStarted = options.onPlaybackStarted;
    this.onPlaybackEnded = options.onPlaybackEnded;
    this.onPlaybackError = options.onPlaybackError;
  }

  enqueue(base64Audio: string) {
    this.queue.push(base64Audio);
    this.onQueueChanged(this.queue.length + (this.currentAudio ? 1 : 0));
    if (!this.currentAudio) {
      void this.playNext();
    }
  }

  stop() {
    this.queue = [];
    this.onQueueChanged(0);
    if (this.currentAudio) {
      this.currentAudio.pause();
      this.currentAudio.src = "";
      this.currentAudio = null;
    }
    if (this.currentUrl) {
      URL.revokeObjectURL(this.currentUrl);
      this.currentUrl = "";
    }
  }

  private async playNext() {
    const next = this.queue.shift();
    this.onQueueChanged(this.queue.length + (next ? 1 : 0));

    if (!next) {
      this.currentAudio = null;
      this.onPlaybackEnded();
      return;
    }

    const bytes = fromBase64(next);
    const blob = new Blob([bytes], { type: "audio/mpeg" });
    this.currentUrl = URL.createObjectURL(blob);
    const audio = new Audio(this.currentUrl);
    audio.preload = "auto";
    audio.playsInline = true;
    this.currentAudio = audio;

    audio.onended = () => {
      if (this.currentUrl) {
        URL.revokeObjectURL(this.currentUrl);
        this.currentUrl = "";
      }
      this.currentAudio = null;
      void this.playNext();
    };

    audio.onerror = () => {
      this.onPlaybackError("Audio playback failed on the device.");
      if (this.currentUrl) {
        URL.revokeObjectURL(this.currentUrl);
        this.currentUrl = "";
      }
      this.currentAudio = null;
      void this.playNext();
    };

    try {
      this.onPlaybackStarted();
      await audio.play();
    } catch (error) {
      this.onPlaybackError(error instanceof Error ? error.message : "Audio playback was blocked.");
      if (this.currentUrl) {
        URL.revokeObjectURL(this.currentUrl);
        this.currentUrl = "";
      }
      this.currentAudio = null;
      void this.playNext();
    }
  }
}

export function createVoiceCallRuntime(apiBaseUrl: string, callbacks: VoiceRuntimeCallbacks) {
  let websocket: WebSocket | null = null;
  let stream: MediaStream | null = null;
  let audioContext: AudioContext | null = null;
  let sourceNode: MediaStreamAudioSourceNode | null = null;
  let processorNode: ScriptProcessorNode | null = null;
  let sinkNode: GainNode | null = null;
  let lastInterruptAt = 0;

  const snapshot: VoiceRuntimeSnapshot = {
    connected: false,
    state: "idle",
    partialTranscript: "",
    finalTranscript: "",
    responseText: "",
    wakeWord: "jarvis",
    telemetry: {
      queueDepth: 0,
      lastPlaybackStartedAt: "",
      lastPlaybackEndedAt: "",
      lastError: "",
    },
  };

  const emit = () => callbacks.onSnapshot({ ...snapshot, telemetry: { ...snapshot.telemetry } });

  const playback = new VoicePlaybackManager({
    onQueueChanged(depth) {
      snapshot.telemetry.queueDepth = depth;
      emit();
    },
    onPlaybackStarted() {
      snapshot.state = "speaking";
      snapshot.telemetry.lastPlaybackStartedAt = new Date().toISOString();
      emit();
    },
    onPlaybackEnded() {
      snapshot.telemetry.lastPlaybackEndedAt = new Date().toISOString();
      if (snapshot.connected) {
        snapshot.state = "listening";
      }
      emit();
    },
    onPlaybackError(message) {
      snapshot.telemetry.lastError = message;
      snapshot.state = "error";
      emit();
      callbacks.onError?.(message);
    },
  });

  function send(payload: Record<string, unknown>) {
    if (websocket?.readyState === WebSocket.OPEN) {
      websocket.send(JSON.stringify(payload));
    }
  }

  async function connectMicrophone() {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });

    audioContext = new AudioContext();
    sourceNode = audioContext.createMediaStreamSource(stream);
    processorNode = audioContext.createScriptProcessor(4096, 1, 1);
    sinkNode = audioContext.createGain();
    sinkNode.gain.value = 0;

    processorNode.onaudioprocess = (event) => {
      if (!websocket || websocket.readyState !== WebSocket.OPEN) {
        return;
      }

      const inputData = event.inputBuffer.getChannelData(0);
      const level = rmsLevel(inputData);
      if (snapshot.state === "speaking" && level > 0.04 && Date.now() - lastInterruptAt > 600) {
        lastInterruptAt = Date.now();
        playback.stop();
        snapshot.state = "interrupted";
        emit();
        send({ type: "interrupt" });
      }

      const downsampled = downsampleBuffer(inputData, audioContext?.sampleRate || 48000, 16000);
      const pcm16 = floatTo16BitPCM(downsampled);
      send({
        type: "audio_chunk",
        audio: toBase64(pcm16),
      });
    };

    sourceNode.connect(processorNode);
    processorNode.connect(sinkNode);
    sinkNode.connect(audioContext.destination);
  }

  function handleSocketEvent(event: VoiceSocketEvent) {
    switch ((event.type || "").toLowerCase()) {
      case "ready":
        snapshot.connected = true;
        snapshot.state = "listening";
        snapshot.wakeWord = event.wake_word || snapshot.wakeWord;
        emit();
        break;
      case "state":
        if (event.state) {
          const nextState = String(event.state).toLowerCase();
          snapshot.state =
            nextState === "speaking" || nextState === "processing" || nextState === "listening" || nextState === "idle"
              ? (nextState as VoiceClientState)
              : "idle";
          emit();
        }
        break;
      case "wake_word":
        snapshot.wakeWord = event.wake_word || snapshot.wakeWord;
        emit();
        break;
      case "partial_transcript":
        snapshot.partialTranscript = event.text || "";
        emit();
        break;
      case "final_transcript":
        snapshot.partialTranscript = "";
        snapshot.finalTranscript = event.text || "";
        snapshot.state = "processing";
        emit();
        break;
      case "response_text":
        snapshot.responseText = event.text || "";
        emit();
        break;
      case "audio_chunk":
        if (event.audio) {
          playback.enqueue(event.audio);
        }
        break;
      case "interrupted":
        playback.stop();
        snapshot.state = "interrupted";
        emit();
        break;
      case "error":
        snapshot.state = "error";
        snapshot.telemetry.lastError = event.message || "Voice call failed.";
        emit();
        callbacks.onError?.(snapshot.telemetry.lastError);
        break;
      default:
        break;
    }
  }

  async function start() {
    if (websocket || snapshot.connected) {
      return;
    }

    snapshot.state = "connecting";
    snapshot.telemetry.lastError = "";
    emit();

    try {
      await connectMicrophone();
      websocket = new WebSocket(buildVoiceSocketUrl(apiBaseUrl));
      websocket.onopen = () => {
        send({ type: "start" });
      };
      websocket.onmessage = (messageEvent) => {
        try {
          const payload = JSON.parse(String(messageEvent.data)) as VoiceSocketEvent;
          handleSocketEvent(payload);
        } catch (error) {
          const message = error instanceof Error ? error.message : "Voice message parse failed.";
          snapshot.telemetry.lastError = message;
          snapshot.state = "error";
          emit();
          callbacks.onError?.(message);
        }
      };
      websocket.onerror = () => {
        snapshot.telemetry.lastError = "Voice websocket connection failed.";
        snapshot.state = "error";
        emit();
        callbacks.onError?.(snapshot.telemetry.lastError);
      };
      websocket.onclose = () => {
        snapshot.connected = false;
        if (snapshot.state !== "error") {
          snapshot.state = "idle";
        }
        emit();
      };
    } catch (error) {
      const message = error instanceof Error ? error.message : "Microphone could not be opened.";
      snapshot.telemetry.lastError = message;
      snapshot.state = "error";
      emit();
      callbacks.onError?.(message);
      disconnect();
    }
  }

  function interrupt() {
    playback.stop();
    snapshot.state = "interrupted";
    emit();
    send({ type: "interrupt" });
  }

  function disconnect() {
    playback.stop();
    send({ type: "stop" });
    if (websocket) {
      websocket.close();
      websocket = null;
    }
    if (processorNode) {
      processorNode.disconnect();
      processorNode.onaudioprocess = null;
      processorNode = null;
    }
    if (sourceNode) {
      sourceNode.disconnect();
      sourceNode = null;
    }
    if (sinkNode) {
      sinkNode.disconnect();
      sinkNode = null;
    }
    if (audioContext) {
      void audioContext.close();
      audioContext = null;
    }
    if (stream) {
      stream.getTracks().forEach((track) => track.stop());
      stream = null;
    }
    snapshot.connected = false;
    snapshot.state = "idle";
    emit();
  }

  return {
    start,
    interrupt,
    disconnect,
    getSnapshot: () => ({ ...snapshot, telemetry: { ...snapshot.telemetry } }),
  };
}

import { buildWebSocketUrl, jarvisApi, type AndroidCallSessionResponse } from "./jarvis";

export type AndroidCallClientState =
  | "idle"
  | "ringing"
  | "connecting"
  | "listening"
  | "processing"
  | "speaking"
  | "interrupted"
  | "ended"
  | "error";

export interface AndroidCallTelemetry {
  queueDepth: number;
  muted: boolean;
  lastPlaybackStartedAt: string;
  lastPlaybackEndedAt: string;
  lastError: string;
}

export interface AndroidCallSnapshot {
  connected: boolean;
  state: AndroidCallClientState;
  partialTranscript: string;
  finalTranscript: string;
  responseText: string;
  wakeWord: string;
  sessionId: string;
  direction: "inbound" | "outbound" | "";
  status: string;
  callerLabel: string;
  question: string;
  telemetry: AndroidCallTelemetry;
}

export interface AndroidCallRuntimeCallbacks {
  onSnapshot: (snapshot: AndroidCallSnapshot) => void;
  onError?: (message: string) => void;
}

interface AndroidSocketEvent {
  type: string;
  state?: string;
  status?: string;
  text?: string;
  message?: string;
  audio?: string;
  wake_word?: string;
  session?: AndroidCallSessionResponse;
}

function getDeviceId() {
  if (typeof window === "undefined") {
    return "jarvis-android";
  }
  return window.localStorage.getItem("jarvis.deviceId") || "jarvis-android";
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

function buildAndroidCallSocketUrl(apiBaseUrl: string, sessionId: string) {
  return buildWebSocketUrl(`${apiBaseUrl.replace(/\/+$/, "")}/android/calls/ws/${sessionId}`);
}

class PlaybackManager {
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

export function createAndroidCallRuntime(apiBaseUrl: string, callbacks: AndroidCallRuntimeCallbacks) {
  let websocket: WebSocket | null = null;
  let stream: MediaStream | null = null;
  let audioContext: AudioContext | null = null;
  let sourceNode: MediaStreamAudioSourceNode | null = null;
  let processorNode: ScriptProcessorNode | null = null;
  let sinkNode: GainNode | null = null;
  let lastInterruptAt = 0;
  let suppressNextCloseTransition = false;

  const snapshot: AndroidCallSnapshot = {
    connected: false,
    state: "idle",
    partialTranscript: "",
    finalTranscript: "",
    responseText: "",
    wakeWord: "jarvis",
    sessionId: "",
    direction: "",
    status: "idle",
    callerLabel: "Jarvis",
    question: "",
    telemetry: {
      queueDepth: 0,
      muted: false,
      lastPlaybackStartedAt: "",
      lastPlaybackEndedAt: "",
      lastError: "",
    },
  };

  const emit = () => callbacks.onSnapshot({ ...snapshot, telemetry: { ...snapshot.telemetry } });

  const playback = new PlaybackManager({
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
      if (snapshot.connected && snapshot.state !== "ended") {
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
      if (!websocket || websocket.readyState !== WebSocket.OPEN || snapshot.telemetry.muted) {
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
      send({ type: "audio_chunk", audio: toBase64(pcm16) });
    };

    sourceNode.connect(processorNode);
    processorNode.connect(sinkNode);
    sinkNode.connect(audioContext.destination);
  }

  function updateFromSession(session?: AndroidCallSessionResponse) {
    if (!session) {
      return;
    }
    snapshot.sessionId = session.session_id;
    snapshot.direction = session.direction;
    snapshot.status = session.status;
    snapshot.callerLabel = session.caller_label || "Jarvis";
    snapshot.question = session.question || "";
    snapshot.connected = session.connected;
    const nextState = String(session.state || "idle").toLowerCase();
    if (
      nextState === "ringing" ||
      nextState === "connecting" ||
      nextState === "listening" ||
      nextState === "processing" ||
      nextState === "speaking" ||
      nextState === "interrupted" ||
      nextState === "ended" ||
      nextState === "error"
    ) {
      snapshot.state = nextState as AndroidCallClientState;
    }
  }

  function handleSocketEvent(event: AndroidSocketEvent) {
    switch ((event.type || "").toLowerCase()) {
      case "ready":
        updateFromSession(event.session);
        snapshot.connected = true;
        if (snapshot.state === "idle") {
          snapshot.state = snapshot.direction === "inbound" && snapshot.status === "ringing" ? "ringing" : "connecting";
        }
        emit();
        break;
      case "state":
        if (event.state) {
          const nextState = String(event.state).toLowerCase();
          if (
            nextState === "connecting" ||
            nextState === "listening" ||
            nextState === "processing" ||
            nextState === "speaking" ||
            nextState === "idle" ||
            nextState === "interrupted"
          ) {
            snapshot.state = nextState as AndroidCallClientState;
            snapshot.status = nextState === "idle" ? "idle" : "active";
            emit();
          }
        }
        break;
      case "call_status":
        if (event.status) {
          snapshot.status = event.status;
          if (event.status === "rejected" || event.status === "ended") {
            snapshot.state = "ended";
            snapshot.connected = false;
          }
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
        snapshot.telemetry.lastError = event.message || "Android call failed.";
        emit();
        callbacks.onError?.(snapshot.telemetry.lastError);
        break;
      default:
        break;
    }
  }

  function releaseMedia() {
    playback.stop();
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
  }

  function resetSnapshotForNewSession() {
    snapshot.connected = false;
    snapshot.partialTranscript = "";
    snapshot.finalTranscript = "";
    snapshot.responseText = "";
    snapshot.telemetry.queueDepth = 0;
    snapshot.telemetry.lastError = "";
    snapshot.telemetry.lastPlaybackStartedAt = "";
    snapshot.telemetry.lastPlaybackEndedAt = "";
  }

  async function connectToSession(session: AndroidCallSessionResponse, eventType: "start" | "accept") {
    suppressNextCloseTransition = true;
    releaseMedia();
    resetSnapshotForNewSession();
    updateFromSession(session);
    snapshot.state = "connecting";
    emit();

    try {
      await connectMicrophone();
      websocket = new WebSocket(buildAndroidCallSocketUrl(apiBaseUrl, session.session_id));
      websocket.onopen = () => {
        send({ type: eventType });
      };
      websocket.onmessage = (messageEvent) => {
        try {
          const payload = JSON.parse(String(messageEvent.data)) as AndroidSocketEvent;
          handleSocketEvent(payload);
        } catch (error) {
          const message = error instanceof Error ? error.message : "Android call message parse failed.";
          snapshot.telemetry.lastError = message;
          snapshot.state = "error";
          emit();
          callbacks.onError?.(message);
        }
      };
      websocket.onerror = () => {
        snapshot.telemetry.lastError = "Android call websocket connection failed.";
        snapshot.state = "error";
        emit();
        callbacks.onError?.(snapshot.telemetry.lastError);
      };
      websocket.onclose = () => {
        snapshot.connected = false;
        if (suppressNextCloseTransition) {
          suppressNextCloseTransition = false;
          return;
        }
        if (snapshot.state !== "error" && snapshot.state !== "ended") {
          snapshot.state = "ended";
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

  async function startOutboundCall(options: { deviceName?: string; question?: string } = {}) {
    const session = await jarvisApi.createAndroidCallSession({
      device_id: getDeviceId(),
      device_name: options.deviceName || "Jarvis Android",
      question: options.question || "",
    });
    await connectToSession(session, "start");
    return session;
  }

  async function answerIncomingCall(session: AndroidCallSessionResponse) {
    const accepted = await jarvisApi.acceptAndroidCall(session.session_id);
    await connectToSession(accepted, "accept");
    return accepted;
  }

  async function rejectIncomingCall(sessionId: string) {
    const rejected = await jarvisApi.rejectAndroidCall(sessionId);
    updateFromSession(rejected);
    snapshot.state = "ended";
    snapshot.connected = false;
    emit();
    return rejected;
  }

  async function hangup() {
    if (snapshot.sessionId) {
      try {
        await jarvisApi.hangupAndroidCall(snapshot.sessionId);
      } catch {
        // local cleanup still happens
      }
    }
    disconnect();
  }

  async function interrupt() {
    playback.stop();
    snapshot.state = "interrupted";
    emit();
    if (snapshot.sessionId) {
      try {
        await jarvisApi.interruptAndroidCall(snapshot.sessionId);
      } catch {
        // websocket event remains the primary transport
      }
    }
    send({ type: "interrupt" });
  }

  function setMuted(muted: boolean) {
    snapshot.telemetry.muted = muted;
    emit();
  }

  function disconnect(sendHangup = true) {
    suppressNextCloseTransition = true;
    if (sendHangup && snapshot.sessionId) {
      send({ type: "hangup" });
    }
    releaseMedia();
    snapshot.connected = false;
    snapshot.state = "ended";
    snapshot.status = "ended";
    emit();
  }

  return {
    startOutboundCall,
    answerIncomingCall,
    rejectIncomingCall,
    interrupt,
    hangup,
    setMuted,
    disconnect,
    getSnapshot: () => ({ ...snapshot, telemetry: { ...snapshot.telemetry } }),
  };
}

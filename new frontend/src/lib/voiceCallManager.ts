import { openCallSocket } from "./api";

export type VoiceRuntimeState =
  | "off"
  | "idle"
  | "wake"
  | "listening"
  | "processing"
  | "speaking"
  | "reconnecting"
  | "error";

export interface VoiceServerEvent {
  type: string;
  [key: string]: any;
}

type Callbacks = {
  onState?: (state: VoiceRuntimeState) => void;
  onEvent?: (event: VoiceServerEvent) => void;
  onError?: (message: string) => void;
};

function downsampleTo16k(input: Float32Array, inputRate: number): Float32Array {
  const outputRate = 16000;
  if (inputRate === outputRate) return input;
  if (inputRate < outputRate) return input;

  const ratio = inputRate / outputRate;
  const outLength = Math.round(input.length / ratio);
  const out = new Float32Array(outLength);

  let pos = 0;
  for (let i = 0; i < outLength; i += 1) {
    const nextPos = Math.min(input.length, Math.round((i + 1) * ratio));
    let sum = 0;
    let count = 0;
    for (let j = pos; j < nextPos; j += 1) {
      sum += input[j];
      count += 1;
    }
    out[i] = count > 0 ? sum / count : 0;
    pos = nextPos;
  }
  return out;
}

function floatToPcm16(samples: Float32Array): Int16Array {
  const out = new Int16Array(samples.length);
  for (let i = 0; i < samples.length; i += 1) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return out;
}

function int16ToBase64(samples: Int16Array): string {
  const bytes = new Uint8Array(samples.buffer);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    const sub = bytes.subarray(i, i + chunk);
    binary += String.fromCharCode(...sub);
  }
  return btoa(binary);
}

export class VoiceCallManager {
  private callbacks: Callbacks;
  private socket: WebSocket | null = null;
  private running = false;
  private reconnectTimer: number | null = null;
  private reconnectAttempt = 0;
  private manuallyStopped = false;

  private stream: MediaStream | null = null;
  private audioCtx: AudioContext | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private processorNode: ScriptProcessorNode | null = null;

  private readonly FRAME_SAMPLES = 512; // 32ms @ 16kHz
  private sampleBuffer: number[] = [];
  private state: VoiceRuntimeState = "off";

  constructor(callbacks: Callbacks = {}) {
    this.callbacks = callbacks;
  }

  async start(): Promise<void> {
    if (this.running) return;
    this.running = true;
    this.manuallyStopped = false;
    this.setState("reconnecting");

    try {
      await this.startMicCapture();
      this.connectSocket();
    } catch (e: any) {
      this.running = false;
      this.setState("error");
      this.callbacks.onError?.(`Mic denied/unavailable: ${e?.message || String(e)}`);
      throw e;
    }
  }

  stop() {
    this.manuallyStopped = true;
    this.running = false;

    if (this.reconnectTimer != null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }

    this.sendJson({ type: "stop" });
    if (this.socket) {
      try {
        this.socket.close();
      } catch {
        // ignore
      }
      this.socket = null;
    }

    this.stopMicCapture();
    this.sampleBuffer = [];
    this.setState("off");
  }

  interrupt() {
    this.sendJson({ type: "interrupt" });
  }

  isRunning(): boolean {
    return this.running;
  }

  private setState(next: VoiceRuntimeState) {
    if (this.state === next) return;
    this.state = next;
    this.callbacks.onState?.(next);
  }

  private connectSocket() {
    if (!this.running) return;
    const ws = openCallSocket();
    this.socket = ws;

    ws.onopen = () => {
      this.reconnectAttempt = 0;
      this.sendJson({ type: "start" });
    };

    ws.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data) as VoiceServerEvent;
        this.callbacks.onEvent?.(data);
        if (data.type === "state" && typeof data.state === "string") {
          this.setState(data.state as VoiceRuntimeState);
        } else if (data.type === "error") {
          this.setState("error");
          this.callbacks.onError?.(data.message || "Voice error");
        } else if (data.type === "ready" && this.state === "reconnecting") {
          this.setState("idle");
        }
      } catch {
        // ignore non-json
      }
    };

    ws.onerror = () => {
      this.callbacks.onError?.("WebSocket down");
    };

    ws.onclose = () => {
      this.socket = null;
      if (!this.running || this.manuallyStopped) return;
      this.scheduleReconnect();
    };
  }

  private scheduleReconnect() {
    if (!this.running) return;
    this.setState("reconnecting");
    this.reconnectAttempt += 1;
    const delay = Math.min(5000, 500 * 2 ** Math.min(this.reconnectAttempt, 4));
    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = null;
      this.connectSocket();
    }, delay);
  }

  private sendJson(data: Record<string, any>) {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) return;
    this.socket.send(JSON.stringify(data));
  }

  private async startMicCapture() {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
      video: false,
    });

    this.audioCtx = new (window.AudioContext || (window as any).webkitAudioContext)();
    this.sourceNode = this.audioCtx.createMediaStreamSource(this.stream);
    this.processorNode = this.audioCtx.createScriptProcessor(1024, 1, 1);

    this.processorNode.onaudioprocess = (evt: AudioProcessingEvent) => {
      if (!this.running) return;
      const input = evt.inputBuffer.getChannelData(0);
      const down = downsampleTo16k(input, this.audioCtx!.sampleRate);
      for (let i = 0; i < down.length; i += 1) this.sampleBuffer.push(down[i]);

      while (this.sampleBuffer.length >= this.FRAME_SAMPLES) {
        const slice = this.sampleBuffer.slice(0, this.FRAME_SAMPLES);
        this.sampleBuffer = this.sampleBuffer.slice(this.FRAME_SAMPLES);
        const pcm16 = floatToPcm16(new Float32Array(slice));
        const audio = int16ToBase64(pcm16);
        this.sendJson({ type: "audio_chunk", audio });
      }
    };

    this.sourceNode.connect(this.processorNode);
    this.processorNode.connect(this.audioCtx.destination);
  }

  private stopMicCapture() {
    if (this.processorNode) {
      try {
        this.processorNode.disconnect();
      } catch {}
      this.processorNode.onaudioprocess = null;
      this.processorNode = null;
    }
    if (this.sourceNode) {
      try {
        this.sourceNode.disconnect();
      } catch {}
      this.sourceNode = null;
    }
    if (this.audioCtx) {
      try {
        this.audioCtx.close();
      } catch {}
      this.audioCtx = null;
    }
    if (this.stream) {
      for (const track of this.stream.getTracks()) {
        try {
          track.stop();
        } catch {}
      }
      this.stream = null;
    }
  }
}

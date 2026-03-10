import { useEffect, useMemo, useRef, useState } from "react";
import { BellRing, Hand, Mic, MicOff, PhoneCall, PhoneIncoming, PhoneOff, Radio, RefreshCcw, Volume2 } from "lucide-react";
import { motion } from "motion/react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import {
  getApiBaseUrl,
  jarvisApi,
  normalizeError,
  type AndroidCallSessionResponse,
  type SettingsResponse,
} from "../lib/jarvis";
import { recordMissionEvent } from "../lib/missionFeed";
import { pushCompanionNotification } from "../lib/notifications";
import {
  createAndroidCallRuntime,
  type AndroidCallClientState,
  type AndroidCallSnapshot,
} from "../lib/androidCall";

const initialRuntime: AndroidCallSnapshot = {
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

function getDeviceId() {
  if (typeof window === "undefined") {
    return "jarvis-android";
  }
  return window.localStorage.getItem("jarvis.deviceId") || "jarvis-android";
}

export function Voice() {
  const [runtimeState, setRuntimeState] = useState<AndroidCallSnapshot>(initialRuntime);
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [backendStatus, setBackendStatus] = useState("unknown");
  const [incomingCall, setIncomingCall] = useState<AndroidCallSessionResponse | null>(null);
  const [error, setError] = useState("");
  const runtimeRef = useRef<ReturnType<typeof createAndroidCallRuntime> | null>(null);
  const notifiedCallRef = useRef("");

  useEffect(() => {
    let disposed = false;

    async function load() {
      try {
        const [settingsResponse, voiceStatus] = await Promise.all([jarvisApi.settings(), jarvisApi.voiceStatus()]);
        if (disposed) {
          return;
        }
        setSettings(settingsResponse);
        setBackendStatus(String(voiceStatus.state || "unknown"));
      } catch (loadError) {
        if (!disposed) {
          setError(normalizeError(loadError));
        }
      }
    }

    load();
    return () => {
      disposed = true;
    };
  }, []);

  useEffect(() => {
    const runtime = createAndroidCallRuntime(getApiBaseUrl(), {
      onSnapshot(nextSnapshot) {
        setRuntimeState(nextSnapshot);
      },
      onError(message) {
        setError(message);
        recordMissionEvent({
          category: "voice",
          status: "error",
          title: "Android call runtime error",
          description: message,
          source: "voice",
        });
        void pushCompanionNotification({
          title: "JARVIS Call Error",
          body: message,
          tag: "jarvis-call-error",
        });
      },
    });

    runtimeRef.current = runtime;
    return () => {
      runtime.disconnect();
      runtimeRef.current = null;
    };
  }, []);

  useEffect(() => {
    let disposed = false;
    const poll = window.setInterval(async () => {
      if (disposed || runtimeState.connected) {
        return;
      }
      try {
        const sessions = await jarvisApi.listAndroidIncomingCalls(getDeviceId());
        if (disposed) {
          return;
        }
        const nextCall = sessions[0] || null;
        setIncomingCall(nextCall);
        if (nextCall && notifiedCallRef.current !== nextCall.session_id) {
          notifiedCallRef.current = nextCall.session_id;
          void pushCompanionNotification({
            title: `${nextCall.caller_label || "Jarvis"} is calling`,
            body: nextCall.question || "Tap to answer the incoming Jarvis call.",
            tag: `jarvis-call-${nextCall.session_id}`,
          });
        }
        if (!nextCall) {
          notifiedCallRef.current = "";
        }
      } catch {
        // keep polling lightweight and quiet
      }
    }, 4000);

    return () => {
      disposed = true;
      window.clearInterval(poll);
    };
  }, [runtimeState.connected]);

  useEffect(() => {
    if (runtimeState.state === "speaking" && runtimeState.responseText) {
      recordMissionEvent({
        category: "voice",
        status: "active",
        title: "Jarvis is speaking in call mode",
        description: runtimeState.responseText,
        source: "voice",
      });
    }
  }, [runtimeState.responseText, runtimeState.state]);

  const stateLabels: Record<AndroidCallClientState, string> = useMemo(
    () => ({
      idle: "Call standby",
      ringing: "Incoming Jarvis call...",
      connecting: "Connecting to Jarvis...",
      listening: "Listening for you...",
      processing: "Thinking through the request...",
      speaking: "Speaking back now",
      interrupted: "Interrupted and returning to listen",
      ended: "Call ended",
      error: "Call unavailable",
    }),
    [],
  );

  const stateColors: Record<AndroidCallClientState, string> = useMemo(
    () => ({
      idle: "#6b6b80",
      ringing: "#ffb800",
      connecting: "#00d4ff",
      listening: "#00d4ff",
      processing: "#8b5cf6",
      speaking: "#00e676",
      interrupted: "#ffb800",
      ended: "#6b6b80",
      error: "#ff3b5c",
    }),
    [],
  );

  const state = runtimeState.state;
  const rings = [1, 2, 3, 4];

  async function startCall() {
    try {
      setError("");
      setIncomingCall(null);
      await runtimeRef.current?.startOutboundCall({ deviceName: "Jarvis Android" });
      recordMissionEvent({
        category: "voice",
        status: "active",
        title: "Android call started",
        description: "Outbound live Jarvis call is active on this device.",
        source: "voice",
      });
    } catch (startError) {
      setError(normalizeError(startError));
    }
  }

  async function answerCall() {
    if (!incomingCall) {
      return;
    }
    try {
      setError("");
      await runtimeRef.current?.answerIncomingCall(incomingCall);
      notifiedCallRef.current = "";
      setIncomingCall(null);
    } catch (answerError) {
      setError(normalizeError(answerError));
    }
  }

  async function rejectCall() {
    if (!incomingCall) {
      return;
    }
    try {
      await runtimeRef.current?.rejectIncomingCall(incomingCall.session_id);
      notifiedCallRef.current = "";
      setIncomingCall(null);
    } catch (rejectError) {
      setError(normalizeError(rejectError));
    }
  }

  async function hangupCall() {
    await runtimeRef.current?.hangup();
    notifiedCallRef.current = "";
    recordMissionEvent({
      category: "voice",
      status: "info",
      title: "Android call ended",
      description: "The live Jarvis call was closed on this device.",
      source: "voice",
    });
  }

  async function interruptCall() {
    try {
      await runtimeRef.current?.interrupt();
    } catch (interruptError) {
      setError(normalizeError(interruptError));
    }
  }

  function toggleMute() {
    runtimeRef.current?.setMuted(!runtimeState.telemetry.muted);
  }

  async function refreshStatus() {
    try {
      setError("");
      const [voiceStatus, incoming] = await Promise.all([
        jarvisApi.voiceStatus(),
        jarvisApi.listAndroidIncomingCalls(getDeviceId()),
      ]);
      setBackendStatus(String(voiceStatus.state || "unknown"));
      setIncomingCall(incoming[0] || null);
      if (!incoming[0]) {
        notifiedCallRef.current = "";
      }
    } catch (refreshError) {
      setError(normalizeError(refreshError));
    }
  }

  const primaryButtonMode = incomingCall && !runtimeState.connected ? "incoming" : runtimeState.connected ? "hangup" : "start";

  return (
    <div className="h-full flex flex-col relative overflow-hidden px-4 pt-12 pb-24">
      <div
        className="absolute inset-0 opacity-20"
        style={{
          background: `radial-gradient(circle at 50% 30%, ${stateColors[state]}20 0%, transparent 62%)`,
          transition: "background 0.8s ease",
        }}
      />

      <div className="relative flex items-center justify-between mb-6">
        <div>
          <p className="text-[10px] text-[#4a4a5e] uppercase tracking-[0.3em]">Android Call</p>
          <h2 className="text-white text-lg" style={{ fontWeight: 600 }}>Jarvis Call Platform</h2>
        </div>
        <div className="px-2.5 py-1 rounded-full border border-[rgba(255,255,255,0.06)] bg-[rgba(255,255,255,0.03)] text-[10px] text-[#a0a0b8]">
          Backend {backendStatus}
        </div>
      </div>

      <div className="relative flex items-center justify-center mt-2">
        {rings.map((ring) => (
          <motion.div
            key={ring}
            className="absolute rounded-full border"
            style={{ borderColor: `${stateColors[state]}18` }}
            animate={
              state !== "idle" && state !== "ended"
                ? {
                    width: [80 + ring * 38, 88 + ring * 44, 80 + ring * 38],
                    height: [80 + ring * 38, 88 + ring * 44, 80 + ring * 38],
                    opacity: [0.18, 0.38, 0.18],
                  }
                : { width: 80 + ring * 38, height: 80 + ring * 38, opacity: 0.08 }
            }
            transition={{ duration: 2.2 + ring * 0.35, repeat: Infinity, ease: "easeInOut", delay: ring * 0.12 }}
          />
        ))}

        <motion.button
          onClick={primaryButtonMode === "incoming" ? answerCall : primaryButtonMode === "hangup" ? hangupCall : startCall}
          className="relative z-10 w-28 h-28 rounded-full flex items-center justify-center"
          style={{
            background: `radial-gradient(circle, ${stateColors[state]}28 0%, ${stateColors[state]}08 70%)`,
            boxShadow:
              runtimeState.connected || incomingCall ? `0 0 60px ${stateColors[state]}30` : "none",
            border: `1px solid ${stateColors[state]}44`,
          }}
          animate={
            state === "ringing" || state === "listening"
              ? { scale: [1, 1.05, 1] }
              : state === "processing"
                ? { scale: [1, 0.98, 1] }
                : { scale: 1 }
          }
          transition={{ duration: 1.6, repeat: Infinity, ease: "easeInOut" }}
          whileTap={{ scale: 0.96 }}
        >
          {primaryButtonMode === "incoming" ? (
            <PhoneIncoming className="w-8 h-8 text-[#ffb800]" />
          ) : !runtimeState.connected ? (
            <PhoneCall className="w-8 h-8 text-[#00d4ff]" />
          ) : state === "speaking" ? (
            <Volume2 className="w-8 h-8 text-[#00e676]" />
          ) : state === "processing" ? (
            <motion.div animate={{ rotate: 360 }} transition={{ duration: 2, repeat: Infinity, ease: "linear" }}>
              <div className="w-8 h-8 rounded-full border-2 border-[#8b5cf6] border-t-transparent" />
            </motion.div>
          ) : (
            <PhoneOff className="w-8 h-8 text-[#ff808f]" />
          )}
        </motion.button>
      </div>

      <motion.p
        className="mt-8 text-sm text-center"
        style={{ color: stateColors[state] }}
        animate={{ opacity: [0.72, 1, 0.72] }}
        transition={{ duration: 2, repeat: Infinity }}
      >
        {incomingCall && !runtimeState.connected ? `${incomingCall.caller_label || "Jarvis"} is calling` : stateLabels[state]}
      </motion.p>
      <p className="text-[10px] text-[#3a3a4e] mt-1 text-center">
        Wake word "{runtimeState.wakeWord || String(settings?.settings?.wake_word || "jarvis")}"
      </p>

      {(incomingCall || runtimeState.sessionId) && (
        <GlassPanel className="p-4 mt-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-[10px] uppercase tracking-[0.2em] text-[#4a4a5e] mb-1">Live session</div>
              <p className="text-white text-sm">{incomingCall?.caller_label || runtimeState.callerLabel || "Jarvis"}</p>
              <p className="text-[11px] text-[#8c8ca4] mt-1">
                {(incomingCall?.question || runtimeState.question || "Hands-free Jarvis call").trim()}
              </p>
            </div>
            <div className="text-right text-[10px] text-[#8c8ca4]">
              <div>{runtimeState.direction || incomingCall?.direction || "inbound"}</div>
              <div>{runtimeState.sessionId || incomingCall?.session_id || "--"}</div>
            </div>
          </div>
          {incomingCall && !runtimeState.connected && (
            <div className="grid grid-cols-2 gap-3 mt-4">
              <button
                onClick={answerCall}
                className="flex items-center justify-center gap-2 px-3 py-3 rounded-2xl bg-[rgba(0,212,255,0.14)] border border-[rgba(0,212,255,0.24)] text-[#00d4ff]"
              >
                <PhoneIncoming className="w-4 h-4" />
                <span className="text-[11px]">Answer</span>
              </button>
              <button
                onClick={rejectCall}
                className="flex items-center justify-center gap-2 px-3 py-3 rounded-2xl bg-[rgba(255,59,92,0.14)] border border-[rgba(255,59,92,0.24)] text-[#ff808f]"
              >
                <PhoneOff className="w-4 h-4" />
                <span className="text-[11px]">Reject</span>
              </button>
            </div>
          )}
        </GlassPanel>
      )}

      <div className="grid grid-cols-2 gap-3 mt-6">
        <GlassPanel className="p-4">
          <div className="text-[10px] text-[#6b6b80] mb-2" style={{ fontWeight: 500 }}>Playback</div>
          <div className="space-y-2 text-[11px] text-[#a0a0b8]">
            <div className="flex justify-between">
              <span>Queue</span>
              <span className="text-[#e2e2ea]">{runtimeState.telemetry.queueDepth}</span>
            </div>
            <div className="flex justify-between">
              <span>Muted</span>
              <span className="text-[#e2e2ea]">{runtimeState.telemetry.muted ? "Yes" : "No"}</span>
            </div>
            <div className="flex justify-between">
              <span>Playback</span>
              <span className="text-[#e2e2ea]">{runtimeState.telemetry.lastPlaybackStartedAt ? "active" : "--"}</span>
            </div>
          </div>
        </GlassPanel>
        <GlassPanel className="p-4">
          <div className="text-[10px] text-[#6b6b80] mb-2" style={{ fontWeight: 500 }}>Call State</div>
          <div className="space-y-2 text-[11px] text-[#a0a0b8]">
            <div className="flex justify-between">
              <span>Connected</span>
              <span className="text-[#e2e2ea]">{runtimeState.connected ? "Yes" : "No"}</span>
            </div>
            <div className="flex justify-between">
              <span>Status</span>
              <span className="text-[#e2e2ea]">{runtimeState.status}</span>
            </div>
            <div className="flex justify-between">
              <span>Direction</span>
              <span className="text-[#e2e2ea]">{runtimeState.direction || (incomingCall ? "inbound" : "--")}</span>
            </div>
          </div>
        </GlassPanel>
      </div>

      <GlassPanel className="p-4 mt-4">
        <div className="flex items-center gap-2 mb-3">
          <Radio className="w-3.5 h-3.5 text-[#00d4ff]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Conversation Trace</span>
        </div>
        <div className="space-y-3 text-[12px]">
          <div>
            <div className="text-[10px] uppercase tracking-[0.2em] text-[#4a4a5e] mb-1">Partial</div>
            <p className="text-[#8c8ca4] min-h-[20px]">{runtimeState.partialTranscript || "Waiting for speech..."}</p>
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-[0.2em] text-[#4a4a5e] mb-1">Final transcript</div>
            <p className="text-[#d0d0dd] min-h-[20px]">{runtimeState.finalTranscript || "No finalized utterance yet."}</p>
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-[0.2em] text-[#4a4a5e] mb-1">Jarvis reply</div>
            <p className="text-[#8de7ff] min-h-[20px]">{runtimeState.responseText || "No spoken response yet."}</p>
          </div>
          {(error || runtimeState.telemetry.lastError) && (
            <div className="flex gap-2 pt-2 border-t border-[rgba(255,255,255,0.04)]">
              <BellRing className="w-3.5 h-3.5 text-[#ff3b5c] shrink-0 mt-0.5" />
              <p className="text-[11px] text-[#ffb3c1] leading-relaxed">{error || runtimeState.telemetry.lastError}</p>
            </div>
          )}
        </div>
      </GlassPanel>

      <div className="absolute bottom-24 left-4 right-4 grid grid-cols-4 gap-3">
        <button
          onClick={refreshStatus}
          className="flex items-center justify-center gap-2 px-3 py-3 rounded-2xl bg-[rgba(255,255,255,0.04)] border border-[rgba(255,255,255,0.06)] text-[#6b6b80]"
        >
          <RefreshCcw className="w-4 h-4" />
          <span className="text-[11px]">Refresh</span>
        </button>
        <button
          onClick={toggleMute}
          disabled={!runtimeState.connected}
          className="flex items-center justify-center gap-2 px-3 py-3 rounded-2xl bg-[rgba(255,255,255,0.04)] border border-[rgba(255,255,255,0.06)] text-[#a0a0b8] disabled:opacity-40"
        >
          {runtimeState.telemetry.muted ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          <span className="text-[11px]">{runtimeState.telemetry.muted ? "Unmute" : "Mute"}</span>
        </button>
        <button
          onClick={interruptCall}
          disabled={!runtimeState.connected}
          className="flex items-center justify-center gap-2 px-3 py-3 rounded-2xl bg-[rgba(255,184,0,0.1)] border border-[rgba(255,184,0,0.18)] text-[#ffb800] disabled:opacity-40"
        >
          <Hand className="w-4 h-4" />
          <span className="text-[11px]">Interrupt</span>
        </button>
        <button
          onClick={runtimeState.connected ? hangupCall : startCall}
          className={`flex items-center justify-center gap-2 px-3 py-3 rounded-2xl border text-[11px] ${
            runtimeState.connected
              ? "bg-[rgba(255,59,92,0.15)] border-[rgba(255,59,92,0.3)] text-[#ff808f]"
              : "bg-[rgba(0,212,255,0.1)] border-[rgba(0,212,255,0.2)] text-[#00d4ff]"
          }`}
        >
          {runtimeState.connected ? <PhoneOff className="w-4 h-4" /> : <PhoneCall className="w-4 h-4" />}
          <span>{runtimeState.connected ? "Hang up" : "Call"}</span>
        </button>
      </div>
    </div>
  );
}

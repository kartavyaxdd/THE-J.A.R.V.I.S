import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Ear, Layers3, PhoneIncoming, PhoneOff, RefreshCcw, Shield, Sparkles } from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import { createAndroidCompanionRuntime, type AndroidCompanionSnapshot } from "../lib/androidCompanion";
import { normalizeError } from "../lib/jarvis";

const initialSnapshot: AndroidCompanionSnapshot = {
  sessionId: "",
  callId: "",
  connected: false,
  monitoring: false,
  provider: "cellular",
  callState: "idle",
  callerLabel: "Unknown caller",
  callerNumber: "",
  callerContext: "",
  capabilities: {
    canDetectCalls: false,
    canDetectVoipCalls: false,
    canShowOverlay: false,
    canCaptureMicDuringCall: false,
    canCaptureCallAudio: false,
    requiresDefaultDialer: true,
    supportsFullTranscription: false,
    hasPhoneStatePermission: false,
    hasContactsPermission: false,
    hasNotificationPermission: false,
    hasNotificationListenerAccess: false,
    monitoringEnabled: false,
  },
  transcriptionMode: "unavailable",
  liveTranscript: "",
  liveSuggestions: [],
  suggestionsStatus: "idle",
  notesDraft: "",
  summaryText: "",
  actionItems: [],
  summaryStatus: "idle",
  lastError: "",
};

export function PhoneCompanion() {
  const [snapshot, setSnapshot] = useState<AndroidCompanionSnapshot>(initialSnapshot);
  const [manualTranscript, setManualTranscript] = useState("");
  const [error, setError] = useState("");
  const runtimeRef = useRef<ReturnType<typeof createAndroidCompanionRuntime> | null>(null);

  useEffect(() => {
    const runtime = createAndroidCompanionRuntime({
      onSnapshot(nextSnapshot) {
        setSnapshot(nextSnapshot);
      },
      onError(message) {
        setError(message);
      },
    });

    runtimeRef.current = runtime;
    void runtime.initialize().catch((runtimeError) => setError(normalizeError(runtimeError)));

    return () => {
      void runtime.disconnect();
      runtimeRef.current = null;
    };
  }, []);

  function capabilityLabel() {
    if (snapshot.capabilities.supportsFullTranscription || snapshot.capabilities.canCaptureCallAudio) {
      return "Full transcription supported";
    }
    if (snapshot.capabilities.canCaptureMicDuringCall) {
      return "Partial transcription only";
    }
    return "Transcription unavailable on this device";
  }

  function companionStageLabel() {
    if (snapshot.summaryStatus === "processing") {
      return "Generating summary";
    }
    if (snapshot.callState === "ended") {
      return "Call ended";
    }
    if (snapshot.callState !== "idle" && !snapshot.connected) {
      return "Syncing companion";
    }
    if (snapshot.suggestionsStatus === "processing") {
      return "Preparing live coaching";
    }
    if (snapshot.callState === "offhook" || snapshot.callState === "active") {
      return "Listening";
    }
    if (snapshot.callState === "ringing") {
      return "Incoming call";
    }
    return "Listening";
  }

  async function handleRequestPermissions() {
    try {
      setError("");
      await runtimeRef.current?.requestPermissions();
    } catch (runtimeError) {
      setError(normalizeError(runtimeError));
    }
  }

  async function handleRequestOverlay() {
    try {
      setError("");
      await runtimeRef.current?.requestOverlayPermission();
    } catch (runtimeError) {
      setError(normalizeError(runtimeError));
    }
  }

  async function handleRequestNotificationAccess() {
    try {
      setError("");
      await runtimeRef.current?.requestNotificationAccess();
    } catch (runtimeError) {
      setError(normalizeError(runtimeError));
    }
  }

  async function handleRefresh() {
    try {
      setError("");
      await runtimeRef.current?.refreshCapabilities();
    } catch (runtimeError) {
      setError(normalizeError(runtimeError));
    }
  }

  async function handleFinalize() {
    try {
      setError("");
      await runtimeRef.current?.finalizeSession();
    } catch (runtimeError) {
      setError(normalizeError(runtimeError));
    }
  }

  function handleManualTranscriptAdd() {
    if (!manualTranscript.trim()) {
      return;
    }
    runtimeRef.current?.addManualTranscript(manualTranscript);
    setManualTranscript("");
  }

  return (
    <div className="h-full flex flex-col px-4 pt-12 pb-24 gap-4 bg-[#0a0a0f]">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[10px] uppercase tracking-[0.32em] text-[#4a4a5e]">Call Companion</p>
          <h2 className="text-white text-lg" style={{ fontWeight: 600 }}>Phone + WhatsApp Companion</h2>
          <p className="text-[#7c7c96] text-sm mt-1">
            Native Android companion for phone and WhatsApp calls with honest capability gating and one shared surface.
          </p>
        </div>
        <button
          onClick={handleRefresh}
          className="w-10 h-10 rounded-full border border-[rgba(255,255,255,0.06)] bg-[rgba(255,255,255,0.03)] flex items-center justify-center text-[#c7c7db]"
        >
          <RefreshCcw className="w-4 h-4" />
        </button>
      </div>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-[rgba(0,212,255,0.08)] border border-[rgba(0,212,255,0.18)] flex items-center justify-center text-[#00d4ff]">
            {snapshot.callState === "ended" ? <PhoneOff className="w-5 h-5" /> : <PhoneIncoming className="w-5 h-5" />}
          </div>
          <div className="min-w-0">
            <div className="text-white text-base" style={{ fontWeight: 500 }}>{snapshot.callerLabel || "Unknown caller"}</div>
            <div className="text-[#7c7c96] text-sm">{snapshot.callerNumber || "No phone number captured yet"}</div>
            <div className="flex items-center gap-2 mt-1">
              <div className="text-[11px] text-[#00d4ff] uppercase tracking-[0.2em]">{snapshot.callState}</div>
              <div className="text-[10px] uppercase tracking-[0.22em] text-[#7c7c96]">
                {snapshot.provider === "whatsapp" ? "WhatsApp" : "Cellular"}
              </div>
            </div>
            <div className="text-[11px] text-[#9ea7c7] mt-1">{companionStageLabel()}</div>
          </div>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-2 text-[12px]">
          <div className="rounded-2xl border border-[rgba(255,255,255,0.06)] bg-[rgba(255,255,255,0.02)] p-3">
            <div className="text-[#6b6b80]">Monitoring</div>
            <div className="text-white mt-1">{snapshot.monitoring ? "Enabled" : "Disabled"}</div>
          </div>
          <div className="rounded-2xl border border-[rgba(255,255,255,0.06)] bg-[rgba(255,255,255,0.02)] p-3">
            <div className="text-[#6b6b80]">Socket</div>
            <div className="text-white mt-1">{snapshot.connected ? "Connected" : "Idle"}</div>
          </div>
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 text-white">
          <Shield className="w-4 h-4 text-[#00d4ff]" />
          <span style={{ fontWeight: 500 }}>Capabilities</span>
        </div>
        <p className="text-sm text-[#a0a0b8] mt-2">{capabilityLabel()}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            onClick={handleRequestPermissions}
            className="px-3 py-2 rounded-xl text-sm bg-[rgba(0,212,255,0.1)] text-[#00d4ff] border border-[rgba(0,212,255,0.18)]"
          >
            Request Permissions
          </button>
          <button
            onClick={handleRequestOverlay}
            className="px-3 py-2 rounded-xl text-sm bg-[rgba(255,255,255,0.04)] text-white border border-[rgba(255,255,255,0.08)]"
          >
            Enable Overlay
          </button>
          <button
            onClick={handleRequestNotificationAccess}
            className="px-3 py-2 rounded-xl text-sm bg-[rgba(37,211,102,0.12)] text-[#57d985] border border-[rgba(37,211,102,0.22)]"
          >
            Enable WhatsApp Detection
          </button>
        </div>
        <div className="mt-3 text-[12px] text-[#7c7c96] space-y-1">
          <div>Cellular calls: {snapshot.capabilities.canDetectCalls ? "available" : "blocked"}</div>
          <div>WhatsApp detection: {snapshot.capabilities.canDetectVoipCalls ? "available" : "blocked"}</div>
          <div>Overlay: {snapshot.capabilities.canShowOverlay ? "granted" : "not granted"}</div>
          <div>Notification access: {snapshot.capabilities.hasNotificationListenerAccess ? "granted" : "not granted"}</div>
          <div>Mic during call: {snapshot.capabilities.canCaptureMicDuringCall ? "supported" : "not supported"}</div>
          <div>Call audio capture: {snapshot.capabilities.canCaptureCallAudio ? "supported" : "not supported"}</div>
        </div>
        <p className="mt-3 text-[12px] text-[#6f7187]">
          WhatsApp call detection is notification-based, so it should be treated as best-effort unless a real test call confirms it on this device.
        </p>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 text-white">
          <Layers3 className="w-4 h-4 text-[#00d4ff]" />
          <span style={{ fontWeight: 500 }}>Caller Context</span>
        </div>
        <p className="text-sm text-[#a0a0b8] mt-2">
          {snapshot.callerContext || "Jarvis will fill this once a real phone call is detected."}
        </p>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 text-white">
          <Ear className="w-4 h-4 text-[#00d4ff]" />
          <span style={{ fontWeight: 500 }}>Transcript</span>
        </div>
        <p className="text-sm text-[#a0a0b8] mt-2">
          {snapshot.transcriptionMode === "unavailable"
            ? `Live ${snapshot.provider === "whatsapp" ? "WhatsApp " : ""}call transcription is unavailable on this device. Use manual transcript notes below.`
            : snapshot.liveTranscript || "Waiting for transcript data..."}
        </p>
        {snapshot.transcriptionMode === "unavailable" && (
          <div className="mt-3 flex gap-2">
            <input
              value={manualTranscript}
              onChange={(event) => setManualTranscript(event.target.value)}
              placeholder="Add a manual transcript snippet"
              className="flex-1 rounded-xl bg-[rgba(255,255,255,0.04)] border border-[rgba(255,255,255,0.08)] px-3 py-2 text-sm text-white outline-none"
            />
            <button
              onClick={handleManualTranscriptAdd}
              className="px-3 py-2 rounded-xl text-sm bg-[rgba(255,255,255,0.08)] text-white border border-[rgba(255,255,255,0.1)]"
            >
              Add
            </button>
          </div>
        )}
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 text-white">
          <Sparkles className="w-4 h-4 text-[#00d4ff]" />
          <span style={{ fontWeight: 500 }}>Live Suggestions</span>
        </div>
        <div className="mt-3 space-y-2">
          {snapshot.liveSuggestions.length === 0 ? (
            <p className="text-sm text-[#7c7c96]">
              {snapshot.suggestionsStatus === "processing"
                ? "Preparing live coaching..."
                : "Starter guidance will appear as soon as the companion syncs."}
            </p>
          ) : (
            snapshot.liveSuggestions.map((item) => (
              <div key={item} className="rounded-2xl bg-[rgba(255,255,255,0.03)] border border-[rgba(255,255,255,0.06)] px-3 py-2 text-sm text-[#d7d7e7]">
                {item}
              </div>
            ))
          )}
        </div>
        <button
          onClick={() => runtimeRef.current?.requestSuggestions()}
          className="mt-3 px-3 py-2 rounded-xl text-sm bg-[rgba(0,212,255,0.1)] text-[#00d4ff] border border-[rgba(0,212,255,0.18)]"
        >
          Refresh Suggestions
        </button>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="text-white" style={{ fontWeight: 500 }}>Call Notes</div>
        <textarea
          value={snapshot.notesDraft}
          onChange={(event) => runtimeRef.current?.updateNotes(event.target.value)}
          placeholder="Capture promises, follow-ups, or anything you do not want to lose..."
          className="mt-3 h-32 w-full rounded-2xl bg-[rgba(255,255,255,0.04)] border border-[rgba(255,255,255,0.08)] px-3 py-3 text-sm text-white outline-none resize-none"
        />
        <button
          onClick={handleFinalize}
          className="mt-3 px-3 py-2 rounded-xl text-sm bg-[rgba(255,59,92,0.12)] text-[#ff6b88] border border-[rgba(255,59,92,0.2)]"
        >
          Finalize Summary
        </button>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="text-white" style={{ fontWeight: 500 }}>Post-Call Summary</div>
        <p className="text-sm text-[#a0a0b8] mt-3">
          {snapshot.summaryStatus === "processing"
            ? "Call ended. Generating a summary from notes and transcript..."
            : snapshot.summaryText || "No summary yet. End or finalize the companion session to generate one."}
        </p>
        {snapshot.actionItems.length > 0 && (
          <div className="mt-3 space-y-2">
            {snapshot.actionItems.map((item) => (
              <div key={item} className="rounded-2xl bg-[rgba(255,255,255,0.03)] border border-[rgba(255,255,255,0.06)] px-3 py-2 text-sm text-[#d7d7e7]">
                {item}
              </div>
            ))}
          </div>
        )}
      </GlassPanel>

      {(error || snapshot.lastError) && (
        <div className="rounded-2xl border border-[rgba(255,99,132,0.2)] bg-[rgba(255,99,132,0.08)] px-4 py-3 text-sm text-[#ff9fb2] flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
          <span>{error || snapshot.lastError}</span>
        </div>
      )}
    </div>
  );
}

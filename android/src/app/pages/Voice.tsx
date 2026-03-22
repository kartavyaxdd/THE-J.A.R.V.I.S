import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import {
  BellRing,
  Globe,
  Hand,
  MessageSquare,
  Mic,
  MicOff,
  Monitor,
  Radio,
  RefreshCcw,
  Shield,
  Volume2,
  Zap,
} from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import {
  addAssistantListener,
  confirmAssistantPendingAction,
  dismissAssistant,
  executeAssistantAction,
  getAssistantState,
  interruptAssistantVoice,
  isAssistantNativeAvailable,
  requestAssistantBatterySettings,
  requestAssistantNotificationSettings,
  requestDefaultAssistantSettings,
  rejectAssistantPendingAction,
  requestAssistantOverlayPermission,
  requestAssistantPermissions,
  setAssistantMuted,
  startAssistant,
  startAssistantVoiceSession,
  stopAssistant,
  stopAssistantVoiceSession,
  type AssistantClientState,
  type AssistantSnapshot,
} from "../lib/assistantNative";
import { getAssistantReadinessSteps, getAssistantRuntimeAlert, type AssistantReadinessAction } from "../lib/assistantReadiness";
import { getApiBaseUrl, normalizeError } from "../lib/jarvis";
import { recordMissionEvent } from "../lib/missionFeed";

const INITIAL_SNAPSHOT: AssistantSnapshot = {
  configured: false,
  serviceActive: false,
  connected: false,
  state: "idle",
  status: "idle",
  sessionId: "",
  wakeWord: "jarvis",
  partialTranscript: "",
  finalTranscript: "",
  responseText: "",
  lastError: "",
  updatedAt: "",
  telemetry: {
    queueDepth: 0,
    muted: false,
    lastPlaybackStartedAt: "",
    lastPlaybackEndedAt: "",
    lastError: "",
    audioRoute: "",
  },
  capabilities: {
    configured: false,
    serviceActive: false,
    hasMicrophonePermission: false,
    hasNotificationPermission: false,
    canShowOverlay: false,
    ignoresBatteryOptimizations: false,
    supportsQuickTile: false,
    supportsShareTarget: false,
    supportsDefaultAssistEntry: false,
  },
};

export function Voice() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [snapshot, setSnapshot] = useState<AssistantSnapshot>(INITIAL_SNAPSHOT);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const permissionsPromptedRef = useRef(false);
  const autoTalkStartedRef = useRef(false);

  useEffect(() => {
    if (!isAssistantNativeAvailable()) {
      return;
    }

    let disposed = false;
    const subscriptions: Array<{ remove: () => Promise<void> }> = [];

    async function load() {
      try {
        const nextSnapshot = await getAssistantState();
        if (!disposed) {
          setSnapshot(nextSnapshot);
        }
      } catch (loadError) {
        if (!disposed) {
          setError(normalizeError(loadError));
        }
      }
    }

    void load();
    void addAssistantListener("assistant_state", (payload) => {
      if (disposed) {
        return;
      }
      setSnapshot(payload as AssistantSnapshot);
      if (payload?.lastError) {
        setError(String(payload.lastError));
      } else if (payload?.telemetry?.lastError) {
        setError(String(payload.telemetry.lastError));
      } else {
        setError("");
      }
    }).then((subscription) => {
      if (subscription) {
        subscriptions.push(subscription);
      }
    });

    return () => {
      disposed = true;
      subscriptions.forEach((subscription) => {
        void subscription.remove();
      });
    };
  }, []);

  const stateLabels: Record<AssistantClientState, string> = useMemo(
    () => ({
      idle: "Assistant standby",
      armed: "Ready from anywhere on your phone",
      connecting: "Connecting to Jarvis voice",
      wake: "Wake word detected",
      listening: "Listening for you",
      processing: "Thinking through the request",
      thinking_fast: "Thinking fast",
      speaking: "Speaking back now",
      acting: "Taking action",
      interrupted: "Interrupted and listening again",
      suspended: "Assistant suspended",
      error: "Assistant needs attention",
      ended: "Voice session ended",
    }),
    [],
  );

  const shouldAutoStartVoice = searchParams.get("assistantAutostart") === "1";

  const stateColors: Record<AssistantClientState, string> = useMemo(
    () => ({
      idle: "#6b6b80",
      armed: "#00d4ff",
      connecting: "#00d4ff",
      wake: "#00d4ff",
      listening: "#00d4ff",
      processing: "#8b5cf6",
      thinking_fast: "#8b5cf6",
      speaking: "#00e676",
      acting: "#ffb800",
      interrupted: "#ffb800",
      suspended: "#6b6b80",
      error: "#ff3b5c",
      ended: "#6b6b80",
    }),
    [],
  );

  const currentStateColor = stateColors[snapshot.state] || stateColors.idle;
  const runtimeModeLabel = snapshot.connected ? snapshot.state : snapshot.serviceActive ? snapshot.state : "stopped";
  const launchReadiness = snapshot.launchReadiness;
  const assistantReadinessSteps = getAssistantReadinessSteps(snapshot);
  const assistantRuntimeAlert = getAssistantRuntimeAlert(snapshot);

  useEffect(() => {
    if (!shouldAutoStartVoice || permissionsPromptedRef.current) {
      return;
    }
    if (snapshot.capabilities.hasMicrophonePermission && snapshot.capabilities.hasNotificationPermission) {
      return;
    }
    permissionsPromptedRef.current = true;
    setError("Grant microphone and notification access so J.A.R.V.I.S can answer from anywhere on your phone.");
    void requestPermissions();
  }, [
    shouldAutoStartVoice,
    snapshot.capabilities.hasMicrophonePermission,
    snapshot.capabilities.hasNotificationPermission,
  ]);

  useEffect(() => {
    if (!shouldAutoStartVoice || autoTalkStartedRef.current) {
      return;
    }
    if (
      !snapshot.configured
      || !snapshot.serviceActive
      || snapshot.connected
      || busy
      || Boolean(snapshot.sessionId)
      || ["connecting", "wake", "listening", "processing", "thinking_fast", "speaking", "acting", "interrupted"].includes(snapshot.state)
    ) {
      return;
    }
    if (!snapshot.capabilities.hasMicrophonePermission || !snapshot.capabilities.hasNotificationPermission) {
      return;
    }
    autoTalkStartedRef.current = true;
    void activateAssistant();
  }, [
    busy,
    shouldAutoStartVoice,
    snapshot.capabilities.hasMicrophonePermission,
    snapshot.capabilities.hasNotificationPermission,
    snapshot.configured,
    snapshot.connected,
    snapshot.serviceActive,
  ]);

  async function refreshState() {
    try {
      setBusy(true);
      setError("");
      setSnapshot(await getAssistantState());
    } catch (refreshError) {
      setError(normalizeError(refreshError));
    } finally {
      setBusy(false);
    }
  }

  async function activateAssistant() {
    try {
      setBusy(true);
      setError("");
      setSnapshot(await startAssistant());
      setSnapshot(await startAssistantVoiceSession());
      recordMissionEvent({
        category: "voice",
        status: "active",
        title: "Native assistant voice started",
        description: "JARVIS voice was invoked from the Android runtime.",
        source: "assistant-runtime",
      });
    } catch (startError) {
      setError(normalizeError(startError));
    } finally {
      setBusy(false);
    }
  }

  async function hangupVoice() {
    try {
      setBusy(true);
      setError("");
      setSnapshot(await stopAssistantVoiceSession());
    } catch (stopError) {
      setError(normalizeError(stopError));
    } finally {
      setBusy(false);
    }
  }

  async function shutdownAssistant() {
    try {
      setBusy(true);
      setError("");
      setSnapshot(await stopAssistant());
    } catch (stopError) {
      setError(normalizeError(stopError));
    } finally {
      setBusy(false);
    }
  }

  async function interruptVoice() {
    try {
      setSnapshot(await interruptAssistantVoice());
    } catch (interruptError) {
      setError(normalizeError(interruptError));
    }
  }

  async function toggleMute() {
    try {
      setSnapshot(await setAssistantMuted(!snapshot.telemetry.muted));
    } catch (muteError) {
      setError(normalizeError(muteError));
    }
  }

  async function requestPermissions() {
    try {
      const nextSnapshot = await requestAssistantPermissions();
      setSnapshot(nextSnapshot);
      if (
        shouldAutoStartVoice
        && nextSnapshot.capabilities.hasMicrophonePermission
        && nextSnapshot.capabilities.hasNotificationPermission
        && !autoTalkStartedRef.current
      ) {
        autoTalkStartedRef.current = true;
        await activateAssistant();
      }
    } catch (permissionError) {
      setError(normalizeError(permissionError));
    }
  }

  async function requestOverlay() {
    try {
      setSnapshot(await requestAssistantOverlayPermission(true));
    } catch (overlayError) {
      setError(normalizeError(overlayError));
    }
  }

  async function openBatterySettings() {
    try {
      setSnapshot(await requestAssistantBatterySettings());
    } catch (batteryError) {
      setError(normalizeError(batteryError));
    }
  }

  async function openNotificationSettings() {
    try {
      setSnapshot(await requestAssistantNotificationSettings());
    } catch (notificationError) {
      setError(normalizeError(notificationError));
    }
  }

  async function openDefaultAssistantSettings() {
    try {
      setSnapshot(await requestDefaultAssistantSettings());
    } catch (assistantSettingsError) {
      setError(normalizeError(assistantSettingsError));
    }
  }

  async function runReadinessAction(action: AssistantReadinessAction) {
    switch (action) {
      case "permissions":
        await requestPermissions();
        break;
      case "notifications":
        await openNotificationSettings();
        break;
      case "overlay":
        await requestOverlay();
        break;
      case "battery":
        await openBatterySettings();
        break;
      case "default_assistant":
        await openDefaultAssistantSettings();
        break;
      case "refresh":
      default:
        await refreshState();
        break;
    }
  }

  async function openSurface(action: string, route: string) {
    try {
      await executeAssistantAction(action);
      navigate(route);
    } catch (actionError) {
      setError(normalizeError(actionError));
    }
  }

  async function approvePendingConfirmation() {
    try {
      setBusy(true);
      setError("");
      await confirmAssistantPendingAction();
      setSnapshot(await getAssistantState());
    } catch (confirmationError) {
      setError(normalizeError(confirmationError));
    } finally {
      setBusy(false);
    }
  }

  async function dismissPendingConfirmation() {
    try {
      setBusy(true);
      setError("");
      await rejectAssistantPendingAction();
      setSnapshot(await getAssistantState());
    } catch (confirmationError) {
      setError(normalizeError(confirmationError));
    } finally {
      setBusy(false);
    }
  }

  async function stageControlledAction(action: string) {
    try {
      setBusy(true);
      setError("");
      await executeAssistantAction(action);
      setSnapshot(await getAssistantState());
    } catch (actionError) {
      setError(normalizeError(actionError));
    } finally {
      setBusy(false);
    }
  }

  if (!isAssistantNativeAvailable()) {
    return (
      <div className="px-4 pt-12 pb-4">
        <GlassPanel className="p-4">
          <div className="text-white text-sm">Native assistant runtime is only available in the Android build.</div>
          <div className="text-[11px] text-[#6b6b80] mt-2">
            Open this page inside the installed app to use the launch-ready assistant runtime.
          </div>
        </GlassPanel>
      </div>
    );
  }

  const primaryMode = snapshot.connected || ["connecting", "listening", "processing", "speaking", "acting", "interrupted"].includes(snapshot.state)
    ? "hangup"
    : "start";

  const readinessItems = [
    {
      label: "Backend",
      value: snapshot.configured ? getApiBaseUrl() || "configured" : "missing",
      ok: snapshot.configured,
    },
    {
      label: "Microphone",
      value: snapshot.capabilities.hasMicrophonePermission ? "granted" : "missing",
      ok: snapshot.capabilities.hasMicrophonePermission,
    },
    {
      label: "Notifications",
      value: snapshot.capabilities.hasNotificationPermission ? "granted" : "missing",
      ok: snapshot.capabilities.hasNotificationPermission,
    },
    {
      label: "Overlay",
      value: snapshot.overlayVisible ? "visible" : snapshot.capabilities.canShowOverlay ? "ready" : "blocked",
      ok: snapshot.capabilities.canShowOverlay,
    },
    {
      label: "Battery",
      value: snapshot.capabilities.ignoresBatteryOptimizations ? "optimized" : "needs attention",
      ok: snapshot.capabilities.ignoresBatteryOptimizations,
    },
    {
      label: "Network",
      value: snapshot.telemetry.networkAvailable === false ? "offline" : "online",
      ok: snapshot.telemetry.networkAvailable !== false,
    },
    {
      label: "Route",
      value: snapshot.telemetry.audioRoute || "default",
      ok: true,
    },
  ];

  return (
    <div className="h-full flex flex-col relative overflow-x-hidden overflow-y-auto px-4 pt-12 pb-24">
      <div
        className="absolute inset-0 opacity-20"
        style={{
          background: `radial-gradient(circle at 50% 28%, ${currentStateColor}20 0%, transparent 62%)`,
          transition: "background 0.8s ease",
        }}
      />

      <div className="relative flex items-center justify-between mb-6">
        <div>
          <p className="text-[10px] text-[#4a4a5e] uppercase tracking-[0.3em]">Android Assistant</p>
          <h2 className="text-white text-lg" style={{ fontWeight: 600 }}>Native J.A.R.V.I.S Runtime</h2>
        </div>
        <div className="px-2.5 py-1 rounded-full border border-[rgba(255,255,255,0.06)] bg-[rgba(255,255,255,0.03)] text-[10px] text-[#a0a0b8]">
          {snapshot.serviceActive ? launchReadiness?.summary || "Always available" : "Inactive"}
        </div>
      </div>

      <div className="relative flex items-center justify-center mt-2">
        <button
          onClick={primaryMode === "hangup" ? hangupVoice : activateAssistant}
          className="relative z-10 w-28 h-28 rounded-full flex items-center justify-center"
          style={{
            background: `radial-gradient(circle, ${currentStateColor}28 0%, ${currentStateColor}08 70%)`,
            boxShadow:
              snapshot.connected || snapshot.serviceActive ? `0 0 60px ${currentStateColor}30` : "none",
            border: `1px solid ${currentStateColor}44`,
          }}
        >
          {primaryMode === "hangup" ? (
            <Volume2 className="w-8 h-8 text-[#ff808f]" />
          ) : (
            <Mic className="w-8 h-8 text-[#00d4ff]" />
          )}
        </button>
      </div>

      <p className="mt-8 text-sm text-center" style={{ color: currentStateColor }}>
        {stateLabels[snapshot.state]}
      </p>
      <p className="text-[10px] text-[#3a3a4e] mt-1 text-center">
          Wake word "{snapshot.wakeWord || "jarvis"}"
        </p>

        {assistantRuntimeAlert && (
          <GlassPanel className="p-4 mt-4">
            <div
              className={`text-[11px] ${
                assistantRuntimeAlert.tone === "error"
                  ? "text-[#ffb3c1]"
                  : assistantRuntimeAlert.tone === "warning"
                    ? "text-[#ffcf70]"
                    : "text-[#8de7ff]"
              }`}
              style={{ fontWeight: 600 }}
            >
              {assistantRuntimeAlert.title}
            </div>
            <div className="text-[11px] text-[#a0a0b8] mt-1 leading-relaxed">
              {assistantRuntimeAlert.description}
            </div>
          </GlassPanel>
        )}

        {shouldAutoStartVoice && (!snapshot.capabilities.hasMicrophonePermission || !snapshot.capabilities.hasNotificationPermission) && (
          <GlassPanel className="p-4 mt-4">
            <div className="flex items-center gap-2 text-[#ffb800]">
              <Shield className="w-4 h-4" />
              <span className="text-xs">
                J.A.R.V.I.S needs microphone and notification access before talk-from-anywhere can go live on this phone.
              </span>
            </div>
          </GlassPanel>
        )}

        <GlassPanel className="p-4 mt-4">
          <div className="flex items-center justify-between gap-3">
          <div>
            <div className="text-[10px] uppercase tracking-[0.2em] text-[#4a4a5e] mb-1">Assistant session</div>
            <p className="text-white text-sm">{snapshot.sessionId || "No active voice session"}</p>
            <p className="text-[11px] text-[#8c8ca4] mt-1">
              {snapshot.connected ? "Native runtime owns mic, websocket, and playback." : "Service is ready to summon JARVIS from anywhere on your phone."}
            </p>
          </div>
          <div className="text-right text-[10px] text-[#8c8ca4]">
            <div>{snapshot.status || "idle"}</div>
            <div>{snapshot.updatedAt || "--"}</div>
          </div>
        </div>
      </GlassPanel>

      <div className="grid grid-cols-2 gap-3 mt-4">
        <GlassPanel className="p-4">
          <div className="text-[10px] text-[#6b6b80] mb-2" style={{ fontWeight: 500 }}>Runtime</div>
          <div className="space-y-2 text-[11px] text-[#a0a0b8]">
            <div className="flex justify-between">
              <span>Mode</span>
              <span className="text-[#e2e2ea]">{runtimeModeLabel}</span>
            </div>
            <div className="flex justify-between">
              <span>Connected</span>
              <span className="text-[#e2e2ea]">{snapshot.connected ? "yes" : "no"}</span>
            </div>
            <div className="flex justify-between">
              <span>Queue</span>
              <span className="text-[#e2e2ea]">{snapshot.telemetry.queueDepth}</span>
            </div>
          </div>
        </GlassPanel>
        <GlassPanel className="p-4">
          <div className="text-[10px] text-[#6b6b80] mb-2" style={{ fontWeight: 500 }}>Playback</div>
          <div className="space-y-2 text-[11px] text-[#a0a0b8]">
            <div className="flex justify-between">
              <span>Muted</span>
              <span className="text-[#e2e2ea]">{snapshot.telemetry.muted ? "yes" : "no"}</span>
            </div>
            <div className="flex justify-between">
              <span>Audio route</span>
              <span className="text-[#e2e2ea]">{snapshot.telemetry.audioRoute || "--"}</span>
            </div>
              <div className="flex justify-between">
                <span>Wake mode</span>
                <span className="text-[#e2e2ea]">{snapshot.capabilities.supportsDefaultAssistEntry ? "assistant-first" : "manual"}</span>
              </div>
              <div className="flex justify-between">
                <span>Overlay</span>
                <span className="text-[#e2e2ea]">{snapshot.overlayVisible ? "visible" : "hidden"}</span>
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
            <p className="text-[#8c8ca4] min-h-[20px]">{snapshot.partialTranscript || "Waiting for speech..."}</p>
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-[0.2em] text-[#4a4a5e] mb-1">Final transcript</div>
            <p className="text-[#d0d0dd] min-h-[20px]">{snapshot.finalTranscript || "No finalized utterance yet."}</p>
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-[0.2em] text-[#4a4a5e] mb-1">Jarvis reply</div>
            <p className="text-[#8de7ff] min-h-[20px]">{snapshot.responseText || "No spoken response yet."}</p>
          </div>
          {(error || snapshot.lastError || snapshot.telemetry.lastError) && (
            <div className="flex gap-2 pt-2 border-t border-[rgba(255,255,255,0.04)]">
              <BellRing className="w-3.5 h-3.5 text-[#ff3b5c] shrink-0 mt-0.5" />
              <p className="text-[11px] text-[#ffb3c1] leading-relaxed">
                {error || snapshot.lastError || snapshot.telemetry.lastError}
              </p>
            </div>
          )}
        </div>
      </GlassPanel>

      {snapshot.pendingConfirmation && (
        <GlassPanel className="p-4 mt-4">
          <div className="flex items-center gap-2 mb-3">
            <Shield className="w-3.5 h-3.5 text-[#ffb800]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>Confirmation Required</span>
          </div>
          <div className="text-[12px] text-[#fff1c4]" style={{ fontWeight: 600 }}>{snapshot.pendingConfirmation.title}</div>
          <div className="text-[11px] text-[#d7c798] mt-1 leading-relaxed">{snapshot.pendingConfirmation.description}</div>
          <div className="grid grid-cols-2 gap-2 mt-3">
            <button
              onClick={approvePendingConfirmation}
              disabled={busy}
              className="px-3 py-2 rounded-xl bg-[rgba(255,184,0,0.14)] text-[#ffcf70] text-[11px] border border-[rgba(255,184,0,0.24)] disabled:opacity-40"
            >
              Confirm
            </button>
            <button
              onClick={dismissPendingConfirmation}
              disabled={busy}
              className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)] disabled:opacity-40"
            >
              Dismiss
            </button>
          </div>
        </GlassPanel>
      )}

      <GlassPanel className="p-4 mt-4">
        <div className="flex items-center gap-2 mb-3">
          <Shield className="w-3.5 h-3.5 text-[#00e676]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Launch Readiness</span>
        </div>
        <div className="space-y-2.5">
          <div className="flex items-center justify-between pb-2 border-b border-[rgba(255,255,255,0.04)]">
            <span className="text-[11px] text-[#6b6b80]">Summary</span>
            <span className="text-[11px] text-[#e2e2ea]">{launchReadiness?.summary || "Assistant standby"}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[11px] text-[#6b6b80]">Entry surface</span>
            <span className="text-[11px] text-[#e2e2ea]">{launchReadiness?.entrySurfaceLabel || "Setup required"}</span>
          </div>
          {readinessItems.map((item) => (
            <div key={item.label} className="flex items-center justify-between">
              <span className="text-[11px] text-[#6b6b80]">{item.label}</span>
              <span className={`text-[11px] ${item.ok ? "text-[#e2e2ea]" : "text-[#ffb800]"}`}>{item.value}</span>
            </div>
          ))}
        </div>
        <div className="grid grid-cols-3 gap-2 mt-4">
          <button
            onClick={requestPermissions}
            className="px-3 py-2 rounded-xl bg-[rgba(0,212,255,0.1)] text-[#00d4ff] text-[11px] border border-[rgba(0,212,255,0.2)]"
          >
            Permissions
          </button>
          <button
            onClick={openNotificationSettings}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)]"
          >
            Notifications
          </button>
        </div>
        <div className="grid grid-cols-3 gap-2 mt-2">
          <button
            onClick={requestOverlay}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)]"
          >
            Overlay
          </button>
          <button
            onClick={openBatterySettings}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)]"
          >
            Battery
          </button>
          <button
            onClick={openDefaultAssistantSettings}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)]"
          >
            Default Apps
          </button>
        </div>
        <div className="grid grid-cols-2 gap-2 mt-2">
          <button
            onClick={() => void executeAssistantAction("show_overlay")}
            disabled={!snapshot.capabilities.canShowOverlay}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)] disabled:opacity-40"
          >
            Summon Overlay
          </button>
          <button
            onClick={() =>
              void dismissAssistant()
                .then(setSnapshot)
                .catch((dismissError) => setError(normalizeError(dismissError)))
            }
            disabled={!snapshot.overlayVisible}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)] disabled:opacity-40"
          >
            Dismiss Overlay
          </button>
        </div>
        {assistantReadinessSteps.length > 0 && (
          <div className="mt-4 pt-4 border-t border-[rgba(255,255,255,0.04)] space-y-2.5">
            {assistantReadinessSteps.map((blocker, index) => (
              <div key={blocker.key} className="rounded-2xl border border-[rgba(255,184,0,0.16)] bg-[rgba(255,184,0,0.06)] px-3 py-3">
                <div className="text-[11px] text-[#ffcf70]" style={{ fontWeight: 600 }}>{index + 1}. {blocker.title}</div>
                <div className="text-[11px] text-[#d8c89b] mt-1 leading-relaxed">{blocker.description}</div>
                <button
                  onClick={() => void runReadinessAction(blocker.action)}
                  className="mt-2 px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.06)] text-[#fff1c4] text-[11px] border border-[rgba(255,255,255,0.08)]"
                >
                  {blocker.cta}
                </button>
              </div>
            ))}
          </div>
        )}
      </GlassPanel>

      <GlassPanel className="p-4 mt-4">
        <div className="flex items-center gap-2 mb-3">
          <Zap className="w-3.5 h-3.5 text-[#ffb800]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Fast Surfaces</span>
        </div>
        <div className="grid grid-cols-3 gap-2">
          <button
            onClick={() => void openSurface("open_chat", "/chat")}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            <MessageSquare className="w-3.5 h-3.5 inline mr-1" /> Type
          </button>
          <button
            onClick={() => void openSurface("open_browser", "/browser")}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            <Globe className="w-3.5 h-3.5 inline mr-1" /> Browser
          </button>
          <button
            onClick={() => void openSurface("open_desktop", "/desktop")}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            <Monitor className="w-3.5 h-3.5 inline mr-1" /> Desktop
          </button>
        </div>
      </GlassPanel>

      <GlassPanel className="p-4 mt-4">
        <div className="flex items-center gap-2 mb-3">
          <Shield className="w-3.5 h-3.5 text-[#ffb800]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Trust Broker</span>
        </div>
        <p className="text-[11px] text-[#8c8ca4] leading-relaxed">
          High-trust actions must stop for explicit confirmation before Jarvis can continue.
        </p>
        <div className="grid grid-cols-2 gap-2 mt-3">
          <button
            onClick={() => void stageControlledAction("desktop_unlock")}
            className="px-3 py-2 rounded-xl bg-[rgba(255,184,0,0.1)] text-[#ffcf70] text-[11px] border border-[rgba(255,184,0,0.22)]"
          >
            Desktop Unlock
          </button>
          <button
            onClick={() => void stageControlledAction("send_message")}
            className="px-3 py-2 rounded-xl bg-[rgba(255,184,0,0.1)] text-[#ffcf70] text-[11px] border border-[rgba(255,184,0,0.22)]"
          >
            Send Message
          </button>
        </div>
      </GlassPanel>

      <div className="absolute bottom-24 left-4 right-4 grid grid-cols-4 gap-3">
        <button
          onClick={refreshState}
          disabled={busy}
          className="flex items-center justify-center gap-2 px-3 py-3 rounded-2xl bg-[rgba(255,255,255,0.04)] border border-[rgba(255,255,255,0.06)] text-[#6b6b80] disabled:opacity-40"
        >
          <RefreshCcw className="w-4 h-4" />
          <span className="text-[11px]">Refresh</span>
        </button>
        <button
          onClick={toggleMute}
          disabled={!snapshot.serviceActive}
          className="flex items-center justify-center gap-2 px-3 py-3 rounded-2xl bg-[rgba(255,255,255,0.04)] border border-[rgba(255,255,255,0.06)] text-[#a0a0b8] disabled:opacity-40"
        >
          {snapshot.telemetry.muted ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          <span className="text-[11px]">{snapshot.telemetry.muted ? "Unmute" : "Mute"}</span>
        </button>
        <button
          onClick={interruptVoice}
          disabled={!snapshot.connected}
          className="flex items-center justify-center gap-2 px-3 py-3 rounded-2xl bg-[rgba(255,184,0,0.1)] border border-[rgba(255,184,0,0.18)] text-[#ffb800] disabled:opacity-40"
        >
          <Hand className="w-4 h-4" />
          <span className="text-[11px]">Interrupt</span>
        </button>
        <button
          onClick={snapshot.connected ? shutdownAssistant : activateAssistant}
          disabled={busy}
          className={`flex items-center justify-center gap-2 px-3 py-3 rounded-2xl border text-[11px] disabled:opacity-40 ${
            snapshot.connected || snapshot.serviceActive
              ? "bg-[rgba(255,59,92,0.15)] border-[rgba(255,59,92,0.3)] text-[#ff808f]"
              : "bg-[rgba(0,212,255,0.1)] border-[rgba(0,212,255,0.2)] text-[#00d4ff]"
          }`}
        >
          {snapshot.connected || snapshot.serviceActive ? <Volume2 className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          <span>{snapshot.connected || snapshot.serviceActive ? "Stop" : "Talk"}</span>
        </button>
      </div>
    </div>
  );
}

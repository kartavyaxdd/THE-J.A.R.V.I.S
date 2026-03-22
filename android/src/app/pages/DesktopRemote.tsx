import { useEffect, useMemo, useRef, useState } from "react";
import { Capacitor } from "@capacitor/core";
import {
  BellRing,
  Eye,
  Keyboard,
  Lock,
  Monitor,
  Pointer,
  RefreshCcw,
  Shield,
  Terminal,
  Unlock,
  Video,
  Zap,
} from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import { StatusChip } from "../components/jarvis/StatusChip";
import {
  buildWebSocketUrl,
  clearRemoteControlToken,
  formatRelativeTime,
  getRemoteControlToken,
  jarvisApi,
  normalizeError,
  setRemoteControlToken,
  type DesktopSnapshotResponse,
  type DesktopTrustStatusResponse,
  type DesktopWatchSessionResponse,
} from "../lib/jarvis";
import { createDesktopLiveRuntime, type DesktopLiveMode, type DesktopLiveSnapshot } from "../lib/desktopLive";
import { recordMissionEvent } from "../lib/missionFeed";
import { pushCompanionNotification } from "../lib/notifications";

type ControlResult = {
  status?: string;
  action?: string;
  error?: string;
};

function getNormalizedSurfacePoint(event: React.MouseEvent<HTMLImageElement | HTMLVideoElement>) {
  const element = event.currentTarget;
  const bounds = element.getBoundingClientRect();
  const localX = event.clientX - bounds.left;
  const localY = event.clientY - bounds.top;

  let mediaWidth = 0;
  let mediaHeight = 0;
  if (element instanceof HTMLVideoElement) {
    mediaWidth = element.videoWidth;
    mediaHeight = element.videoHeight;
  } else {
    mediaWidth = element.naturalWidth;
    mediaHeight = element.naturalHeight;
  }

  if (mediaWidth <= 0 || mediaHeight <= 0 || bounds.width <= 0 || bounds.height <= 0) {
    return {
      x: Math.min(1, Math.max(0, localX / Math.max(bounds.width, 1))),
      y: Math.min(1, Math.max(0, localY / Math.max(bounds.height, 1))),
    };
  }

  const mediaAspect = mediaWidth / mediaHeight;
  const boxAspect = bounds.width / bounds.height;

  let renderedWidth = bounds.width;
  let renderedHeight = bounds.height;
  let offsetX = 0;
  let offsetY = 0;

  if (mediaAspect > boxAspect) {
    renderedHeight = bounds.height;
    renderedWidth = renderedHeight * mediaAspect;
    offsetX = (renderedWidth - bounds.width) / 2;
  } else {
    renderedWidth = bounds.width;
    renderedHeight = renderedWidth / mediaAspect;
    offsetY = (renderedHeight - bounds.height) / 2;
  }

  const x = Math.min(1, Math.max(0, (localX + offsetX) / Math.max(renderedWidth, 1)));
  const y = Math.min(1, Math.max(0, (localY + offsetY) / Math.max(renderedHeight, 1)));
  return { x, y };
}

function describeLiveFallback(reason: string) {
  switch ((reason || "").trim().toLowerCase()) {
    case "connect_timeout":
      return "Live video is taking too long to start. Using semantic snapshots for now.";
    case "peer_disconnected":
    case "ice_disconnected":
      return "Desktop live video briefly disconnected. Falling back to semantic snapshots.";
    case "peer_failed":
    case "ice_failed":
      return "Desktop live negotiation failed. Falling back to semantic snapshots.";
    case "client_stop":
      return "Desktop live session stopped.";
    default:
      return reason || "Live video is unavailable. Falling back to semantic snapshots.";
  }
}

function shouldShowTopLevelDesktopError(reason: string) {
  const normalized = (reason || "").trim().toLowerCase();
  return (
    normalized.includes("could not reach jarvis backend") ||
    normalized.includes("not configured") ||
    normalized.includes("unavailable")
  );
}

const INITIAL_LIVE_STATE: DesktopLiveSnapshot = {
  mode: "idle",
  liveSessionId: "",
  connectionState: "new",
  reconnectAttempts: 0,
  lastError: "",
  stream: null,
  status: null,
  debug: {
    trackAttached: false,
    playbackConfirmed: false,
    lastVideoEvent: "",
    videoReadyState: 0,
    videoWidth: 0,
    videoHeight: 0,
    bytesReceived: 0,
    framesDecoded: 0,
    keyFramesDecoded: 0,
    packetsLost: 0,
    decoderImplementation: "",
    candidatePair: "",
  },
};

export function DesktopRemote() {
  const [trust, setTrust] = useState<DesktopTrustStatusResponse | null>(null);
  const [watchSession, setWatchSession] = useState<DesktopWatchSessionResponse | null>(null);
  const [snapshot, setSnapshot] = useState<DesktopSnapshotResponse | null>(null);
  const [liveState, setLiveState] = useState<DesktopLiveSnapshot>(INITIAL_LIVE_STATE);
  const [command, setCommand] = useState("What's on my desktop right now?");
  const [commandResult, setCommandResult] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [signalStatus, setSignalStatus] = useState("offline");
  const [controlStatus, setControlStatus] = useState("offline");
  const [signalReason, setSignalReason] = useState("");
  const [lastControl, setLastControl] = useState<ControlResult | null>(null);
  const [textToType, setTextToType] = useState("");

  const signalSocketRef = useRef<WebSocket | null>(null);
  const controlSocketRef = useRef<WebSocket | null>(null);
  const snapshotTimerRef = useRef<number | null>(null);
  const liveRuntimeRef = useRef<ReturnType<typeof createDesktopLiveRuntime> | null>(null);
  const watchSessionRef = useRef<DesktopWatchSessionResponse | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const liveSnapshotRef = useRef<DesktopLiveSnapshot>(INITIAL_LIVE_STATE);

  const imageSource = snapshot?.image_base64 ? `data:image/jpeg;base64,${snapshot.image_base64}` : "";
  const desktopMode: DesktopLiveMode | "locked" = !trust?.trusted ? "locked" : liveState.mode;
  const liveDebug = liveState.debug ?? INITIAL_LIVE_STATE.debug;

  function handleLiveStateChange(nextState: DesktopLiveSnapshot) {
    const previousState = liveSnapshotRef.current;
    liveSnapshotRef.current = nextState;
    setLiveState(nextState);

    if (nextState.mode === "live") {
      if (previousState.mode !== "live") {
        setError("");
        closeSignalSocket(false);
        setSignalStatus("connected");
        setSignalReason("Live desktop video is active.");
        recordMissionEvent({
          category: "desktop",
          status: "success",
          title: "Live desktop connected",
          description: "Desktop video is now streaming to the phone.",
          source: "desktop-live",
        });
      }
      return;
    }

    if (nextState.mode === "connecting") {
      if (previousState.mode !== "connecting") {
        setError("");
        closeSignalSocket(false);
        setSignalStatus("connecting");
        setSignalReason("Negotiating live desktop video...");
      }
      return;
    }

    if (nextState.mode === "fallback_snapshot") {
      const fallbackChanged =
        previousState.mode !== "fallback_snapshot" || previousState.lastError !== nextState.lastError;
      if (fallbackChanged) {
        setError(shouldShowTopLevelDesktopError(nextState.lastError) ? nextState.lastError : "");
        setSignalStatus("offline");
        setSignalReason(describeLiveFallback(nextState.lastError));
        if (watchSessionRef.current) {
          connectFallbackWatchSocket(watchSessionRef.current);
        } else {
          void refreshSnapshot();
        }
        recordMissionEvent({
          category: "desktop",
          status: "warning",
          title: "Desktop live fallback active",
          description: nextState.lastError || "Using semantic snapshots instead of live video.",
          source: "desktop-live",
        });
      }
      return;
    }

    if (nextState.mode === "error" && (previousState.mode !== "error" || previousState.lastError !== nextState.lastError)) {
      setError(nextState.lastError || "Desktop live stream failed.");
    }
  }

  if (!liveRuntimeRef.current) {
    liveRuntimeRef.current = createDesktopLiveRuntime({ onState: handleLiveStateChange });
  }

  useEffect(() => {
    if (!videoRef.current) {
      return;
    }
    const node = videoRef.current;
    node.autoplay = true;
    node.muted = true;
    node.playsInline = true;
    node.srcObject = liveState.stream || null;
    const reportVideoEvent = (type: string, extra?: { error?: string }) => {
      liveRuntimeRef.current?.reportVideoEvent({
        type,
        readyState: node.readyState,
        videoWidth: node.videoWidth,
        videoHeight: node.videoHeight,
        error: extra?.error,
      });
    };
    reportVideoEvent("stream_bound");

    const handleLoadedMetadata = () => reportVideoEvent("loadedmetadata");
    const handleLoadedData = () => reportVideoEvent("loadeddata");
    const handleCanPlay = () => reportVideoEvent("canplay");
    const handlePlaying = () => reportVideoEvent("playing");
    const handleWaiting = () => reportVideoEvent("waiting");
    const handleStalled = () => reportVideoEvent("stalled");
    const handleError = () => {
      const mediaError = node.error;
      const message = mediaError ? `video_error_${mediaError.code}` : "video_error";
      reportVideoEvent("error", { error: message });
    };

    node.addEventListener("loadedmetadata", handleLoadedMetadata);
    node.addEventListener("loadeddata", handleLoadedData);
    node.addEventListener("canplay", handleCanPlay);
    node.addEventListener("playing", handlePlaying);
    node.addEventListener("waiting", handleWaiting);
    node.addEventListener("stalled", handleStalled);
    node.addEventListener("error", handleError);
    if (liveState.stream) {
      const playPromise = node.play();
      if (playPromise && typeof playPromise.catch === "function") {
        playPromise.then(() => {
          reportVideoEvent("play_promise_resolved");
        });
        playPromise.catch((playError) => {
          reportVideoEvent("play_rejected", { error: normalizeError(playError) });
        });
      }
    } else {
      reportVideoEvent("stream_cleared");
    }
    return () => {
      node.removeEventListener("loadedmetadata", handleLoadedMetadata);
      node.removeEventListener("loadeddata", handleLoadedData);
      node.removeEventListener("canplay", handleCanPlay);
      node.removeEventListener("playing", handlePlaying);
      node.removeEventListener("waiting", handleWaiting);
      node.removeEventListener("stalled", handleStalled);
      node.removeEventListener("error", handleError);
    };
  }, [desktopMode, liveState.stream]);

  function closeSignalSocket(resetStatus = true) {
    if (snapshotTimerRef.current) {
      window.clearInterval(snapshotTimerRef.current);
      snapshotTimerRef.current = null;
    }
    signalSocketRef.current?.close();
    signalSocketRef.current = null;
    if (resetStatus) {
      setSignalStatus("offline");
    }
  }

  function closeControlSocket() {
    controlSocketRef.current?.close();
    controlSocketRef.current = null;
    setControlStatus("offline");
  }

  async function shutdownLiveRuntime(notifyServer = true) {
    if (!liveRuntimeRef.current) {
      setLiveState(INITIAL_LIVE_STATE);
      return;
    }
    try {
      await liveRuntimeRef.current.stop("client_stop", notifyServer);
    } catch {
      // best effort
    }
    setLiveState(INITIAL_LIVE_STATE);
  }

  async function teardownDesktopChannels(notifyServer = true) {
    closeSignalSocket();
    closeControlSocket();
    await shutdownLiveRuntime(notifyServer);
  }

  async function refreshSnapshot(detailLevel = "brief") {
    try {
      setError("");
      const trustStatus = await jarvisApi.desktopTrustStatus();
      setTrust(trustStatus);
      if (!trustStatus.trusted) {
        clearRemoteControlToken();
        setSnapshot(null);
        await teardownDesktopChannels(false);
        return;
      }
      const nextSnapshot =
        detailLevel === "brief"
          ? await jarvisApi.desktopSnapshot()
          : await fetchDetailedSnapshot();
      setSnapshot(nextSnapshot);
    } catch (loadError) {
      setError(normalizeError(loadError));
    }
  }

  async function fetchDetailedSnapshot() {
    return jarvisApi.desktopSnapshot();
  }

  async function createWatchSession() {
    setError("");
    const nextSession = await jarvisApi.desktopWatchSession("webrtc");
    setWatchSession(nextSession);
    watchSessionRef.current = nextSession;
    setSignalReason(nextSession.reason || "");
    return nextSession;
  }

  function requestSnapshot(detailLevel = "brief") {
    if (signalSocketRef.current?.readyState === WebSocket.OPEN) {
      signalSocketRef.current.send(
        JSON.stringify({
          type: "snapshot_request",
          detail_level: detailLevel,
          include_image: true,
        }),
      );
      return;
    }
    void refreshSnapshot(detailLevel);
  }

  function connectFallbackWatchSocket(session: DesktopWatchSessionResponse) {
    if (!trust?.trusted) {
      return;
    }

    if (signalSocketRef.current?.readyState === WebSocket.OPEN) {
      return;
    }

    closeSignalSocket();
    const remoteToken = getRemoteControlToken();
    const signalUrl = buildWebSocketUrl(session.signaling_url, { remote_control_token: remoteToken });
    const signalSocket = new WebSocket(signalUrl);
    signalSocket.onopen = () => {
      setSignalStatus("connected");
      requestSnapshot("brief");
      snapshotTimerRef.current = window.setInterval(() => requestSnapshot("brief"), 10000);
    };
    signalSocket.onmessage = (event) => {
      try {
        const payload = JSON.parse(String(event.data)) as Record<string, unknown>;
        const messageType = String(payload.type || "").toLowerCase();
        if (messageType === "signal_ready") {
          setSignalReason(String(payload.reason || ""));
        }
        if (messageType === "snapshot") {
          setSnapshot(payload as DesktopSnapshotResponse);
          recordMissionEvent({
            category: "desktop",
            status: "active",
            title: "Desktop snapshot refreshed",
            description: String((payload as DesktopSnapshotResponse).summary || "Semantic watch updated."),
            source: "desktop-watch",
          });
        }
      } catch (socketError) {
        setError(normalizeError(socketError));
      }
    };
    signalSocket.onerror = () => {
      setSignalStatus("error");
      setError("Desktop fallback watch signaling failed.");
    };
    signalSocket.onclose = () => {
      setSignalStatus("offline");
    };
    signalSocketRef.current = signalSocket;
  }

  function connectControlSocket(session: DesktopWatchSessionResponse) {
    if (Capacitor.isNativePlatform()) {
      closeControlSocket();
      setControlStatus("connected");
      return;
    }

    closeControlSocket();

    const remoteToken = getRemoteControlToken();
    const controlUrl = buildWebSocketUrl(session.control_url, { remote_control_token: remoteToken });
    const controlSocket = new WebSocket(controlUrl);

    controlSocket.onopen = () => {
      setControlStatus("connected");
    };
    controlSocket.onmessage = (event) => {
      try {
        const payload = JSON.parse(String(event.data)) as Record<string, unknown>;
        const messageType = String(payload.type || "").toLowerCase();
        if (messageType === "control_result") {
          const nextResult = payload as unknown as ControlResult;
          setLastControl(nextResult);
          if (nextResult.status === "ok") {
            requestSnapshot("brief");
          } else if (nextResult.error) {
            setError(nextResult.error);
          }
        } else if (messageType === "locked") {
          clearRemoteControlToken();
          void teardownDesktopChannels(false);
          setTrust((current) => (current ? { ...current, trusted: false, active: false, seconds_remaining: 0 } : current));
        } else if (messageType === "error") {
          setError(String(payload.message || "Desktop control failed."));
        }
      } catch (socketError) {
        setError(normalizeError(socketError));
      }
    };
    controlSocket.onerror = () => {
      setControlStatus("error");
      setError("Desktop control socket failed.");
    };
    controlSocket.onclose = () => {
      setControlStatus("offline");
    };
    controlSocketRef.current = controlSocket;
  }

  async function startLiveMode() {
    setSignalStatus("offline");
    closeSignalSocket();
    await liveRuntimeRef.current?.connect();
  }

  async function ensureDesktopReady() {
    try {
      setError("");
      const trustStatus = await jarvisApi.desktopTrustStatus();
      setTrust(trustStatus);
      if (!trustStatus.trusted) {
        clearRemoteControlToken();
        setSnapshot(null);
        setSignalReason("Unlock trusted desktop control to start live view.");
        await teardownDesktopChannels(false);
        return;
      }

      const session = await createWatchSession();
      connectControlSocket(session);
      await refreshSnapshot("brief");
      await startLiveMode();
    } catch (loadError) {
      setError(normalizeError(loadError));
    }
  }

  useEffect(() => {
    void ensureDesktopReady();
    return () => {
      void teardownDesktopChannels(true);
    };
  }, []);

  async function unlockDesktop() {
    try {
      setBusy(true);
      setError("");
      const unlocked = await jarvisApi.desktopUnlock();
      setRemoteControlToken(unlocked.remote_control_token);
      recordMissionEvent({
        category: "desktop",
        status: "success",
        title: "Trusted desktop session unlocked",
        description: `${unlocked.device_name} trusted for ${unlocked.seconds_remaining}s.`,
        source: "desktop-trust",
      });
      await pushCompanionNotification({
        title: "Desktop control unlocked",
        body: `${unlocked.device_name} is ready for trusted control.`,
        tag: "desktop-unlocked",
      });
      await ensureDesktopReady();
    } catch (unlockError) {
      setError(normalizeError(unlockError));
    } finally {
      setBusy(false);
    }
  }

  async function lockDesktop() {
    try {
      setBusy(true);
      await jarvisApi.desktopLock();
      clearRemoteControlToken();
      await teardownDesktopChannels(false);
      setTrust((current) => (current ? { ...current, trusted: false, active: false, seconds_remaining: 0 } : current));
      setSnapshot(null);
      recordMissionEvent({
        category: "desktop",
        status: "warning",
        title: "Trusted desktop session locked",
        description: "Remote desktop control was ended from the phone.",
        source: "desktop-trust",
      });
    } catch (lockError) {
      setError(normalizeError(lockError));
    } finally {
      setBusy(false);
    }
  }

  async function runCommand(nextCommand = command) {
    try {
      setBusy(true);
      setError("");
      const response = await jarvisApi.desktopCommand(nextCommand, watchSession?.session_id);
      setCommandResult(response.response);
      if (response.after_snapshot) {
        setSnapshot(response.after_snapshot);
      }
      recordMissionEvent({
        category: "desktop",
        status: "success",
        title: "Desktop agent command completed",
        description: response.response,
        source: "desktop-agent",
      });
      await pushCompanionNotification({
        title: "Desktop task completed",
        body: response.response,
        tag: "desktop-agent",
      });
    } catch (commandError) {
      const message = normalizeError(commandError);
      setError(message);
      recordMissionEvent({
        category: "desktop",
        status: "error",
        title: "Desktop agent command failed",
        description: message,
        source: "desktop-agent",
      });
    } finally {
      setBusy(false);
    }
  }

  async function sendControl(payload: Record<string, unknown>) {
    if (!trust?.trusted) {
      setError("Unlock a trusted desktop session before sending controls.");
      return;
    }
    const useSocket = !Capacitor.isNativePlatform() && controlSocketRef.current?.readyState === WebSocket.OPEN;
    if (useSocket) {
      controlSocketRef.current?.send(JSON.stringify({ type: "control", payload }));
      setControlStatus("connected");
      setLastControl({ status: "pending", action: String(payload.action || "") });
      recordMissionEvent({
        category: "desktop",
        status: "active",
        title: "Desktop control sent",
        description: String(payload.action || "control"),
        source: "desktop-control",
      });
      return;
    }
    try {
      setError("");
      setLastControl({ status: "pending", action: String(payload.action || "") });
      const result = await jarvisApi.desktopControlAction(payload as any);
      setControlStatus("connected");
      setLastControl(result);
      if (result.status === "ok") {
        if (desktopMode !== "live") {
          requestSnapshot("brief");
        }
      } else if (result.error) {
        setError(result.error);
      }
      recordMissionEvent({
        category: "desktop",
        status: result.status === "ok" ? "success" : "error",
        title: "Desktop control sent",
        description: String(payload.action || "control"),
        source: "desktop-control",
      });
    } catch (controlError) {
      setControlStatus("error");
      setError(normalizeError(controlError));
    }
  }

  function handleSurfaceClick(event: React.MouseEvent<HTMLImageElement | HTMLVideoElement>) {
    const { x, y } = getNormalizedSurfacePoint(event);
    void sendControl({ action: "click", x, y });
  }

  const sessionStats = useMemo(
    () => [
      { label: "Device", value: trust?.device_name || "Unknown" },
      { label: "Trust", value: trust?.trusted ? `${trust.seconds_remaining}s remaining` : "Locked" },
      { label: "Live", value: desktopMode },
      { label: "Control", value: controlStatus },
      { label: "Snapshot", value: snapshot?.captured_at ? formatRelativeTime(snapshot.captured_at) : "Unavailable" },
      {
        label: "Decode",
        value: liveDebug.framesDecoded > 0 ? `${liveDebug.framesDecoded} frames` : liveDebug.trackAttached ? "Track attached" : "No track",
      },
    ],
    [
      controlStatus,
      desktopMode,
      liveDebug.framesDecoded,
      liveDebug.trackAttached,
      snapshot?.captured_at,
      trust?.device_name,
      trust?.seconds_remaining,
      trust?.trusted,
    ],
  );

  const statusLabel =
    desktopMode === "live"
      ? "Live"
      : desktopMode === "connecting"
        ? "Connecting"
        : desktopMode === "fallback_snapshot"
          ? "Fallback"
          : desktopMode === "locked"
            ? "Locked"
            : "Error";
  const statusTone =
    desktopMode === "live"
      ? "success"
      : desktopMode === "connecting"
        ? "active"
        : desktopMode === "fallback_snapshot"
          ? "warning"
          : desktopMode === "locked"
            ? "warning"
            : "error";

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-white">Desktop Remote</h2>
          <p className="text-[11px] text-[#6b6b80] mt-1">Live desktop video, trusted control, semantic fallback, and desktop agent commands.</p>
        </div>
        <StatusChip label={statusLabel} status={statusTone as any} pulse={desktopMode === "live" || desktopMode === "connecting"} />
      </div>

      {error && (
        <GlassPanel className="p-4">
          <div className="flex items-center gap-2 text-[#ffb800]">
            <BellRing className="w-4 h-4" />
            <span className="text-xs">{error}</span>
          </div>
        </GlassPanel>
      )}

      <div className="grid grid-cols-2 gap-3">
        <GlassPanel className="p-4">
          <div className="flex items-center gap-2 mb-2">
            <Shield className="w-3.5 h-3.5 text-[#00e676]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>Trust Session</span>
          </div>
          <div className="text-[12px] text-[#d7d7e0]">{trust?.trusted ? "Active on this phone" : "No trusted control session"}</div>
          <div className="text-[11px] text-[#6b6b80] mt-1">{trust?.trusted ? `${trust.seconds_remaining}s until timeout` : "Unlock to access live view and controls."}</div>
        </GlassPanel>
        <GlassPanel className="p-4">
          <div className="flex items-center gap-2 mb-2">
            <Video className="w-3.5 h-3.5 text-[#00d4ff]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>Remote Mode</span>
          </div>
          <div className="text-[12px] text-[#d7d7e0] capitalize">{desktopMode.replace(/_/g, " ")}</div>
          <div className="text-[11px] text-[#6b6b80] mt-1">{signalReason || "Desktop live video will fall back to semantic snapshots if negotiation fails."}</div>
          <div className="text-[10px] text-[#6b6b80] mt-2">
            {liveDebug.lastVideoEvent
              ? `Video: ${liveDebug.lastVideoEvent} / readyState ${liveDebug.videoReadyState}`
              : "Video element waiting for media."}
          </div>
        </GlassPanel>
      </div>

      <GlassPanel glow="blue" className="p-0 overflow-hidden">
        <div className="flex items-center justify-between px-3 py-2.5 border-b border-[rgba(255,255,255,0.06)]">
          <div className="flex items-center gap-2">
            <Monitor className="w-3.5 h-3.5 text-[#0088ff]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>
              {desktopMode === "live" ? "Live Desktop Video" : "Desktop Watch Fallback"}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <div
              className={`flex items-center gap-1 px-2 py-0.5 rounded text-[10px] border ${
                desktopMode === "live"
                  ? "bg-[rgba(0,230,118,0.1)] text-[#00e676] border-[rgba(0,230,118,0.15)]"
                  : desktopMode === "connecting"
                    ? "bg-[rgba(0,212,255,0.1)] text-[#00d4ff] border-[rgba(0,212,255,0.15)]"
                    : "bg-[rgba(255,184,0,0.1)] text-[#ffb800] border-[rgba(255,184,0,0.15)]"
              }`}
            >
              <Zap className="w-2.5 h-2.5" /> {desktopMode}
            </div>
            <button
              onClick={() => requestSnapshot("brief")}
              className="p-1.5 rounded-md bg-[#12121a]/90 border border-[rgba(255,255,255,0.06)] text-[#6b6b80]"
            >
              <RefreshCcw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
        <div className="relative aspect-[16/10] bg-[#0d0d14] flex items-center justify-center p-3">
          {desktopMode === "live" && liveState.stream ? (
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full h-full object-cover rounded-lg border border-[rgba(255,255,255,0.06)]"
              onClick={handleSurfaceClick}
            />
          ) : imageSource ? (
            <img
              src={imageSource}
              alt="Desktop snapshot"
              className="w-full h-full object-cover rounded-lg border border-[rgba(255,255,255,0.06)]"
              onClick={handleSurfaceClick}
            />
          ) : (
            <div className="w-full h-full bg-[#1a1a2e] rounded-lg border border-[rgba(255,255,255,0.06)] overflow-hidden flex items-center justify-center text-[12px] text-[#6b6b80]">
              {trust?.trusted ? "Connecting desktop view..." : "Unlock desktop trust to load live view."}
            </div>
          )}
          <div className="absolute bottom-4 right-4 flex gap-1.5">
            <button
              onClick={() => void sendControl({ action: "double_click", x: 0.5, y: 0.5 })}
              className="p-1.5 rounded-md bg-[#12121a]/90 border border-[rgba(255,255,255,0.06)] text-[#6b6b80]"
            >
              <Pointer className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={() => runCommand("Open VS Code and focus the terminal.")}
              className="p-1.5 rounded-md bg-[#12121a]/90 border border-[rgba(255,255,255,0.06)] text-[#6b6b80]"
            >
              <Terminal className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <Eye className="w-3.5 h-3.5 text-[#00d4ff]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Semantic Summary</span>
        </div>
        <div className="space-y-2 text-[12px] text-[#a0a0b8] leading-relaxed">
          <p>{snapshot?.summary || "No semantic summary available yet."}</p>
          {snapshot?.active_window?.title && (
            <p className="text-[#d7d7e0]">
              Active window: {snapshot.active_window.process || "app"} / {snapshot.active_window.title}
            </p>
          )}
          {commandResult && <p className="text-[#8de7ff]">{commandResult}</p>}
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <Shield className="w-3.5 h-3.5 text-[#00e676]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Remote Session</span>
        </div>
        <div className="space-y-2.5">
          {sessionStats.map((item) => (
            <div key={item.label} className="flex items-center justify-between">
              <span className="text-[11px] text-[#6b6b80]">{item.label}</span>
              <span className="text-[11px] text-[#a0a0b8]">{item.value}</span>
            </div>
          ))}
        </div>
        <div className="mt-3 pt-3 border-t border-[rgba(255,255,255,0.04)] space-y-1 text-[10px] text-[#6b6b80]">
          <div>
            Video stats: {liveDebug.bytesReceived} bytes / {liveDebug.framesDecoded} decoded / {liveDebug.keyFramesDecoded} keyframes
          </div>
          <div>
            Size: {liveDebug.videoWidth || 0}x{liveDebug.videoHeight || 0}
            {liveDebug.decoderImplementation ? ` / ${liveDebug.decoderImplementation}` : ""}
          </div>
          <div>
            Path: {liveDebug.candidatePair || "No selected candidate pair yet"}
          </div>
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <Terminal className="w-3.5 h-3.5 text-[#8b5cf6]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Agentic Desktop Command</span>
        </div>
        <div className="flex items-center gap-2 mb-3">
          <input
            value={command}
            onChange={(event) => setCommand(event.target.value)}
            className="flex-1 bg-[#0a0a0f] border border-[rgba(255,255,255,0.06)] rounded-xl px-3 py-2 text-[11px] text-[#e2e2ea] outline-none"
          />
          <button
            onClick={() => runCommand()}
            disabled={!trust?.trusted || busy}
            className="px-3 py-2 rounded-xl bg-[rgba(0,212,255,0.1)] text-[#00d4ff] text-[11px] border border-[rgba(0,212,255,0.2)] disabled:opacity-40"
          >
            Run
          </button>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <button
            onClick={() => runCommand("Summarize the error on my laptop screen.")}
            disabled={!trust?.trusted || busy}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)] disabled:opacity-40"
          >
            Summarize screen
          </button>
          <button
            onClick={() => runCommand("Close the popup on my desktop.")}
            disabled={!trust?.trusted || busy}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)] disabled:opacity-40"
          >
            Close popup
          </button>
          <button
            onClick={unlockDesktop}
            disabled={Boolean(trust?.trusted) || busy}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)] disabled:opacity-40"
          >
            <Unlock className="w-3.5 h-3.5 inline mr-1" /> Unlock
          </button>
          <button
            onClick={lockDesktop}
            disabled={!trust?.trusted || busy}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)] disabled:opacity-40"
          >
            <Lock className="w-3.5 h-3.5 inline mr-1" /> End Session
          </button>
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-3">
          <Keyboard className="w-3.5 h-3.5 text-[#ffb800]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Direct Controls</span>
        </div>
        <div className="flex items-center gap-2 mb-3">
          <input
            value={textToType}
            onChange={(event) => setTextToType(event.target.value)}
            placeholder="Type on desktop"
            className="flex-1 bg-[#0a0a0f] border border-[rgba(255,255,255,0.06)] rounded-xl px-3 py-2 text-[11px] text-[#e2e2ea] outline-none"
          />
          <button
            onClick={() => {
              void sendControl({ action: "type_text", text: textToType });
              setTextToType("");
            }}
            disabled={!trust?.trusted || !textToType.trim()}
            className="px-3 py-2 rounded-xl bg-[rgba(255,184,0,0.1)] text-[#ffb800] text-[11px] border border-[rgba(255,184,0,0.2)] disabled:opacity-40"
          >
            Type
          </button>
        </div>
        <div className="grid grid-cols-3 gap-2">
          <button
            onClick={() => void sendControl({ action: "send_key", key: "{ENTER}" })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Enter
          </button>
          <button
            onClick={() => void sendControl({ action: "send_key", key: "{ESC}" })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Esc
          </button>
          <button
            onClick={() => void sendControl({ action: "hotkey", keys: ["ctrl", "l"] })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Ctrl+L
          </button>
          <button
            onClick={() => void sendControl({ action: "scroll", delta: 240 })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Scroll Up
          </button>
          <button
            onClick={() => void sendControl({ action: "scroll", delta: -240 })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Scroll Down
          </button>
          <button
            onClick={() => void sendControl({ action: "right_click", x: 0.5, y: 0.5 })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Right Click
          </button>
        </div>
        {lastControl && (
          <div className="mt-3 pt-3 border-t border-[rgba(255,255,255,0.04)] text-[11px] text-[#6b6b80]">
            Last control: {lastControl.action || "unknown"} / {lastControl.status || "pending"}
            {lastControl.error ? ` / ${lastControl.error}` : ""}
          </div>
        )}
      </GlassPanel>
    </div>
  );
}

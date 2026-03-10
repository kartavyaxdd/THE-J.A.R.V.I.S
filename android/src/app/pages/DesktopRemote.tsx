import { useEffect, useMemo, useRef, useState } from "react";
import {
  Monitor,
  Unlock,
  Eye,
  Terminal,
  MousePointer2,
  Shield,
  RefreshCcw,
  Lock,
  BellRing,
  Keyboard,
  ScanSearch,
  Pointer,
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
import { recordMissionEvent } from "../lib/missionFeed";
import { pushCompanionNotification } from "../lib/notifications";

type ControlResult = {
  status?: string;
  action?: string;
  error?: string;
};

export function DesktopRemote() {
  const [trust, setTrust] = useState<DesktopTrustStatusResponse | null>(null);
  const [watchSession, setWatchSession] = useState<DesktopWatchSessionResponse | null>(null);
  const [snapshot, setSnapshot] = useState<DesktopSnapshotResponse | null>(null);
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

  const imageSource = snapshot?.image_base64 ? `data:image/jpeg;base64,${snapshot.image_base64}` : "";

  function closeSockets() {
    if (snapshotTimerRef.current) {
      window.clearInterval(snapshotTimerRef.current);
      snapshotTimerRef.current = null;
    }
    signalSocketRef.current?.close();
    controlSocketRef.current?.close();
    signalSocketRef.current = null;
    controlSocketRef.current = null;
    setSignalStatus("offline");
    setControlStatus("offline");
  }

  async function refreshSnapshot() {
    try {
      setError("");
      const trustStatus = await jarvisApi.desktopTrustStatus();
      setTrust(trustStatus);
      if (!trustStatus.trusted) {
        setSnapshot(null);
        closeSockets();
        return;
      }

      const nextSnapshot = await jarvisApi.desktopSnapshot();
      setSnapshot(nextSnapshot);
    } catch (loadError) {
      setError(normalizeError(loadError));
    }
  }

  async function createWatchSession() {
    const nextSession = await jarvisApi.desktopWatchSession("webrtc");
    setWatchSession(nextSession);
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
    } else {
      void refreshSnapshot();
    }
  }

  function connectSockets(session: DesktopWatchSessionResponse) {
    closeSockets();

    const remoteToken = getRemoteControlToken();
    const signalUrl = buildWebSocketUrl(session.signaling_url, { remote_control_token: remoteToken });
    const controlUrl = buildWebSocketUrl(session.control_url, { remote_control_token: remoteToken });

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
      setError("Desktop watch signaling failed.");
    };
    signalSocket.onclose = () => {
      setSignalStatus("offline");
    };
    signalSocketRef.current = signalSocket;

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

  async function ensureLiveDesktop() {
    try {
      const trustStatus = await jarvisApi.desktopTrustStatus();
      setTrust(trustStatus);
      if (!trustStatus.trusted) {
        setSnapshot(null);
        closeSockets();
        return;
      }
      const session = await createWatchSession();
      connectSockets(session);
      await refreshSnapshot();
    } catch (loadError) {
      setError(normalizeError(loadError));
    }
  }

  useEffect(() => {
    void ensureLiveDesktop();
    return () => {
      closeSockets();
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
      await ensureLiveDesktop();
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
      closeSockets();
      await refreshSnapshot();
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

  function sendControl(payload: Record<string, unknown>) {
    if (!trust?.trusted) {
      setError("Unlock a trusted desktop session before sending controls.");
      return;
    }
    if (controlSocketRef.current?.readyState !== WebSocket.OPEN) {
      setError("Desktop control channel is offline.");
      return;
    }

    controlSocketRef.current.send(JSON.stringify({ type: "control", payload }));
    setLastControl({ status: "pending", action: String(payload.action || "") });
    recordMissionEvent({
      category: "desktop",
      status: "active",
      title: "Desktop control sent",
      description: String(payload.action || "control"),
      source: "desktop-control",
    });
  }

  function handlePreviewClick(event: React.MouseEvent<HTMLImageElement>) {
    if (!imageSource) {
      return;
    }
    const bounds = event.currentTarget.getBoundingClientRect();
    const x = Math.min(1, Math.max(0, (event.clientX - bounds.left) / bounds.width));
    const y = Math.min(1, Math.max(0, (event.clientY - bounds.top) / bounds.height));
    sendControl({ action: "click", x, y });
  }

  const sessionStats = useMemo(
    () => [
      { label: "Device", value: trust?.device_name || "Unknown" },
      { label: "Trust", value: trust?.trusted ? `${trust.seconds_remaining}s remaining` : "Locked" },
      { label: "Signal", value: signalStatus },
      { label: "Control", value: controlStatus },
      { label: "Snapshot", value: snapshot?.captured_at ? formatRelativeTime(snapshot.captured_at) : "Unavailable" },
    ],
    [controlStatus, signalStatus, snapshot?.captured_at, trust?.device_name, trust?.seconds_remaining, trust?.trusted],
  );

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-white">Desktop Remote</h2>
          <p className="text-[11px] text-[#6b6b80] mt-1">Trusted control, semantic watch, and direct remote actions.</p>
        </div>
        <StatusChip
          label={trust?.trusted ? "Trusted" : "Locked"}
          status={trust?.trusted ? "success" : "warning"}
          pulse={Boolean(trust?.trusted)}
        />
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
          <div className="text-[11px] text-[#6b6b80] mt-1">{trust?.trusted ? `${trust.seconds_remaining}s until timeout` : "Unlock to access watch and controls."}</div>
        </GlassPanel>
        <GlassPanel className="p-4">
          <div className="flex items-center gap-2 mb-2">
            <ScanSearch className="w-3.5 h-3.5 text-[#00d4ff]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>Watch Mode</span>
          </div>
          <div className="text-[12px] text-[#d7d7e0] capitalize">{watchSession?.mode || "offline"}</div>
          <div className="text-[11px] text-[#6b6b80] mt-1">{signalReason || "WebRTC requests gracefully fall back to semantic snapshots on this host."}</div>
        </GlassPanel>
      </div>

      <GlassPanel glow="blue" className="p-0 overflow-hidden">
        <div className="flex items-center justify-between px-3 py-2.5 border-b border-[rgba(255,255,255,0.06)]">
          <div className="flex items-center gap-2">
            <Monitor className="w-3.5 h-3.5 text-[#0088ff]" />
            <span className="text-xs text-white" style={{ fontWeight: 500 }}>Semantic Desktop Watch</span>
          </div>
          <div className="flex items-center gap-2">
            <div
              className={`flex items-center gap-1 px-2 py-0.5 rounded text-[10px] border ${
                signalStatus === "connected"
                  ? "bg-[rgba(0,230,118,0.1)] text-[#00e676] border-[rgba(0,230,118,0.15)]"
                  : "bg-[rgba(255,184,0,0.1)] text-[#ffb800] border-[rgba(255,184,0,0.15)]"
              }`}
            >
              <Zap className="w-2.5 h-2.5" /> {signalStatus}
            </div>
            <button
              onClick={() => requestSnapshot("detailed")}
              className="p-1.5 rounded-md bg-[#12121a]/90 border border-[rgba(255,255,255,0.06)] text-[#6b6b80]"
            >
              <RefreshCcw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
        <div className="relative aspect-[16/10] bg-[#0d0d14] flex items-center justify-center p-3">
          {imageSource ? (
            <img
              src={imageSource}
              alt="Desktop snapshot"
              className="w-full h-full object-cover rounded-lg border border-[rgba(255,255,255,0.06)]"
              onClick={handlePreviewClick}
            />
          ) : (
            <div className="w-full h-full bg-[#1a1a2e] rounded-lg border border-[rgba(255,255,255,0.06)] overflow-hidden flex items-center justify-center text-[12px] text-[#6b6b80]">
              Unlock desktop trust to load a semantic snapshot.
            </div>
          )}
          <div className="absolute bottom-4 right-4 flex gap-1.5">
            <button
              onClick={() => sendControl({ action: "double_click", x: 0.5, y: 0.5 })}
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
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>Heads-Up Summary</span>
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
              sendControl({ action: "type_text", text: textToType });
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
            onClick={() => sendControl({ action: "send_key", key: "{ENTER}" })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Enter
          </button>
          <button
            onClick={() => sendControl({ action: "send_key", key: "{ESC}" })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Esc
          </button>
          <button
            onClick={() => sendControl({ action: "hotkey", keys: ["ctrl", "l"] })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Ctrl+L
          </button>
          <button
            onClick={() => sendControl({ action: "scroll", delta: 240 })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Scroll Up
          </button>
          <button
            onClick={() => sendControl({ action: "scroll", delta: -240 })}
            className="px-3 py-2.5 rounded-xl text-[11px] text-[#a0a0b8] bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]"
          >
            Scroll Down
          </button>
          <button
            onClick={() => sendControl({ action: "right_click", x: 0.5, y: 0.5 })}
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

import { useEffect, useState } from "react";
import { Shield, Bell, Lock, Clock, Server, Unlock, Trash2, LogOut } from "lucide-react";
import { GlassPanel } from "../components/jarvis/GlassPanel";
import {
  getAssistantEntrySurfaces,
  getAssistantReadinessSteps,
  getAssistantRuntimeAlert,
  type AssistantReadinessAction,
} from "../lib/assistantReadiness";
import {
  clearAuthToken,
  clearRemoteControlToken,
  formatRelativeTime,
  getApiBaseUrl,
  jarvisApi,
  normalizeError,
  readBooleanEntries,
  setApiBaseUrl,
  setRemoteControlToken,
  titleCase,
  toStatus,
  type BrowserRunRecord,
  type DesktopTrustStatusResponse,
  type SettingsResponse,
} from "../lib/jarvis";
import { clearMissionFeed } from "../lib/missionFeed";
import { ensureNotificationPermission } from "../lib/notifications";
import {
  addAssistantListener,
  confirmAssistantPendingAction,
  dismissAssistant,
  executeAssistantAction,
  getAssistantAuditTrail,
  getAssistantState,
  requestAssistantBatterySettings,
  requestAssistantNotificationSettings,
  requestDefaultAssistantSettings,
  rejectAssistantPendingAction,
  requestAssistantOverlayPermission,
  requestAssistantPermissions,
  startAssistant,
  stopAssistant,
  type AssistantAuditItem,
  type AssistantSnapshot,
} from "../lib/assistantNative";

function Toggle({
  label,
  desc,
  value,
  onToggle,
}: {
  label: string;
  desc: string;
  value: boolean;
  onToggle: () => void;
}) {
  return (
    <div className="flex items-start justify-between py-3">
      <div className="pr-4">
        <div className="text-[13px] text-[#e2e2ea]">{label}</div>
        <div className="text-[11px] text-[#6b6b80] mt-0.5">{desc}</div>
      </div>
      <button
        onClick={onToggle}
        className={`relative w-10 h-5 rounded-full transition-colors shrink-0 mt-0.5 ${value ? "bg-[#00d4ff]" : "bg-[#2a2a3e]"}`}
      >
        <div
          className={`absolute top-0.5 w-4 h-4 rounded-full bg-white transition-transform ${value ? "left-5.5" : "left-0.5"}`}
        />
      </button>
    </div>
  );
}

export function SettingsPage() {
  const [baseUrl, setBaseUrlInput] = useState(getApiBaseUrl());
  const [settingsResponse, setSettingsResponse] = useState<SettingsResponse | null>(null);
  const [trust, setTrust] = useState<DesktopTrustStatusResponse | null>(null);
  const [auditLog, setAuditLog] = useState<BrowserRunRecord[]>([]);
  const [error, setError] = useState("");
  const [notificationPermission, setNotificationPermission] = useState("default");
  const [assistant, setAssistant] = useState<AssistantSnapshot | null>(null);
  const [assistantAudit, setAssistantAudit] = useState<AssistantAuditItem[]>([]);

  async function load() {
    try {
      setError("");
      const [settings, trustStatus, browserRuns] = await Promise.all([
        jarvisApi.settings(),
        jarvisApi.desktopTrustStatus().catch(() => ({
          active: false,
          trusted: false,
          session_id: "",
          seconds_remaining: 0,
          device_name: "",
        })),
        jarvisApi.browserRuns(5).catch(() => ({ total: 0, runs: [] })),
      ]);
      setSettingsResponse(settings);
      setTrust(trustStatus);
      setAuditLog(browserRuns.runs || []);
      const [assistantSnapshot, assistantAuditTrail] = await Promise.all([
        getAssistantState().catch(() => null),
        getAssistantAuditTrail(8).catch(() => []),
      ]);
      setAssistant(assistantSnapshot);
      setAssistantAudit(assistantAuditTrail);
      if (typeof window !== "undefined" && "Notification" in window) {
        setNotificationPermission(Notification.permission);
      }
    } catch (loadError) {
      setError(normalizeError(loadError));
    }
  }

  useEffect(() => {
    void load();
  }, []);

  useEffect(() => {
    let disposed = false;
    let subscription: { remove: () => Promise<void> } | null = null;

    void addAssistantListener("assistant_state", (payload) => {
      if (disposed) {
        return;
      }
      setAssistant(payload as AssistantSnapshot);
    }).then((nextSubscription) => {
      subscription = nextSubscription || null;
    });

    return () => {
      disposed = true;
      if (subscription) {
        void subscription.remove();
      }
    };
  }, []);

  const booleanSettings = readBooleanEntries(settingsResponse?.settings || {}).slice(0, 8);

  async function handleToggle(key: string, value: boolean) {
    try {
      const updated = await jarvisApi.updateSettings({ [key]: !value });
      setSettingsResponse(updated);
    } catch (toggleError) {
      setError(normalizeError(toggleError));
    }
  }

  async function unlockDesktop() {
    try {
      const unlocked = await jarvisApi.desktopUnlock();
      setRemoteControlToken(unlocked.remote_control_token);
      await load();
    } catch (unlockError) {
      setError(normalizeError(unlockError));
    }
  }

  async function lockDesktop() {
    try {
      await jarvisApi.desktopLock();
      clearRemoteControlToken();
      await load();
    } catch (lockError) {
      setError(normalizeError(lockError));
    }
  }

  function saveBaseUrl() {
    setApiBaseUrl(baseUrl);
    setError("");
  }

  function logout() {
    clearRemoteControlToken();
    clearAuthToken();
    setTrust(null);
    setError("");
  }

  async function enableNotifications() {
    const permission = await ensureNotificationPermission();
    setNotificationPermission(permission);
  }

  async function refreshAssistant() {
    const [assistantSnapshot, assistantAuditTrail] = await Promise.all([
      getAssistantState().catch(() => null),
      getAssistantAuditTrail(8).catch(() => []),
    ]);
    setAssistant(assistantSnapshot);
    setAssistantAudit(assistantAuditTrail);
  }

  async function enableAssistantPermissions() {
    try {
      setAssistant(await requestAssistantPermissions());
    } catch (permissionError) {
      setError(normalizeError(permissionError));
    }
  }

  async function enableAssistantOverlay() {
    try {
      setAssistant(await requestAssistantOverlayPermission(true));
    } catch (overlayError) {
      setError(normalizeError(overlayError));
    }
  }

  async function openAssistantBattery() {
    try {
      setAssistant(await requestAssistantBatterySettings());
    } catch (batteryError) {
      setError(normalizeError(batteryError));
    }
  }

  async function openAssistantNotificationSettings() {
    try {
      setAssistant(await requestAssistantNotificationSettings());
    } catch (notificationError) {
      setError(normalizeError(notificationError));
    }
  }

  async function openDefaultAssistantSettings() {
    try {
      setAssistant(await requestDefaultAssistantSettings());
    } catch (assistantError) {
      setError(normalizeError(assistantError));
    }
  }

  const assistantLaunchBlockers = assistant?.launchReadiness?.blockers || [];
  const assistantReadinessSteps = getAssistantReadinessSteps(assistant);
  const assistantRuntimeAlert = getAssistantRuntimeAlert(assistant);
  const assistantEntrySurfaces = getAssistantEntrySurfaces(assistant);

  async function runAssistantReadinessAction(action: AssistantReadinessAction) {
    switch (action) {
      case "permissions":
        await enableAssistantPermissions();
        break;
      case "notifications":
        await openAssistantNotificationSettings();
        break;
      case "overlay":
        await enableAssistantOverlay();
        break;
      case "battery":
        await openAssistantBattery();
        break;
      case "default_assistant":
        await openDefaultAssistantSettings();
        break;
      case "refresh":
      default:
        await refreshAssistant();
        break;
    }
  }

  async function armAssistant() {
    try {
      setAssistant(await startAssistant());
      await refreshAssistant();
    } catch (assistantError) {
      setError(normalizeError(assistantError));
    }
  }

  async function disableAssistant() {
    try {
      setAssistant(await stopAssistant());
      await refreshAssistant();
    } catch (assistantError) {
      setError(normalizeError(assistantError));
    }
  }

  async function approvePendingConfirmation() {
    try {
      await confirmAssistantPendingAction();
      await refreshAssistant();
    } catch (assistantError) {
      setError(normalizeError(assistantError));
    }
  }

  async function dismissPendingConfirmation() {
    try {
      await rejectAssistantPendingAction();
      await refreshAssistant();
    } catch (assistantError) {
      setError(normalizeError(assistantError));
    }
  }

  async function stageControlledAction(action: string) {
    try {
      await executeAssistantAction(action);
      await refreshAssistant();
    } catch (assistantError) {
      setError(normalizeError(assistantError));
    }
  }

  return (
    <div className="px-4 pt-12 pb-4 space-y-4">
      <h2 className="text-white">Settings</h2>

      {error && <div className="text-[11px] text-[#ffb800]">{error}</div>}

      {assistantRuntimeAlert && (
        <GlassPanel className="p-4">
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

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Server className="w-3.5 h-3.5 text-[#00d4ff]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Backend
          </span>
        </div>
        <div className="space-y-3">
          <input
            value={baseUrl}
            onChange={(event) => setBaseUrlInput(event.target.value)}
            className="w-full bg-[#0a0a0f] border border-[rgba(255,255,255,0.06)] rounded-xl px-3 py-2 text-[12px] text-[#e2e2ea] outline-none"
          />
          <button
            onClick={saveBaseUrl}
            className="w-full py-2 rounded-xl bg-[rgba(0,212,255,0.1)] text-[#00d4ff] text-[11px] border border-[rgba(0,212,255,0.2)]"
          >
            Save Backend URL
          </button>
          <div className="text-[10px] text-[#6b6b80] leading-relaxed">
            Real phones should use your computer&apos;s LAN IP, for example `http://192.168.x.x:8000`. The
            emulator-only loopback address is `http://10.0.2.2:8000`.
          </div>
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Shield className="w-3.5 h-3.5 text-[#00e676]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Trust & Autonomy
          </span>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          <div className="py-3">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-[13px] text-[#e2e2ea]">Desktop trust session</div>
                <div className="text-[11px] text-[#6b6b80] mt-0.5">
                  {trust?.trusted ? `${trust.device_name} | ${trust.seconds_remaining}s remaining` : "No trusted desktop session"}
                </div>
              </div>
              <button
                onClick={trust?.trusted ? lockDesktop : unlockDesktop}
                className="px-3 py-1.5 rounded-xl bg-[rgba(0,212,255,0.08)] text-[#00d4ff] text-[10px] border border-[rgba(0,212,255,0.12)]"
              >
                {trust?.trusted ? "Lock" : "Unlock"}
              </button>
            </div>
          </div>
          {booleanSettings.slice(0, 3).map(([key, value]) => (
            <Toggle
              key={key}
              label={titleCase(key)}
              desc={`Live backend setting: ${key}`}
              value={value}
              onToggle={() => handleToggle(key, value)}
            />
          ))}
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Shield className="w-3.5 h-3.5 text-[#ffb800]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Assistant Launch Checklist
          </span>
        </div>
        <div className="text-[11px] text-[#6b6b80] leading-relaxed">
          {assistant?.launchReadiness?.summary || "Assistant standby"}
        </div>
        <div className="flex items-center justify-between mt-3 rounded-2xl border border-[rgba(255,255,255,0.04)] bg-[rgba(255,255,255,0.02)] px-3 py-3">
          <div>
            <div className="text-[12px] text-[#e2e2ea]">Entry surface</div>
            <div className="text-[11px] text-[#6b6b80] mt-0.5">{assistant?.launchReadiness?.entrySurfaceLabel || "Setup required"}</div>
          </div>
          <div className="text-right">
            <div className="text-[10px] text-[#4a4a5e] uppercase tracking-[0.16em]">Mode</div>
            <div className="text-[11px] text-[#e2e2ea] mt-0.5">{assistant?.launchReadiness?.experienceLevel || "setup_required"}</div>
          </div>
        </div>
        {assistantReadinessSteps.length === 0 ? (
          <div className="mt-3 rounded-2xl border border-[rgba(0,230,118,0.16)] bg-[rgba(0,230,118,0.08)] px-3 py-3 text-[11px] text-[#bff5cf]">
            Your phone is ready for quick summon. Overlay, battery, notifications, and assistant entry surfaces are in a good state.
          </div>
        ) : (
          <div className="mt-3 space-y-2.5">
            {assistantReadinessSteps.map((step, index) => (
              <div
                key={step.key}
                className={`rounded-2xl border px-3 py-3 ${
                  step.severity === "hard"
                    ? "border-[rgba(255,59,92,0.16)] bg-[rgba(255,59,92,0.08)]"
                    : "border-[rgba(255,184,0,0.14)] bg-[rgba(255,184,0,0.06)]"
                }`}
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="text-[11px] text-white" style={{ fontWeight: 600 }}>
                    {index + 1}. {step.title}
                  </div>
                  <div className="text-[9px] uppercase tracking-[0.18em] text-[#4a4a5e]">
                    {step.severity}
                  </div>
                </div>
                <div className="text-[11px] text-[#d8d8e4] mt-1 leading-relaxed">{step.description}</div>
                <button
                  onClick={() => void runAssistantReadinessAction(step.action)}
                  className="mt-2 px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.06)] text-[#f3f4f8] text-[11px] border border-[rgba(255,255,255,0.08)]"
                >
                  {step.cta}
                </button>
              </div>
            ))}
          </div>
        )}
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Bell className="w-3.5 h-3.5 text-[#00d4ff]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Summon Surfaces
          </span>
        </div>
        <div className="space-y-2.5">
          {assistantEntrySurfaces.map((surface) => (
            <div
              key={surface.key}
              className="rounded-2xl border border-[rgba(255,255,255,0.04)] bg-[rgba(255,255,255,0.02)] px-3 py-3"
            >
              <div className="flex items-center justify-between gap-3">
                <div className="text-[12px] text-[#e2e2ea]">{surface.title}</div>
                <div className={`text-[10px] uppercase tracking-[0.18em] ${surface.ok ? "text-[#8de7ff]" : "text-[#ffcf70]"}`}>
                  {surface.status}
                </div>
              </div>
              <div className="text-[11px] text-[#6b6b80] mt-1 leading-relaxed">{surface.detail}</div>
            </div>
          ))}
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Lock className="w-3.5 h-3.5 text-[#ffb800]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Desktop Session
          </span>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          <div className="flex items-start justify-between py-3">
            <div className="pr-4">
              <div className="text-[13px] text-[#e2e2ea]">Trust status</div>
              <div className="text-[11px] text-[#6b6b80] mt-0.5">{trust?.trusted ? "Active trusted control" : "Locked"}</div>
            </div>
            <span
              className={`text-[10px] px-2 py-1 rounded-full border ${
                trust?.trusted
                  ? "bg-[rgba(0,230,118,0.12)] text-[#00e676] border-[rgba(0,230,118,0.2)]"
                  : "bg-[rgba(255,184,0,0.12)] text-[#ffb800] border-[rgba(255,184,0,0.2)]"
              }`}
            >
              {trust?.trusted ? "Unlocked" : "Locked"}
            </span>
          </div>
          <div className="flex items-start justify-between py-3">
            <div className="pr-4">
              <div className="text-[13px] text-[#e2e2ea]">Session device</div>
              <div className="text-[11px] text-[#6b6b80] mt-0.5">{trust?.device_name || "Unknown device"}</div>
            </div>
            <Unlock className="w-4 h-4 text-[#6b6b80] mt-1" />
          </div>
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Bell className="w-3.5 h-3.5 text-[#0088ff]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Live Settings
          </span>
        </div>
        <div className="mb-3 p-3 rounded-xl bg-[rgba(255,255,255,0.02)] border border-[rgba(255,255,255,0.04)]">
          <div className="flex items-center justify-between">
            <div>
              <div className="text-[13px] text-[#e2e2ea]">Companion alerts</div>
              <div className="text-[11px] text-[#6b6b80] mt-0.5">Current permission: {notificationPermission}</div>
            </div>
            <button
              onClick={enableNotifications}
              className="px-3 py-1.5 rounded-xl bg-[rgba(0,136,255,0.12)] text-[#00d4ff] text-[10px] border border-[rgba(0,136,255,0.2)]"
            >
              Enable
            </button>
          </div>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          {booleanSettings.slice(3).map(([key, value]) => (
            <Toggle
              key={key}
              label={titleCase(key)}
              desc={`Live backend setting: ${key}`}
              value={value}
              onToggle={() => handleToggle(key, value)}
            />
          ))}
          {booleanSettings.length === 0 && (
            <div className="py-3 text-[11px] text-[#6b6b80]">No boolean settings were exposed by the backend.</div>
          )}
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Shield className="w-3.5 h-3.5 text-[#00e676]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Assistant Runtime
          </span>
        </div>
        <div className="space-y-2 text-[11px] text-[#a0a0b8]">
          <div className="flex justify-between">
            <span>Summary</span>
            <span className="text-[#e2e2ea]">{assistant?.launchReadiness?.summary || "Assistant standby"}</span>
          </div>
          <div className="flex justify-between">
            <span>Status</span>
            <span className="text-[#e2e2ea]">{assistant?.state || "idle"}</span>
          </div>
          <div className="flex justify-between">
            <span>Service</span>
            <span className="text-[#e2e2ea]">{assistant?.serviceActive ? assistant.state : "stopped"}</span>
          </div>
          <div className="flex justify-between">
            <span>Mic</span>
            <span className="text-[#e2e2ea]">{assistant?.capabilities.hasMicrophonePermission ? "granted" : "missing"}</span>
          </div>
          <div className="flex justify-between">
            <span>Overlay</span>
            <span className="text-[#e2e2ea]">
              {assistant?.overlayVisible ? "visible" : assistant?.capabilities.canShowOverlay ? "ready" : "blocked"}
            </span>
          </div>
          <div className="flex justify-between">
            <span>Battery</span>
            <span className="text-[#e2e2ea]">{assistant?.capabilities.ignoresBatteryOptimizations ? "optimized" : "check settings"}</span>
          </div>
          <div className="flex justify-between">
            <span>Default assist</span>
            <span className="text-[#e2e2ea]">{assistant?.capabilities.supportsDefaultAssistEntry ? "configured" : "manual"}</span>
          </div>
        </div>
        {assistantLaunchBlockers.length > 0 && (
          <div className="mt-4 rounded-2xl border border-[rgba(255,184,0,0.14)] bg-[rgba(255,184,0,0.06)] px-3 py-3 text-[11px] text-[#e7d3a0]">
            Launch blockers: {assistantLaunchBlockers.join(", ")}
          </div>
        )}
        {assistant?.pendingConfirmation && (
          <div className="mt-4 rounded-2xl border border-[rgba(255,184,0,0.14)] bg-[rgba(255,184,0,0.06)] px-3 py-3">
            <div className="text-[11px] text-[#ffcf70]" style={{ fontWeight: 600 }}>{assistant.pendingConfirmation.title}</div>
            <div className="text-[11px] text-[#e7d3a0] mt-1 leading-relaxed">{assistant.pendingConfirmation.description}</div>
            <div className="grid grid-cols-2 gap-2 mt-3">
              <button
                onClick={approvePendingConfirmation}
                className="px-3 py-2 rounded-xl bg-[rgba(255,184,0,0.14)] text-[#ffcf70] text-[11px] border border-[rgba(255,184,0,0.24)]"
              >
                Confirm
              </button>
              <button
                onClick={dismissPendingConfirmation}
                className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)]"
              >
                Dismiss
              </button>
            </div>
          </div>
        )}
        <div className="grid grid-cols-3 gap-2 mt-4">
          <button
            onClick={assistant?.serviceActive ? disableAssistant : armAssistant}
            className="px-3 py-2 rounded-xl bg-[rgba(0,212,255,0.1)] text-[#00d4ff] text-[11px] border border-[rgba(0,212,255,0.2)]"
          >
            {assistant?.serviceActive ? "Stop" : "Arm"}
          </button>
          <button
            onClick={enableAssistantPermissions}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)]"
          >
            Permissions
          </button>
          <button
            onClick={refreshAssistant}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)]"
          >
            Refresh
          </button>
        </div>
        <div className="grid grid-cols-2 gap-2 mt-2">
          <button
            onClick={openAssistantNotificationSettings}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)]"
          >
            Notifications
          </button>
          <button
            onClick={enableAssistantOverlay}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)]"
          >
            Overlay
          </button>
        </div>
        <div className="grid grid-cols-2 gap-2 mt-2">
          <button
            onClick={openAssistantBattery}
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
            onClick={() => void executeAssistantAction("show_overlay").then(() => refreshAssistant())}
            disabled={!assistant?.capabilities.canShowOverlay}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)] disabled:opacity-40"
          >
            Summon Overlay
          </button>
          <button
            onClick={() => void dismissAssistant().then(setAssistant).catch((assistantError) => setError(normalizeError(assistantError)))}
            disabled={!assistant?.overlayVisible}
            className="px-3 py-2 rounded-xl bg-[rgba(255,255,255,0.04)] text-[#a0a0b8] text-[11px] border border-[rgba(255,255,255,0.06)] disabled:opacity-40"
          >
            Dismiss Overlay
          </button>
        </div>
      </GlassPanel>

      <GlassPanel className="p-4">
        <div className="flex items-center gap-2 mb-2">
          <Shield className="w-3.5 h-3.5 text-[#ffb800]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Controlled Actions
          </span>
        </div>
        <div className="text-[11px] text-[#6b6b80] leading-relaxed">
          Use these to verify that risky assistant actions pause for confirmation instead of executing silently.
        </div>
        <div className="grid grid-cols-2 gap-2 mt-3">
          <button
            onClick={() => void stageControlledAction("desktop_unlock")}
            className="px-3 py-2 rounded-xl bg-[rgba(255,184,0,0.1)] text-[#ffcf70] text-[11px] border border-[rgba(255,184,0,0.22)]"
          >
            Stage Desktop Unlock
          </button>
          <button
            onClick={() => void stageControlledAction("send_message")}
            className="px-3 py-2 rounded-xl bg-[rgba(255,184,0,0.1)] text-[#ffcf70] text-[11px] border border-[rgba(255,184,0,0.22)]"
          >
            Stage Send Message
          </button>
          <button
            onClick={() => void stageControlledAction("place_call")}
            className="px-3 py-2 rounded-xl bg-[rgba(255,184,0,0.1)] text-[#ffcf70] text-[11px] border border-[rgba(255,184,0,0.22)]"
          >
            Stage Call
          </button>
          <button
            onClick={() => void stageControlledAction("post_content")}
            className="px-3 py-2 rounded-xl bg-[rgba(255,184,0,0.1)] text-[#ffcf70] text-[11px] border border-[rgba(255,184,0,0.22)]"
          >
            Stage Publish
          </button>
        </div>
      </GlassPanel>

      <GlassPanel className="p-0 overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-3 border-b border-[rgba(255,255,255,0.06)]">
          <Clock className="w-3.5 h-3.5 text-[#6b6b80]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Assistant Audit
          </span>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          {assistantAudit.length === 0 && (
            <div className="px-4 py-4 text-[11px] text-[#6b6b80]">No assistant audit events recorded yet.</div>
          )}
          {assistantAudit.map((item, index) => (
            <div key={`${item.timestamp}-${index}`} className="px-4 py-3">
              <div className="flex items-center justify-between gap-3">
                <div className="text-[12px] text-[#e2e2ea]">{item.title}</div>
                <div className="text-[9px] text-[#4a4a5e] uppercase tracking-[0.18em]">{item.status}</div>
              </div>
              <div className="text-[10px] text-[#6b6b80] mt-1">{item.detail || item.category}</div>
              <div className="text-[9px] text-[#4a4a5e] mt-1">{formatRelativeTime(item.timestamp || undefined)}</div>
            </div>
          ))}
        </div>
      </GlassPanel>

      <GlassPanel className="p-0 overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-3 border-b border-[rgba(255,255,255,0.06)]">
          <Clock className="w-3.5 h-3.5 text-[#6b6b80]" />
          <span className="text-xs text-white" style={{ fontWeight: 500 }}>
            Audit Log
          </span>
        </div>
        <div className="divide-y divide-[rgba(255,255,255,0.04)]">
          {auditLog.length === 0 && <div className="px-4 py-4 text-[11px] text-[#6b6b80]">No recent browser activity found.</div>}
          {auditLog.map((log) => (
            <div key={log.run_id} className="flex items-center justify-between px-4 py-3">
              <div className="flex items-center gap-2.5">
                <div
                  className={`w-1.5 h-1.5 rounded-full ${
                    toStatus(log.status) === "success"
                      ? "bg-[#00e676]"
                      : toStatus(log.status) === "error"
                        ? "bg-[#ff3b5c]"
                        : "bg-[#00d4ff]"
                  }`}
                />
                <div>
                  <div className="text-[12px] text-[#e2e2ea]">{log.goal}</div>
                  <div className="text-[9px] text-[#4a4a5e]">{log.status}</div>
                </div>
              </div>
              <span className="text-[9px] text-[#4a4a5e]">{formatRelativeTime(log.finished_at || log.created_at)}</span>
            </div>
          ))}
        </div>
      </GlassPanel>

      <button
        onClick={() => clearMissionFeed()}
        className="w-full flex items-center justify-center gap-2 rounded-2xl border border-[rgba(255,59,92,0.2)] bg-[rgba(255,59,92,0.08)] px-4 py-3 text-[#ff808f]"
      >
        <Trash2 className="w-4 h-4" />
        <span className="text-[12px]">Clear local mission feed</span>
      </button>

      <button
        onClick={logout}
        className="w-full flex items-center justify-center gap-2 rounded-2xl border border-[rgba(0,212,255,0.16)] bg-[rgba(0,212,255,0.08)] px-4 py-3 text-[#8de7ff]"
      >
        <LogOut className="w-4 h-4" />
        <span className="text-[12px]">Logout and clear local trust</span>
      </button>
    </div>
  );
}
